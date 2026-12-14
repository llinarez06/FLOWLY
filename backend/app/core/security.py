"""JWT + password hashing utilities.

Access tokens are short-lived (15 min), refresh tokens are long-lived
(7 days) and revocable via Redis blocklist. Passwords use bcrypt.

Every token carries ``ver`` (the user's ``token_version``). Bumping that
counter on the user (password change, reset, deactivation, refresh-token
reuse) invalidates every token issued before, on every device.
"""

from __future__ import annotations

import re
import secrets
import unicodedata
from datetime import UTC, datetime, timedelta
from typing import Any, Literal
from uuid import UUID

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

TokenType = Literal["access", "refresh"]

# bcrypt ignora todo lo que exceda 72 bytes: dos claves con el mismo prefijo
# serían equivalentes. Se rechazan en la política y en la verificación.
BCRYPT_MAX_BYTES = 72

# Hash fijo para igualar el tiempo de respuesta cuando el usuario no existe
# (evita enumerar cuentas midiendo la latencia del login).
_DUMMY_HASH = pwd_context.hash(secrets.token_urlsafe(24))

_COMMON_PASSWORDS = frozenset(
    {
        "password",
        "contrasena",
        "contraseña",
        "123456",
        "12345678",
        "123456789",
        "1234567890",
        "qwerty",
        "qwertyuiop",
        "admin",
        "administrador",
        "welcome",
        "bienvenido",
        "letmein",
        "iloveyou",
        "abc123",
        "passw0rd",
        "p@ssw0rd",
        "p@ssword",
        "changeme",
        "secret",
        "flowly",
        "venezuela",
        "caracas",
        "temporal",
        "default",
    }
)

_SEQUENCES = (
    "0123456789",
    "abcdefghijklmnopqrstuvwxyz",
    "qwertyuiop",
    "asdfghjkl",
    "zxcvbnm",
)


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    if len(plain.encode("utf-8")) > BCRYPT_MAX_BYTES:
        # Nunca autenticar claves truncadas; se consume el mismo tiempo.
        pwd_context.verify("x", _DUMMY_HASH)
        return False
    try:
        return pwd_context.verify(plain, hashed)
    except (ValueError, TypeError):
        return False


def dummy_verify() -> None:
    """Consume el mismo tiempo que una verificación real (anti-enumeración)."""
    pwd_context.verify("timing-equalizer", _DUMMY_HASH)


def make_token(
    subject: UUID,
    tenant_id: UUID,
    token_type: TokenType,
    extra: dict[str, Any] | None = None,
    *,
    version: int = 0,
) -> tuple[str, str, datetime]:
    """Return (jwt, jti, expires_at). jti lets us revoke via Redis."""
    now = datetime.now(UTC)
    expires = now + (
        timedelta(minutes=settings.ACCESS_TOKEN_MINUTES)
        if token_type == "access"  # noqa: S105
        else timedelta(days=settings.REFRESH_TOKEN_DAYS)
    )
    jti = secrets.token_urlsafe(16)
    payload: dict[str, Any] = {
        "sub": str(subject),
        "tid": str(tenant_id),
        "type": token_type,
        "jti": jti,
        "ver": int(version),
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int(expires.timestamp()),
    }
    if extra:
        payload.update({k: v for k, v in extra.items() if k not in payload})
    encoded = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return encoded, jti, expires


def decode_token(token: str) -> dict[str, Any]:
    if not token or len(token) > 4096:
        raise ValueError("Invalid token: formato no permitido")
    try:
        decoded: dict[str, Any] = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require_exp": True, "require_iat": True, "require_sub": True},
        )
    except JWTError as exc:  # pragma: no cover - re-raised as HTTPException upstream
        raise ValueError(f"Invalid token: {exc}") from exc
    for claim in ("sub", "tid", "type", "jti"):
        if not isinstance(decoded.get(claim), str):
            raise ValueError(f"Invalid token: falta el claim {claim}")
    return decoded


def _normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _is_common_or_trivial_variant(norm: str, core: str) -> bool:
    """Return True if password is a common word or a trivial variant of common words."""
    if norm in _COMMON_PASSWORDS or core in _COMMON_PASSWORDS:
        return True
    matched = [w for w in _COMMON_PASSWORDS if len(w) >= 6 and w in core]
    if not matched:
        return False
    rem = core
    for w in sorted(matched, key=len, reverse=True):
        rem = rem.replace(w, "")
    rem_letters = sum(1 for c in rem if c.isalpha())
    return len(rem) < 6 or rem_letters < 3 or len(set(rem)) < 4


def validate_password_strength(
    password: str,
    *,
    email: str | None = None,
    full_name: str | None = None,
) -> list[str]:
    """Return a list of failed rules; empty list = OK."""
    problems: list[str] = []
    if len(password) < settings.PASSWORD_MIN_LENGTH:
        problems.append(f"debe tener al menos {settings.PASSWORD_MIN_LENGTH} caracteres")
    if len(password) > settings.PASSWORD_MAX_LENGTH:
        problems.append(f"no debe superar {settings.PASSWORD_MAX_LENGTH} caracteres")
    if len(password.encode("utf-8")) > BCRYPT_MAX_BYTES:
        problems.append(f"no debe superar {BCRYPT_MAX_BYTES} bytes (use una clave más corta)")
    if not any(c.islower() for c in password):
        problems.append("debe incluir minúsculas")
    if not any(c.isupper() for c in password):
        problems.append("debe incluir mayúsculas")
    if not any(c.isdigit() for c in password):
        problems.append("debe incluir dígitos")
    if not any(not c.isalnum() for c in password):
        problems.append("debe incluir un carácter especial")
    if password != password.strip():
        problems.append("no debe empezar ni terminar con espacios")

    norm = _normalize(password)
    core = re.sub(r"[^a-z0-9@]", "", norm)
    if _is_common_or_trivial_variant(norm, core):
        problems.append("es una contraseña común o fácil de adivinar")
    if re.search(r"(.)\1{3,}", norm):
        problems.append("no debe repetir el mismo carácter 4 veces seguidas")
    if any(seq[i : i + 5] in norm for seq in _SEQUENCES for i in range(len(seq) - 4)):
        problems.append("no debe contener secuencias como 12345 o abcde")

    personal: list[str] = []
    if email:
        personal.append(_normalize(email.split("@", 1)[0]))
    if full_name:
        personal.extend(_normalize(part) for part in re.split(r"\s+", full_name.strip()))
    for token in personal:
        token = re.sub(r"[^a-z0-9]", "", token)
        if len(token) >= 4 and token in core:
            problems.append("no debe contener su nombre ni su correo")
            break
    return problems


def password_policy_message(problems: list[str]) -> str:
    return "La contraseña no cumple la política de seguridad: " + "; ".join(problems) + "."


def generate_temporary_password(length: int = 16) -> str:
    """Contraseña temporal aleatoria que cumple la política."""
    alphabet_lower = "abcdefghijkmnpqrstuvwxyz"
    alphabet_upper = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    digits = "23456789"
    symbols = "!@#$%*-_=+?"
    pool = alphabet_lower + alphabet_upper + digits + symbols
    while True:
        chars = [
            secrets.choice(alphabet_lower),
            secrets.choice(alphabet_upper),
            secrets.choice(digits),
            secrets.choice(symbols),
            *(secrets.choice(pool) for _ in range(length - 4)),
        ]
        secrets.SystemRandom().shuffle(chars)
        candidate = "".join(chars)
        if not validate_password_strength(candidate):
            return candidate
