"""Encrypted cookie sessions. The refresh token lives in the cookie, so the cookie is encrypted
and authenticated (Fernet), not only signed: the browser can neither read nor change it.
Nothing is stored on the server, so the two replicas need no shared session store."""
import json

from cryptography.fernet import Fernet, InvalidToken


class SessionCodec:
    def __init__(self, key: str):
        self._fernet = Fernet(key.encode())

    def dump(self, data: dict) -> str:
        return self._fernet.encrypt(json.dumps(data, separators=(",", ":")).encode()).decode()

    def load(self, value: str | None, max_age: int) -> dict | None:
        """None for a missing, tampered or expired cookie."""
        if not value:
            return None
        try:
            return json.loads(self._fernet.decrypt(value.encode(), ttl=max_age))
        except (InvalidToken, ValueError):
            return None
