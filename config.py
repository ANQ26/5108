from functools import lru_cache
from typing import Optional
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    openai_api_key: str = ""
    openai_model: str = "gpt-4-turbo-preview"
    openai_base_url: Optional[str] = "https://api.openai.com/v1"
    
    app_name: str = "Text2Video Pipeline"
    app_version: str = "1.0.0"
    debug: bool = True
    
    video_output_path: str = "./output"
    temp_path: str = "./temp"
    template_path: str = "./templates"
    static_path: str = "./static"
    
    default_video_width: int = 1920
    default_video_height: int = 1080
    default_fps: int = 30
    default_duration: int = 30
    
    ffmpeg_path: str = "ffmpeg"
    
    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
