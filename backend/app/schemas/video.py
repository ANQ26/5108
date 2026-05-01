from typing import Optional, List, Dict, Any
from datetime import datetime
from uuid import UUID
from enum import Enum as PyEnum

from pydantic import BaseModel, Field


class ChartType(str, PyEnum):
    LINE = "line"
    BAR = "bar"
    PIE = "pie"
    DOUGHNUT = "doughnut"
    RADAR = "radar"
    POLAR_AREA = "polarArea"
    SCATTER = "scatter"
    BUBBLE = "bubble"


class TransitionType(str, PyEnum):
    FADE = "fade"
    SLIDE_LEFT = "slideLeft"
    SLIDE_RIGHT = "slideRight"
    SLIDE_UP = "slideUp"
    SLIDE_DOWN = "slideDown"
    ZOOM_IN = "zoomIn"
    ZOOM_OUT = "zoomOut"
    ROTATE = "rotate"
    FLIP_X = "flipX"
    FLIP_Y = "flipY"
    CROSSFADE = "crossfade"
    WIPE = "wipe"
    DISSOLVE = "dissolve"


class ContentType(str, PyEnum):
    TEXT = "text"
    CHART = "chart"
    IMAGE = "image"
    VIDEO = "video"
    CODE = "code"
    TABLE = "table"


class ChartConfig(BaseModel):
    chart_type: ChartType = Field(default=ChartType.LINE)
    title: Optional[str] = None
    data: Dict[str, Any] = Field(description="Chart data")
    options: Optional[Dict[str, Any]] = None
    colors: Optional[List[str]] = None


class TransitionEffect(BaseModel):
    type: TransitionType = Field(default=TransitionType.FADE)
    duration: float = Field(default=1.0, ge=0.1, le=5.0)
    easing: Optional[str] = Field(default="easeInOutCubic")


class TimelineSegment(BaseModel):
    id: str
    content_type: ContentType
    duration: float = Field(ge=0.1)
    start_time: float = Field(default=0.0)
    
    content: Optional[str] = None
    chart_config: Optional[ChartConfig] = None
    image_url: Optional[str] = None
    
    title: Optional[str] = None
    subtitle: Optional[str] = None
    description: Optional[str] = None
    
    transition_in: Optional[TransitionEffect] = None
    transition_out: Optional[TransitionEffect] = None
    
    style: Optional[Dict[str, Any]] = None
    animations: Optional[List[Dict[str, Any]]] = None


class TemplateConfig(BaseModel):
    name: str = Field(default="default")
    theme: str = Field(default="modern")
    primary_color: str = Field(default="#3B82F6")
    secondary_color: str = Field(default="#10B981")
    accent_color: str = Field(default="#F59E0B")
    background_color: str = Field(default="#1F2937")
    text_color: str = Field(default="#F9FAFB")
    font_family: str = Field(default="Inter, sans-serif")
    layout: str = Field(default="center")
    show_progress: bool = Field(default=True)
    show_timeline: bool = Field(default=False)


class AudioConfig(BaseModel):
    url: Optional[str] = None
    volume: float = Field(default=0.5, ge=0.0, le=1.0)
    start_time: Optional[float] = Field(default=0.0)
    end_time: Optional[float] = None
    loop: bool = Field(default=False)


class VideoRequest(BaseModel):
    id: Optional[UUID] = None
    prompt: str
    source_type: Optional[str] = "text"
    source_data: Optional[str] = None
    
    width: int = Field(default=1920, ge=100, le=4096)
    height: int = Field(default=1080, ge=100, le=4096)
    fps: int = Field(default=30, ge=1, le=120)
    total_duration: Optional[float] = Field(default=None, ge=1, le=300)
    
    template_config: Optional[TemplateConfig] = None
    audio_config: Optional[AudioConfig] = None
    segments: Optional[List[TimelineSegment]] = None
    
    output_filename: Optional[str] = None
    output_format: str = Field(default="mp4")
    
    additional_options: Optional[Dict[str, Any]] = None


class VideoResponse(BaseModel):
    id: UUID
    status: str
    message: str
    
    request_params: Optional[Dict[str, Any]] = None
    generated_segments: Optional[List[Dict[str, Any]]] = None
    
    output_path: Optional[str] = None
    output_url: Optional[str] = None
    file_size: Optional[int] = None
    duration: Optional[float] = None
    resolution: Optional[str] = None
    
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error: Optional[str] = None


class LLMGeneratedResponse(BaseModel):
    segments: List[TimelineSegment]
    template_config: Optional[TemplateConfig] = None
    audio_config: Optional[AudioConfig] = None
    total_duration: float
    reasoning: str


class RenderProgress(BaseModel):
    stage: str
    progress: float = Field(ge=0, le=100)
    message: str
    eta_seconds: Optional[float] = None
