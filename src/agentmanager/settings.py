from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .secrets import SecretStore, data_dir
from .store import atomic_write_json


class SettingsError(RuntimeError):
    pass


class AppSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    base_url: str = ""
    model: str = ""
    input_price_per_million: float = Field(default=0.0, ge=0.0)
    output_price_per_million: float = Field(default=0.0, ge=0.0)
    remember_key: bool = False


class SettingsStore:
    def __init__(self, path: Path | None = None, secret_store: SecretStore | None = None):
        self.path = path or data_dir() / "settings.json"
        self.secret_store = secret_store or SecretStore()

    def load(self) -> tuple[AppSettings, str | None]:
        if not self.path.exists():
            return AppSettings(), None
        try:
            settings = AppSettings.model_validate_json(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, ValidationError) as error:
            raise SettingsError("本机设置文件无法读取或格式无效") from error
        key = self.secret_store.load() if settings.remember_key else None
        return settings, key

    def save(self, settings: AppSettings, api_key: str) -> None:
        if settings.remember_key and not api_key:
            raise ValueError("选择记住密钥时必须提供 API Key")
        if settings.remember_key:
            self.secret_store.save(api_key)
        else:
            self.secret_store.clear()
        atomic_write_json(self.path, settings)
