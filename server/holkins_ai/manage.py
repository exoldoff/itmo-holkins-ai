import argparse
import os
import secrets
from pathlib import Path

from cryptography.fernet import Fernet
from dotenv import load_dotenv

from .config import Settings
from .maintenance import backup, restore
from .security import password_hash
from .store import Store, periods
from uuid import uuid4


def init_env(path, development=False):
    path = Path(path)
    password_path = path.with_name(path.name + ".admin-password")
    if path.exists() or password_path.exists():
        raise ValueError("Refusing to replace existing secrets")
    password = secrets.token_urlsafe(24)
    mode = "development" if development else "production"
    url = "http://127.0.0.1:4173" if development else "https://holkins.ru"
    origins = url + ",http://localhost:4173" if development else url + ",https://www.holkins.ru"
    database = ".assistant-data/assistant.sqlite3" if development else "/data/assistant.sqlite3"
    text = f"""ASSISTANT_ENV={mode}
ASSISTANT_DATABASE={database}
ASSISTANT_PUBLIC_URL={url}
ASSISTANT_ORIGINS={origins}
ASSISTANT_TRUST_PROXY={0 if development else 1}
ASSISTANT_ADMIN_USERNAME=egor
ASSISTANT_ADMIN_PASSWORD_HASH='{password_hash(password)}'
ASSISTANT_ENCRYPTION_KEY='{Fernet.generate_key().decode()}'
OPENROUTER_API_KEY=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
ASSISTANT_MODEL=google/gemini-2.5-flash-lite
ASSISTANT_DAILY_MICROS=1000000
ASSISTANT_MONTHLY_MICROS=10000000
ASSISTANT_SESSION_MICROS=100000
"""
    for file, content in ((password_path, password + "\n"), (path, text)):
        descriptor = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w") as output:
            output.write(content)
    return password_path


def main():
    parser = argparse.ArgumentParser(description="Holkins AI maintenance; secrets are never printed")
    parser.add_argument("--env", default=".env.assistant")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init-env")
    init.add_argument("--development", action="store_true")
    commands.add_parser("cleanup")
    commands.add_parser("backup")
    restore_command = commands.add_parser("restore")
    restore_command.add_argument("--source", required=True)
    restore_command.add_argument("--target", required=True)
    retry = commands.add_parser("retry-delivery")
    retry.add_argument("lead_id")
    retry.add_argument("--confirm-duplicate-risk", action="store_true", required=True)
    release = commands.add_parser("release-restore-hold")
    release.add_argument("--confirm-accounting-reviewed", action="store_true", required=True)
    release.add_argument("--day-spent-micros", type=int, required=True)
    release.add_argument("--month-spent-micros", type=int, required=True)
    args = parser.parse_args()
    if args.command == "init-env":
        password_path = init_env(args.env, args.development)
        print(f"Created {args.env}; owner password is in {password_path}. Keep both files private.")
        return
    load_dotenv(args.env)
    settings = Settings.from_env()
    if args.command == "restore":
        restore(settings, args.source, args.target)
        print("Restored to new database after recovery and retention cleanup.")
        return
    if not settings.database.exists():
        raise ValueError("Database does not exist; start the service first")
    store = Store(settings)
    if args.command == "cleanup":
        print(f"Expired conversations removed: {store.cleanup()}")
    elif args.command == "backup":
        print(backup(store, settings.database.parent / "backups"))
    elif args.command == "retry-delivery":
        with store.transaction() as db:
            changed = db.execute("UPDATE outbox SET status='queued',attempts=0,error_code=NULL,next_at=? WHERE lead_id=? AND status IN ('unknown','failed')", (store.clock(), args.lead_id)).rowcount
        print(f"Deliveries requeued: {changed}")
    elif args.command == "release-restore-hold":
        if not 0 <= args.day_spent_micros <= args.month_spent_micros:
            raise ValueError("Require 0 <= day usage <= month usage, including unresolved charges")
        day, month = periods(store.clock())
        with store.transaction() as db:
            day_recorded = db.execute("SELECT coalesce(sum(coalesce(billed_micros,reserved_micros)),0) FROM llm_calls WHERE day=?", (day,)).fetchone()[0]
            month_recorded = db.execute("SELECT coalesce(sum(coalesce(billed_micros,reserved_micros)),0) FROM llm_calls WHERE month=?", (month,)).fetchone()[0]
            day_adjustment = max(0, args.day_spent_micros - day_recorded)
            month_adjustment = max(0, args.month_spent_micros - month_recorded - day_adjustment)
            for recorded_day, amount in ((day, day_adjustment), ("adjustment:" + month, month_adjustment)):
                if amount:
                    db.execute("INSERT INTO llm_calls(id,session_id,ip_hash,day,month,created_at,reserved_micros,billed_micros,status,error_code) VALUES (?,?,?,?,?,?,?,?,?,?)", (str(uuid4()), "accounting", "accounting", recorded_day, month, store.clock(), amount, amount, "settled", "restore_reconciliation"))
            db.execute("DELETE FROM metadata WHERE key='restore_hold_month'")
        print("Restore hold released. Verify the dedicated OpenRouter key limits before enabling live traffic.")


if __name__ == "__main__":
    main()
