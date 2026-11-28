import ctypes
import os
import tempfile
from pathlib import Path


class SecretStoreError(RuntimeError):
    pass


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_ulong), ("pbData", ctypes.POINTER(ctypes.c_byte))]


_ENTROPY = b"AgentManager-secret-store-v1"
_CRYPTPROTECT_UI_FORBIDDEN = 0x1


def data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    return Path(base) / "AgentManager" if base else Path.home() / "AppData" / "Local" / "AgentManager"


def _blob(data: bytes) -> _DataBlob:
    buffer = ctypes.create_string_buffer(data, len(data))
    return _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))


def _crypt(data: bytes, protect: bool) -> bytes:
    if os.name != "nt":
        raise SecretStoreError("密钥加密仅支持 Windows DPAPI")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    source = _blob(data)
    entropy = _blob(_ENTROPY)
    output = _DataBlob()
    function = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    function.argtypes = [
        ctypes.POINTER(_DataBlob),
        ctypes.c_wchar_p,
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(_DataBlob),
    ]
    function.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    success = function(
        ctypes.byref(source),
        None,
        ctypes.byref(entropy),
        None,
        None,
        _CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(output),
    )
    if not success:
        raise SecretStoreError(f"DPAPI 操作失败：Windows 错误 {ctypes.get_last_error()}")
    try:
        return ctypes.string_at(output.pbData, output.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(output.pbData, ctypes.c_void_p))


def protect_secret(secret: str) -> bytes:
    if not secret:
        raise ValueError("密钥不能为空")
    return _crypt(secret.encode("utf-8"), protect=True)


def unprotect_secret(encrypted: bytes) -> str:
    try:
        return _crypt(encrypted, protect=False).decode("utf-8")
    except UnicodeDecodeError as error:
        raise SecretStoreError("DPAPI 解密结果不是有效文本") from error


class SecretStore:
    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "secret.dat"

    def save(self, secret: str) -> None:
        encrypted = protect_secret(secret)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.path.parent, suffix=".tmp", delete=False) as handle:
            handle.write(encrypted)
            temporary = Path(handle.name)
        temporary.replace(self.path)

    def load(self) -> str | None:
        if not self.path.exists():
            return None
        try:
            return unprotect_secret(self.path.read_bytes())
        except OSError as error:
            raise SecretStoreError("无法读取本机密钥文件") from error

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
