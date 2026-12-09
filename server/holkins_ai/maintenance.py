import hashlib
import hmac
import os
import sqlite3
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .store import Store, periods

HEADER = b"HOLKINS_BACKUP_1\0"


def backup_key(store):
    return hmac.new(store.privacy.key, b"holkins-backup-v1", hashlib.sha256).digest()


def backup(store, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    for pattern, age in (("holkins-ai-*.backup", 7 * 86400), ("holkins-ai-*.partial", 86400), (".snapshot-*", 86400)):
        for old in directory.glob(pattern):
            if old.stat().st_mtime < time.time() - age:
                old.unlink()
    target = directory / f"holkins-ai-{time.time_ns()}.backup"
    pending = target.with_suffix(".partial")
    handle, snapshot = tempfile.mkstemp(dir=directory, prefix=".snapshot-")
    os.close(handle)
    try:
        with store.connect() as source, sqlite3.connect(snapshot) as destination:
            source.backup(destination)
        nonce = os.urandom(12)
        encryptor = Cipher(algorithms.AES(backup_key(store)), modes.GCM(nonce)).encryptor()
        with open(snapshot, "rb") as source, pending.open("xb") as output:
            os.chmod(pending, 0o600)
            output.write(HEADER + nonce)
            while chunk := source.read(1024 * 1024):
                output.write(encryptor.update(chunk))
            output.write(encryptor.finalize() + encryptor.tag)
            output.flush()
            os.fsync(output.fileno())
        pending.rename(target)
        return target
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    finally:
        pending.unlink(missing_ok=True)
        Path(snapshot).unlink(missing_ok=True)


def restore(settings, source, target):
    source, target = Path(source), Path(target)
    if target.exists():
        raise ValueError("Restore target must not exist; restore to a new database")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    handle, temporary = tempfile.mkstemp(dir=target.parent, prefix=".restore-")
    os.close(handle)
    temporary = Path(temporary)
    try:
        key = hmac.new(settings.encryption_key.encode(), b"holkins-backup-v1", hashlib.sha256).digest()
        with source.open("rb") as encrypted, temporary.open("wb") as plain:
            if encrypted.read(len(HEADER)) != HEADER:
                raise ValueError("Unsupported backup format")
            nonce = encrypted.read(12)
            encrypted.seek(-16, 2)
            tag = encrypted.read(16)
            remaining = source.stat().st_size - len(HEADER) - 12 - 16
            encrypted.seek(len(HEADER) + 12)
            decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
            while remaining > 0:
                chunk = encrypted.read(min(remaining, 1024 * 1024))
                remaining -= len(chunk)
                plain.write(decryptor.update(chunk))
            plain.write(decryptor.finalize())
        with sqlite3.connect(temporary) as db:
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Invalid database")
        restored = Store(replace(settings, database=temporary))
        restored.recover()
        restored.cleanup()
        # A backup may predate paid requests; restoring it must not reset credit.
        with restored.transaction() as db:
            db.execute("INSERT OR REPLACE INTO metadata VALUES ('restore_hold_month',?)", (periods(restored.clock())[1],))
        with restored.connect() as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        os.link(temporary, target)  # Does not overwrite a concurrently created file.
        os.chmod(target, 0o600)
    finally:
        temporary.unlink(missing_ok=True)
        Path(str(temporary) + "-wal").unlink(missing_ok=True)
        Path(str(temporary) + "-shm").unlink(missing_ok=True)
