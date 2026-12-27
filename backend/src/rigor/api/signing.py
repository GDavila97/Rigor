import base64
import binascii
import hashlib
import hmac
import json
import time


class Signer:
    """Firma datos que viajan en el navegador para detectar cambios. No los cifra."""

    def __init__(self, key: bytes) -> None:
        self._key = key

    def digest(self, value: str) -> str:
        return hmac.new(self._key, value.encode(), hashlib.sha256).hexdigest()

    def dump(self, data: dict[str, str], max_age: int) -> str:
        content = json.dumps({"data": data, "expires": int(time.time()) + max_age})
        payload = base64.urlsafe_b64encode(content.encode()).decode()
        return f"{payload}.{self.digest(payload)}"

    def load(self, signed: str) -> dict[str, str] | None:
        payload, _, signature = signed.partition(".")
        if not hmac.compare_digest(self.digest(payload).encode(), signature.encode()):
            return None
        try:
            content = json.loads(base64.urlsafe_b64decode(payload))
        except (binascii.Error, ValueError):  # pragma: no cover
            return None
        data: dict[str, str] = content["data"]
        return data if time.time() < content["expires"] else None
