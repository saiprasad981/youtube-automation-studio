from __future__ import annotations

import base64
import ctypes
import hashlib
import hmac
import json
import os
import secrets
import sys
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet

from app.core.config import STORAGE_ROOT, settings

KEYRING_SERVICE = "YouTubeAutomationStudio"
MASTER_KEY_FILE = STORAGE_ROOT / ".master.key"
VAULT_FILE = STORAGE_ROOT / ".vault.bin"


def _dpapi_protect(data: bytes) -> bytes:
    """Protect bytes using Windows DPAPI when running on Windows; passthrough on non-Windows."""
    if sys.platform != "win32":
        return data
    try:
        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        in_blob = DATA_BLOB(len(data), buf)
        out_blob = DATA_BLOB()
        if crypt32.CryptProtectData(ctypes.byref(in_blob), "YAS", None, None, None, 0, ctypes.byref(out_blob)):
            try:
                return ctypes.string_at(out_blob.pbData, out_blob.cbData)
            finally:
                kernel32.LocalFree(out_blob.pbData)
    except Exception:
        pass
    return data


def _dpapi_unprotect(data: bytes) -> bytes:
    if sys.platform != "win32":
        return data
    try:
        class DATA_BLOB(ctypes.Structure):
            _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]

        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32
        buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        in_blob = DATA_BLOB(len(data), buf)
        out_blob = DATA_BLOB()
        if crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)):
            try:
                return ctypes.string_at(out_blob.pbData, out_blob.cbData)
            finally:
                kernel32.LocalFree(out_blob.pbData)
    except Exception:
        pass
    return data


class SecretStore:
    """Secure secret & token encryption manager backed by Windows Credential Manager + DPAPI Fernet vault."""

    def __init__(self, vault_path: Path | None = None, master_key_path: Path | None = None):
        self.vault_path = vault_path or VAULT_FILE
        self.master_key_path = master_key_path or MASTER_KEY_FILE
        self._fernet = Fernet(self._get_or_create_master_key())

    def _get_or_create_master_key(self) -> bytes:
        env_key = os.environ.get("STUDIO_MASTER_KEY")
        if env_key:
            return env_key.encode("utf-8")

        try:
            import keyring
            stored = keyring.get_password(KEYRING_SERVICE, "master_fernet_key")
            if stored:
                return stored.encode("utf-8")
        except Exception:
            pass

        if self.master_key_path.exists():
            raw = self.master_key_path.read_bytes()
            unprotected = _dpapi_unprotect(raw)
            return unprotected

        new_key = Fernet.generate_key()
        try:
            import keyring
            keyring.set_password(KEYRING_SERVICE, "master_fernet_key", new_key.decode("utf-8"))
        except Exception:
            pass
        self.master_key_path.parent.mkdir(parents=True, exist_ok=True)
        self.master_key_path.write_bytes(_dpapi_protect(new_key))
        return new_key

    def encrypt_str(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt_str(self, token: str) -> str:
        return self._fernet.decrypt(token.encode("utf-8")).decode("utf-8")

    def encrypt_json(self, payload: dict[str, Any]) -> str:
        return self.encrypt_str(json.dumps(payload))

    def decrypt_json(self, token: str) -> dict[str, Any]:
        return json.loads(self.decrypt_str(token))

    def _read_vault(self) -> dict[str, str]:
        if not self.vault_path.exists():
            return {}
        try:
            raw = self.vault_path.read_bytes()
            decrypted = self._fernet.decrypt(raw).decode("utf-8")
            return json.loads(decrypted)
        except Exception:
            return {}

    def _write_vault(self, data: dict[str, str]) -> None:
        self.vault_path.parent.mkdir(parents=True, exist_ok=True)
        encrypted = self._fernet.encrypt(json.dumps(data).encode("utf-8"))
        self.vault_path.write_bytes(encrypted)

    def set_secret(self, name: str, value: str) -> None:
        stored_in_keyring = False
        try:
            import keyring
            keyring.set_password(KEYRING_SERVICE, name, value)
            stored_in_keyring = True
        except Exception:
            pass
        vault = self._read_vault()
        vault[name] = value
        self._write_vault(vault)
        if not stored_in_keyring:
            return

    def get_secret(self, name: str) -> str | None:
        try:
            import keyring
            val = keyring.get_password(KEYRING_SERVICE, name)
            if val:
                return val
        except Exception:
            pass
        vault = self._read_vault()
        return vault.get(name)

    def delete_secret(self, name: str) -> None:
        try:
            import keyring
            keyring.delete_password(KEYRING_SERVICE, name)
        except Exception:
            pass
        vault = self._read_vault()
        if name in vault:
            del vault[name]
            self._write_vault(vault)


_secret_store: SecretStore | None = None


def get_secret_store() -> SecretStore:
    global _secret_store
    if _secret_store is None:
        _secret_store = SecretStore()
    return _secret_store


def mask_api_key(key: str) -> str:
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}...{key[-4:]}"


def validate_safe_path(path_str: str, must_exist: bool = False) -> Path:
    """Resolve and validate a local filesystem path, rejecting null bytes and unsafe patterns."""
    if not path_str or "\x00" in path_str:
        raise ValueError("Invalid filesystem path")
    p = Path(path_str).expanduser().resolve()
    if must_exist and not p.exists():
        raise FileNotFoundError(f"Path does not exist: {p}")
    return p


def _session_signing_key() -> bytes:
    if settings.studio_session_secret:
        return settings.studio_session_secret.encode("utf-8")
    store = get_secret_store()
    sec = store.get_secret("studio_session_secret")
    if not sec:
        sec = secrets.token_hex(32)
        store.set_secret("studio_session_secret", sec)
    return sec.encode("utf-8")


def create_session_token(username: str) -> str:
    payload = base64.urlsafe_b64encode(json.dumps({"u": username, "n": secrets.token_hex(8)}).encode("utf-8")).decode("utf-8")
    sig = hmac.new(_session_signing_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"


def verify_session_token(token: str) -> str | None:
    if not token or "." not in token:
        return None
    try:
        payload, sig = token.rsplit(".", 1)
        expected = hmac.new(_session_signing_key(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(base64.urlsafe_b64decode(payload.encode("utf-8")).decode("utf-8"))
        return data.get("u")
    except Exception:
        return None
