"""Local MCP security helpers: 0600 token file, HMAC-SHA256 handshake, opt-in exec guard."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import stat
import time
from dataclasses import dataclass
from pathlib import Path

DEFAULT_TOKEN_FILE = Path.home() / ".meshmind" / "mcp_token"
DEFAULT_MAX_SKEW_SECONDS = 300


class SecurityError(PermissionError):
    """Raised when local MCP authentication or policy checks fail."""


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_hex(nbytes)


def write_token_file(path: Path = DEFAULT_TOKEN_FILE, token: str | None = None) -> tuple[Path, str]:
    """Create or rotate a token file with strict 0600 permissions."""
    value = token or generate_token()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Create with restrictive permissions before writing content.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, value.encode("utf-8"))
    finally:
        os.close(fd)
    os.chmod(path, 0o600)
    return path, value


def read_token_file(path: Path = DEFAULT_TOKEN_FILE, *, enforce_mode: bool = True) -> str:
    """Read a local MCP token, verifying that it is not readable by group/others."""
    path = Path(path)
    if not path.is_file():
        raise SecurityError(f"MCP token file not found: {path}")
    if enforce_mode and os.name == "posix":
        mode = stat.S_IMODE(path.stat().st_mode)
        if mode & 0o077:
            raise SecurityError(
                f"Insecure permissions ({oct(mode)}) on MCP token file {path}. Expected 0600."
            )
    token = path.read_text(encoding="utf-8").strip()
    if len(token) < 32:
        raise SecurityError("MCP token is too short (expected at least 32 characters).")
    return token


def compute_handshake_mac(token: str, nonce: str, timestamp: int) -> str:
    """Compute HMAC-SHA256 signature for a local socket handshake."""
    payload = f"{nonce}:{timestamp}".encode("utf-8")
    return hmac.new(token.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_handshake_mac(
    token: str,
    nonce: str,
    timestamp: int,
    signature: str,
    *,
    max_skew_seconds: int = DEFAULT_MAX_SKEW_SECONDS,
    now: int | None = None,
) -> bool:
    """Verify HMAC-SHA256 handshake signature and timestamp freshness."""
    current = int(time.time()) if now is None else int(now)
    if abs(current - int(timestamp)) > max_skew_seconds:
        return False
    expected = compute_handshake_mac(token, nonce, timestamp)
    return hmac.compare_digest(expected, signature)


@dataclass
class ExecutionPolicy:
    """Runtime policy governing high-risk tools such as arbitrary Python execution.

    `blender_exec_python` is always disabled by default (opt-in only).
    """

    allow_exec_python: bool = False

    def require_exec_python(self) -> None:
        if not self.allow_exec_python:
            raise SecurityError(
                "blender_exec_python is disabled by default. "
                "Enable it explicitly with --allow-exec-python or "
                "MESHMIND_ALLOW_EXEC_PYTHON=1."
            )

    @classmethod
    def from_env(cls) -> ExecutionPolicy:
        raw = os.environ.get("MESHMIND_ALLOW_EXEC_PYTHON", "").strip().lower()
        return cls(allow_exec_python=raw in {"1", "true", "yes", "on"})
