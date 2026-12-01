import base64
import hashlib
import hmac
import json
import secrets
import time
from uuid import UUID

from app.domain.entities.user import User
from app.domain.exceptions import AuthenticationError
from app.domain.ports.auth_service import PasswordHasher, TokenPayload, TokenService


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding)


class ScryptPasswordHasher(PasswordHasher):
    """Salted scrypt password hashing using Python standard library."""

    _N = 2**14
    _R = 8
    _P = 1
    _DKLEN = 32

    def hash_password(self, password: str) -> str:
        salt = secrets.token_bytes(16)
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=self._N,
            r=self._R,
            p=self._P,
            dklen=self._DKLEN,
        )
        return f"scrypt${_b64url_encode(salt)}${_b64url_encode(derived)}"

    def verify_password(self, password: str, hashed_password: str) -> bool:
        try:
            scheme, salt_b64, digest_b64 = hashed_password.split("$", 2)
            if scheme != "scrypt":
                return False
            salt = _b64url_decode(salt_b64)
            expected = _b64url_decode(digest_b64)
        except Exception:
            return False

        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=self._N,
            r=self._R,
            p=self._P,
            dklen=len(expected),
        )
        return hmac.compare_digest(actual, expected)


class HS256TokenService(TokenService):
    """RFC 7519 HS256 JWT implementation using HMAC-SHA256."""

    def __init__(self, secret_key: str, expire_minutes: int = 1440) -> None:
        if not secret_key or len(secret_key) < 16:
            raise ValueError("JWT secret key must be at least 16 characters.")
        self._secret = secret_key.encode("utf-8")
        self._expire_seconds = max(60, expire_minutes * 60)

    def create_access_token(self, user: User) -> str:
        now = int(time.time())
        header = {"alg": "HS256", "typ": "JWT"}
        payload = {
            "sub": str(user.id),
            "email": user.email,
            "iat": now,
            "exp": now + self._expire_seconds,
        }
        header_b64 = _b64url_encode(
            json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
        )
        payload_b64 = _b64url_encode(
            json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        )
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        signature = hmac.new(self._secret, signing_input, hashlib.sha256).digest()
        return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"

    def decode_access_token(self, token: str) -> TokenPayload:
        try:
            header_b64, payload_b64, sig_b64 = token.split(".")
        except ValueError as exc:
            raise AuthenticationError("Invalid authentication token format.") from exc

        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(self._secret, signing_input, hashlib.sha256).digest()
        try:
            actual_sig = _b64url_decode(sig_b64)
        except Exception as exc:
            raise AuthenticationError("Invalid token signature encoding.") from exc

        if not hmac.compare_digest(actual_sig, expected_sig):
            raise AuthenticationError("Invalid authentication token signature.")

        try:
            header = json.loads(_b64url_decode(header_b64))
            payload = json.loads(_b64url_decode(payload_b64))
        except Exception as exc:
            raise AuthenticationError("Malformed authentication token.") from exc

        if header.get("alg") != "HS256":
            raise AuthenticationError("Unsupported token algorithm.")

        exp = payload.get("exp")
        if not isinstance(exp, int) or exp < int(time.time()):
            raise AuthenticationError("Authentication token has expired.")

        try:
            user_id = UUID(str(payload.get("sub")))
        except Exception as exc:
            raise AuthenticationError("Invalid token subject.") from exc

        email = str(payload.get("email") or "")
        return TokenPayload(user_id=user_id, email=email, exp=exp)
