from enum import Enum
from typing import Optional, List, Dict, Any, Union
from pydantic import BaseModel, Field


class ChartType(str, Enum):
    LINE = "line"
    BAR = "bar"
    PIE = "pie"
    DOUGHNUT = "doughnut"
    RADAR = "radar"
    POLAR_AREA = "polarArea"
    SCATTER = "scatter"
    BUBBLE = "bubble"


class TransitionType(str, Enum):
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


class ContentType(str, Enum):
    TEXT = "text"
    CHART = "chart"
    IMAGE = "image"
    VIDEO = "video"
    CODE = "code"
    TABLE = "table"


class VideoStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class ChartConfig(BaseModel):
    chart_type: ChartType = Field(default=ChartType.LINE, description="图表类型")
    title: Optional[str] = Field(default=None, description="图表标题")
    data: Dict[str, Any] = Field(description="图表数据")
    options: Optional[Dict[str, Any]] = Field(default=None, description="图表选项")
    colors: Optional[List[str]] = Field(default=None, description="自定义颜色列表")


class TransitionEffect(BaseModel):
    type: TransitionType = Field(default=TransitionType.FADE, description="转场类型")
    duration: float = Field(default=1.0, description="转场持续时间（秒）", ge=0.1, le=5.0)
    easing: Optional[str] = Field(default="easeInOutCubic", description="缓动函数")


class AudioConfig(BaseModel):
    url: Optional[str] = Field(default=None, description="音频文件URL或路径")
    volume: float = Field(default=0.5, description="音量", ge=0.0, le=1.0)
    start_time: Optional[float] = Field(default=0.0, description="开始时间（秒）")
    end_time: Optional[float] = Field(default=None, description="结束时间（秒）")
    loop: bool = Field(default=False, description="是否循环播放")


class TimelineSegment(BaseModel):
    id: str = Field(description="片段唯一标识")
    content_type: ContentType = Field(description="内容类型")
    duration: float = Field(description="持续时间（秒）", ge=0.1)
    start_time: float = Field(default=0.0, description="开始时间（秒）")
    
    content: Optional[str] = Field(default=None, description="文本内容或HTML")
    chart_config: Optional[ChartConfig] = Field(default=None, description="图表配置")
    image_url: Optional[str] = Field(default=None, description="图片URL或路径")
    
    title: Optional[str] = Field(default=None, description="片段标题")
    subtitle: Optional[str] = Field(default=None, description="片段副标题")
    description: Optional[str] = Field(default=None, description="片段描述")
    
    transition_in: Optional[TransitionEffect] = Field(default=None, description="入场转场效果")
    transition_out: Optional[TransitionEffect] = Field(default=None, description="出场转场效果")
    
    style: Optional[Dict[str, Any]] = Field(default=None, description="自定义样式")
    animations: Optional[List[Dict[str, Any]]] = Field(default=None, description="动画配置")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "seg-1",
                "content_type": "text",
                "duration": 5.0,
                "start_time": 0.0,
                "title": "欢迎",
                "content": "这是一个示例文本片段",
                "transition_in": {"type": "fade", "duration": 1.0}
            }
        }


class TemplateConfig(BaseModel):
    name: str = Field(default="default", description="模板名称")
    theme: str = Field(default="modern", description="主题名称")
    primary_color: str = Field(default="#3B82F6", description="主色调")
    secondary_color: str = Field(default="#10B981", description="次要颜色")
    accent_color: str = Field(default="#F59E0B", description="强调色")
    background_color: str = Field(default="#1F2937", description="背景色")
    text_color: str = Field(default="#F9FAFB", description="文字颜色")
    font_family: str = Field(default="Inter, sans-serif", description="字体")
    layout: str = Field(default="center", description="布局方式")
    show_progress: bool = Field(default=True, description="是否显示进度条")
    show_timeline: bool = Field(default=False, description="是否显示时间轴")


class VideoRequest(BaseModel):
    id: Optional[str] = Field(default=None, description="请求唯一标识")
    prompt: str = Field(description="自然语言指令或描述")
    source_type: Optional[str] = Field(default="text", description="数据源类型: text, excel, csv, git_log, markdown")
    source_data: Optional[str] = Field(default=None, description="原始数据（可选，当source_type不是text时使用）")
    
    width: int = Field(default=1920, description="视频宽度", ge=100, le=4096)
    height: int = Field(default=1080, description="视频高度", ge=100, le=4096)
    fps: int = Field(default=30, description="帧率", ge=1, le=120)
    total_duration: Optional[float] = Field(default=None, description="总时长（秒），不指定则自动计算")
    
    template_config: Optional[TemplateConfig] = Field(default=None, description="模板配置")
    audio_config: Optional[AudioConfig] = Field(default=None, description="音频配置")
    segments: Optional[List[TimelineSegment]] = Field(default=None, description="时间轴片段（可选，不指定则由LLM自动生成）")
    
    output_filename: Optional[str] = Field(default=None, description="输出文件名")
    output_format: str = Field(default="mp4", description="输出格式")
    
    additional_options: Optional[Dict[str, Any]] = Field(default=None, description="额外选项")
    
    class Config:
        json_schema_extra = {
            "example": {
                "prompt": "根据以下营销文案生成一个30秒的产品宣传视频，包含销售趋势图表和关键数据展示",
                "source_type": "text",
                "width": 1920,
                "height": 1080,
                "fps": 30,
                "template_config": {
                    "theme": "modern",
                    "primary_color": "#3B82F6"
                }
            }
        }


class VideoResponse(BaseModel):
    id: str = Field(description="任务唯一标识")
    status: VideoStatus = Field(default=VideoStatus.PENDING, description="处理状态")
    message: str = Field(default="任务已创建", description="状态消息")
    
    request_params: Optional[Dict[str, Any]] = Field(default=None, description="请求参数")
    generated_segments: Optional[List[TimelineSegment]] = Field(default=None, description="生成的时间轴片段")
    template_path: Optional[str] = Field(default=None, description="生成的HTML模板路径")
    
    output_path: Optional[str] = Field(default=None, description="输出视频路径")
    output_url: Optional[str] = Field(default=None, description="输出视频访问URL")
    file_size: Optional[int] = Field(default=None, description="文件大小（字节）")
    duration: Optional[float] = Field(default=None, description="视频时长（秒）")
    resolution: Optional[str] = Field(default=None, description="分辨率")
    
    created_at: Optional[str] = Field(default=None, description="创建时间")
    completed_at: Optional[str] = Field(default=None, description="完成时间")
    error: Optional[str] = Field(default=None, description="错误信息")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "vid_abc123",
                "status": "completed",
                "message": "视频生成完成",
                "output_path": "./output/vid_abc123.mp4",
                "duration": 30.0,
                "resolution": "1920x1080"
            }
        }


class LLMResponse(BaseModel):
    segments: List[TimelineSegment] = Field(description="生成的时间轴片段列表")
    template_config: Optional[TemplateConfig] = Field(default=None, description="推荐的模板配置")
    audio_config: Optional[AudioConfig] = Field(default=None, description="推荐的音频配置")
    total_duration: float = Field(description="总时长（秒）")
    reasoning: str = Field(description="生成说明和推理过程")


class ProgressUpdate(BaseModel):
    task_id: str = Field(description="任务ID")
    stage: str = Field(description="当前阶段")
    progress: float = Field(description="进度百分比", ge=0, le=100)
    message: str = Field(default="", description="进度消息")
    eta: Optional[float] = Field(default=None, description="预计剩余时间（秒）")
