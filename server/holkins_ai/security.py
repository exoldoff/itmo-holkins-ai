import base64
import hashlib
import hmac
import re
import secrets

from cryptography.fernet import Fernet


def password_hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)
    return "scrypt$" + base64.urlsafe_b64encode(salt).decode() + "$" + base64.urlsafe_b64encode(digest).decode()


def password_matches(password: str, encoded: str) -> bool:
    try:
        algorithm, salt, expected = encoded.split("$")
        if algorithm != "scrypt" or len(password) > 256:
            return False
        actual = hashlib.scrypt(password.encode(), salt=base64.urlsafe_b64decode(salt), n=16384, r=8, p=1)
        return hmac.compare_digest(actual, base64.urlsafe_b64decode(expected))
    except (ValueError, TypeError):
        return False


class Privacy:
    def __init__(self, key: str):
        self.cipher = Fernet(key.encode())
        self.key = key.encode()

    def encrypt(self, text: str) -> str:
        return self.cipher.encrypt(text.encode()).decode()

    def decrypt(self, ciphertext: str) -> str:
        return self.cipher.decrypt(ciphertext.encode()).decode()

    def digest(self, value: str) -> str:
        return hmac.new(self.key, value.encode(), hashlib.sha256).hexdigest()


def redact(text: str) -> str:
    # This copy alone goes to the provider; the owner's encrypted archive is intact.
    patterns = [
        r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
        r"(?<!\w)@[A-Za-z0-9_]{3,}",
        r"(?i)(?:https?://)?(?:t\.me|telegram\.me)/[^\s]+",
        r"(?<!\w)(?:\+?\d[\s().-]*){10,15}(?!\w)",
        r"(?i)\b(?:sk-[A-Za-z0-9_-]{12,}|[0-9]{6,12}:[A-Za-z0-9_-]{25,})\b",
        r"(?im)(?:api[_ -]?key|token|password|пароль|секрет)\s*[:=]\s*\S+",
        r"-----BEGIN[\s\S]*?-----END[^\n]+-----",
    ]
    for pattern in patterns:
        text = re.sub(pattern, "[скрыто]", text)
    return text
