import os
from functools import lru_cache
from typing import Optional, List
from datetime import timedelta

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings
from pathlib import Path


class Settings(BaseSettings):
    app_name: str = "Text2Video API"
    app_version: str = "2.0.0"
    debug: bool = Field(default=False)
    api_prefix: str = "/api/v1"
    
    secret_key: str = Field(default="your-secret-key-change-in-production-please")
    algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=60 * 24)
    
    database_url: str = Field(default="sqlite:///./data/text2video.db")
    
    openai_api_key: Optional[str] = Field(default=None)
    openai_model: str = Field(default="gpt-4-turbo-preview")
    openai_base_url: Optional[str] = Field(default="https://api.openai.com/v1")
    openai_timeout: int = Field(default=60)
    openai_max_retries: int = Field(default=3)
    
    ffmpeg_path: str = Field(default="ffmpeg")
    ffprobe_path: str = Field(default="ffprobe")
    
    base_dir: Path = Path(__file__).resolve().parent.parent.parent.parent
    data_dir: Path = Field(default=None)
    temp_dir: Path = Field(default=None)
    output_dir: Path = Field(default=None)
    upload_dir: Path = Field(default=None)
    log_dir: Path = Field(default=None)
    
    max_upload_size: int = Field(default=50 * 1024 * 1024)
    allowed_upload_types: List[str] = Field(default=[
        ".xlsx", ".xls", ".xlsm",
        ".csv",
        ".json",
        ".md", ".markdown",
        ".txt"
    ])
    allowed_mime_types: List[str] = Field(default=[
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-excel",
        "text/csv",
        "application/json",
        "text/markdown",
        "text/plain"
    ])
    
    max_concurrent_tasks: int = Field(default=2)
    max_task_retries: int = Field(default=1)
    task_timeout_seconds: int = Field(default=60 * 30)
    
    max_video_duration: int = Field(default=300)
    min_video_duration: int = Field(default=5)
    default_video_width: int = Field(default=1920)
    default_video_height: int = Field(default=1080)
    default_fps: int = Field(default=30)
    
    temp_file_ttl_hours: int = Field(default=24)
    output_file_ttl_days: int = Field(default=7)
    task_history_retention_days: int = Field(default=30)
    
    log_level: str = Field(default="INFO")
    log_format: str = Field(default="json")
    
    cors_origins: List[str] = Field(default=[
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:8080",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:8080"
    ])
    
    @field_validator("data_dir", mode="before")
    @classmethod
    def set_data_dir(cls, v, info):
        if v is None:
            return info.data["base_dir"] / "data"
        return Path(v)
    
    @field_validator("temp_dir", mode="before")
    @classmethod
    def set_temp_dir(cls, v, info):
        if v is None:
            return info.data["base_dir"] / "data" / "temp"
        return Path(v)
    
    @field_validator("output_dir", mode="before")
    @classmethod
    def set_output_dir(cls, v, info):
        if v is None:
            return info.data["base_dir"] / "data" / "output"
        return Path(v)
    
    @field_validator("upload_dir", mode="before")
    @classmethod
    def set_upload_dir(cls, v, info):
        if v is None:
            return info.data["base_dir"] / "data" / "uploads"
        return Path(v)
    
    @field_validator("log_dir", mode="before")
    @classmethod
    def set_log_dir(cls, v, info):
        if v is None:
            return info.data["base_dir"] / "data" / "logs"
        return Path(v)
    
    def ensure_directories(self):
        for dir_path in [
            self.data_dir,
            self.temp_dir,
            self.output_dir,
            self.upload_dir,
            self.log_dir
        ]:
            dir_path.mkdir(parents=True, exist_ok=True)
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
