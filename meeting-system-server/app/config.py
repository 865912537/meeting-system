"""集中配置：所有参数来自环境变量，启动时校验并快速失败。"""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = "development"
    secret_key: str = "dev-only-secret-change-me"
    access_token_expire_minutes: int = 480
    database_url: str = "sqlite:///./meeting_system.db"
    # 附件统一存放在服务根目录下的 file 文件夹，文件名格式：原文件名_时间戳.后缀
    upload_dir: str = "./file"
    max_upload_size: int = 10 * 1024 * 1024
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def upload_path(self) -> Path:
        return Path(self.upload_dir).resolve()

    def validate(self) -> None:
        if self.access_token_expire_minutes <= 0:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES 必须大于 0")
        if self.max_upload_size <= 0:
            raise ValueError("MAX_UPLOAD_SIZE 必须大于 0")
        if self.is_production and self.secret_key == "dev-only-secret-change-me":
            raise ValueError("生产环境必须设置强随机的 SECRET_KEY")


settings = Settings()
settings.validate()
