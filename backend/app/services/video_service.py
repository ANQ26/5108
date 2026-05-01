import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Dict, Any, List, Callable
from uuid import UUID

from sqlalchemy.orm import Session
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from backend.app.core.config import get_settings
from backend.app.core.exceptions import (
    TaskProcessingException,
    ServiceUnavailableException,
    TimeoutException,
    NotFoundException
)
from backend.app.models.task import Task, TaskStatus, TaskStage
from backend.app.models.file import File, FileType
from backend.app.schemas.video import (
    VideoRequest,
    VideoResponse,
    LLMGeneratedResponse,
    TimelineSegment,
    TemplateConfig,
    AudioConfig,
    ChartConfig,
    TransitionEffect,
    ChartType,
    TransitionType,
    ContentType
)
from backend.app.schemas.task import TaskProgress
from backend.app.services.task_service import TaskService

settings = get_settings()
logger = logging.getLogger(__name__)


class LLMService:
    def __init__(self):
        self.settings = settings
        self._client = None
        self.model = settings.openai_model
    
    def _get_client(self):
        if self._client is None:
            try:
                from openai import AsyncOpenAI
                client_kwargs = {
                    "api_key": self.settings.openai_api_key,
                }
                if self.settings.openai_base_url:
                    client_kwargs["base_url"] = self.settings.openai_base_url
                self._client = AsyncOpenAI(**client_kwargs)
            except ImportError:
                logger.warning("OpenAI SDK not installed. LLM features will not be available.")
                self._client = None
        return self._client
    
    def _build_system_prompt(self) -> str:
        return """你是一个专业的视频内容策划和时间轴设计师。你的任务是将用户的自然语言指令转换为结构化的视频时间轴配置。

## 可用的内容类型 (content_type):
- text: 纯文本或HTML内容
- chart: 动态图表（折线图、柱状图、饼图等）
- image: 图片展示
- code: 代码展示
- table: 数据表格

## 可用的图表类型 (chart_type):
- line: 折线图（适合展示趋势变化）
- bar: 柱状图（适合对比数据）
- pie: 饼图（适合展示占比）
- doughnut: 环形图
- radar: 雷达图
- scatter: 散点图

## 可用的转场效果 (transition_type):
- fade: 淡入淡出（推荐用于平滑过渡）
- slideLeft/slideRight/slideUp/slideDown: 滑入滑出
- zoomIn/zoomOut: 缩放
- rotate: 旋转
- flipX/flipY: 翻转动画
- crossfade: 交叉淡入
- wipe: 擦除效果
- dissolve: 溶解效果

## 设计原则：
1. 每个片段时长通常在3-8秒之间
2. 确保转场效果与内容风格匹配
3. 图表数据要合理，符合用户描述的场景
4. 颜色方案要协调一致
5. 总时长要符合用户要求，如未指定则默认为30秒

## 输出格式：
你必须输出一个有效的JSON对象，格式如下：
{
  "segments": [
    {
      "id": "seg-1",
      "content_type": "text",
      "duration": 5.0,
      "start_time": 0.0,
      "title": "开场标题",
      "content": "欢迎观看",
      "transition_in": {"type": "fade", "duration": 1.0},
      "transition_out": {"type": "fade", "duration": 0.5}
    }
  ],
  "template_config": {
    "theme": "modern",
    "primary_color": "#3B82F6",
    "secondary_color": "#10B981"
  },
  "total_duration": 30.0,
  "reasoning": "详细说明你的设计思路"
}

重要提示：
- 所有数值类型要正确（duration是数字，不是字符串）
- 颜色使用十六进制格式，如#3B82F6
- 确保JSON格式完全有效，没有语法错误
- 如果用户提供了数据（如Excel数据、销售数据等），请在图表配置中使用这些数据
"""
    
    def _build_user_prompt(
        self,
        prompt: str,
        source_type: Optional[str] = None,
        source_data: Optional[str] = None,
        total_duration: Optional[float] = None,
        width: int = 1920,
        height: int = 1080
    ) -> str:
        user_prompt = f"用户指令：\n{prompt}\n\n"
        
        user_prompt += f"技术参数：\n"
        user_prompt += f"- 分辨率：{width}x{height}\n"
        if total_duration:
            user_prompt += f"- 总时长：{total_duration}秒\n"
        else:
            user_prompt += f"- 总时长：请根据内容合理设计（推荐20-60秒）\n"
        
        if source_type and source_data:
            user_prompt += f"\n数据源类型：{source_type}\n"
            user_prompt += f"原始数据：\n{source_data}\n"
        
        user_prompt += f"\n请根据以上信息，生成完整的视频时间轴配置。"
        user_prompt += f"如果需要图表，请生成合理的示例数据（或使用提供的原始数据）。"
        
        return user_prompt
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((TimeoutError, ConnectionError, Exception))
    )
    async def generate_timeline(
        self,
        prompt: str,
        source_type: Optional[str] = None,
        source_data: Optional[str] = None,
        total_duration: Optional[float] = None,
        width: int = 1920,
        height: int = 1080
    ) -> LLMGeneratedResponse:
        client = self._get_client()
        
        if not client or not self.settings.openai_api_key:
            logger.warning("OpenAI client not available. Using fallback template.")
            return self._generate_fallback_response(prompt, total_duration)
        
        system_prompt = self._build_system_prompt()
        user_prompt = self._build_user_prompt(
            prompt, source_type, source_data, total_duration, width, height
        )
        
        try:
            response = await client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.7,
                max_tokens=4000,
                response_format={"type": "json_object"}
            )
            
            json_content = response.choices[0].message.content
            parsed_data = self._parse_llm_response(json_content)
            
            return self._validate_and_convert_response(parsed_data)
            
        except Exception as e:
            logger.error(f"LLM generation failed: {e}")
            return self._generate_fallback_response(prompt, total_duration)
    
    def _parse_llm_response(self, content: Optional[str]) -> Dict[str, Any]:
        if not content:
            return {}
        
        json_match = re.search(r'\{[\s\S]*\}', content)
        if json_match:
            try:
                return json.loads(json_match.group())
            except json.JSONDecodeError:
                pass
        
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return {}
    
    def _validate_and_convert_response(self, data: Dict[str, Any]) -> LLMGeneratedResponse:
        segments_data = data.get("segments", [])
        segments: List[TimelineSegment] = []
        current_time = 0.0
        
        for i, seg_data in enumerate(segments_data):
            seg_id = seg_data.get("id", f"seg-{i+1}")
            duration = float(seg_data.get("duration", 5.0))
            start_time = float(seg_data.get("start_time", current_time))
            
            content_type_str = seg_data.get("content_type", "text")
            try:
                content_type = ContentType(content_type_str)
            except ValueError:
                content_type = ContentType.TEXT
            
            chart_config = None
            if content_type == ContentType.CHART and seg_data.get("chart_config"):
                chart_data = seg_data["chart_config"]
                chart_type_str = chart_data.get("chart_type", "bar")
                try:
                    chart_type = ChartType(chart_type_str)
                except ValueError:
                    chart_type = ChartType.BAR
                
                chart_config = ChartConfig(
                    chart_type=chart_type,
                    title=chart_data.get("title"),
                    data=chart_data.get("data", {}),
                    options=chart_data.get("options"),
                    colors=chart_data.get("colors")
                )
            
            transition_in = None
            if seg_data.get("transition_in"):
                trans_data = seg_data["transition_in"]
                trans_type_str = trans_data.get("type", "fade")
                try:
                    trans_type = TransitionType(trans_type_str)
                except ValueError:
                    trans_type = TransitionType.FADE
                transition_in = TransitionEffect(
                    type=trans_type,
                    duration=float(trans_data.get("duration", 1.0)),
                    easing=trans_data.get("easing", "easeInOutCubic")
                )
            
            transition_out = None
            if seg_data.get("transition_out"):
                trans_data = seg_data["transition_out"]
                trans_type_str = trans_data.get("type", "fade")
                try:
                    trans_type = TransitionType(trans_type_str)
                except ValueError:
                    trans_type = TransitionType.FADE
                transition_out = TransitionEffect(
                    type=trans_type,
                    duration=float(trans_data.get("duration", 0.5)),
                    easing=trans_data.get("easing", "easeInOutCubic")
                )
            
            segment = TimelineSegment(
                id=seg_id,
                content_type=content_type,
                duration=duration,
                start_time=start_time,
                content=seg_data.get("content"),
                chart_config=chart_config,
                image_url=seg_data.get("image_url"),
                title=seg_data.get("title"),
                subtitle=seg_data.get("subtitle"),
                description=seg_data.get("description"),
                transition_in=transition_in,
                transition_out=transition_out,
                style=seg_data.get("style"),
                animations=seg_data.get("animations")
            )
            segments.append(segment)
            current_time = start_time + duration
        
        template_config = None
        if data.get("template_config"):
            tc = data["template_config"]
            template_config = TemplateConfig(
                name=tc.get("name", "default"),
                theme=tc.get("theme", "modern"),
                primary_color=tc.get("primary_color", "#3B82F6"),
                secondary_color=tc.get("secondary_color", "#10B981"),
                accent_color=tc.get("accent_color", "#F59E0B"),
                background_color=tc.get("background_color", "#1F2937"),
                text_color=tc.get("text_color", "#F9FAFB"),
                font_family=tc.get("font_family", "Inter, sans-serif"),
                layout=tc.get("layout", "center"),
                show_progress=tc.get("show_progress", True),
                show_timeline=tc.get("show_timeline", False)
            )
        
        audio_config = None
        if data.get("audio_config"):
            ac = data["audio_config"]
            audio_config = AudioConfig(
                url=ac.get("url"),
                volume=float(ac.get("volume", 0.5)),
                start_time=float(ac.get("start_time", 0.0)) if ac.get("start_time") else None,
                end_time=float(ac.get("end_time")) if ac.get("end_time") else None,
                loop=ac.get("loop", False)
            )
        
        total_duration = float(data.get("total_duration", current_time))
        reasoning = data.get("reasoning", "自动生成的时间轴配置")
        
        return LLMGeneratedResponse(
            segments=segments,
            template_config=template_config,
            audio_config=audio_config,
            total_duration=total_duration,
            reasoning=reasoning
        )
    
    def _generate_fallback_response(
        self,
        prompt: str,
        total_duration: Optional[float] = None
    ) -> LLMGeneratedResponse:
        target_duration = total_duration if total_duration else 30.0
        segment_duration = min(5.0, target_duration / 4)
        
        segments = [
            TimelineSegment(
                id="seg-1",
                content_type=ContentType.TEXT,
                duration=segment_duration,
                start_time=0.0,
                title="开场",
                content=prompt[:100] if len(prompt) > 100 else prompt,
                transition_in=TransitionEffect(type=TransitionType.FADE, duration=1.0)
            ),
            TimelineSegment(
                id="seg-2",
                content_type=ContentType.CHART,
                duration=segment_duration,
                start_time=segment_duration,
                title="数据展示",
                chart_config=ChartConfig(
                    chart_type=ChartType.BAR,
                    title="示例数据",
                    data={
                        "labels": ["一季度", "二季度", "三季度", "四季度"],
                        "datasets": [{"label": "销售额", "data": [65, 78, 90, 85]}]
                    }
                ),
                transition_in=TransitionEffect(type=TransitionType.SLIDE_LEFT, duration=0.8)
            ),
            TimelineSegment(
                id="seg-3",
                content_type=ContentType.TEXT,
                duration=segment_duration,
                start_time=segment_duration * 2,
                title="关键信息",
                content="根据您的需求自动生成的视频内容",
                transition_in=TransitionEffect(type=TransitionType.ZOOM_IN, duration=0.6)
            ),
            TimelineSegment(
                id="seg-4",
                content_type=ContentType.TEXT,
                duration=segment_duration,
                start_time=segment_duration * 3,
                title="结束",
                content="感谢观看",
                transition_in=TransitionEffect(type=TransitionType.FADE, duration=1.0),
                transition_out=TransitionEffect(type=TransitionType.FADE, duration=1.0)
            )
        ]
        
        return LLMGeneratedResponse(
            segments=segments,
            template_config=TemplateConfig(
                theme="modern",
                primary_color="#3B82F6",
                secondary_color="#10B981"
            ),
            total_duration=target_duration,
            reasoning="LLM调用失败，使用备用模板生成。请检查API配置。"
        )


class TemplateGeneratorService:
    def __init__(self):
        self.settings = settings
        self.temp_path = Path(self.settings.temp_dir)
        self.temp_path.mkdir(parents=True, exist_ok=True)
    
    def _tojson_filter(self, value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, default=str)
    
    def _prepare_segment(self, segment: TimelineSegment) -> Dict[str, Any]:
        seg_dict = {
            "id": segment.id,
            "content_type": segment.content_type.value if hasattr(segment.content_type, 'value') else segment.content_type,
            "duration": segment.duration,
            "start_time": segment.start_time,
            "end_time": segment.start_time + segment.duration,
            "title": segment.title or "",
            "subtitle": segment.subtitle or "",
            "description": segment.description or "",
            "content": segment.content or "",
            "image_url": segment.image_url,
            "style": segment.style or {},
            "animations": segment.animations or []
        }
        
        if segment.chart_config:
            seg_dict["chart_config"] = {
                "chart_type": segment.chart_config.chart_type.value if hasattr(segment.chart_config.chart_type, 'value') else segment.chart_config.chart_type,
                "title": segment.chart_config.title,
                "data": segment.chart_config.data,
                "options": segment.chart_config.options or {},
                "colors": segment.chart_config.colors or [
                    "#3B82F6", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6", "#EC4899"
                ]
            }
        
        if segment.transition_in:
            seg_dict["transition_in"] = {
                "type": segment.transition_in.type.value if hasattr(segment.transition_in.type, 'value') else segment.transition_in.type,
                "duration": segment.transition_in.duration,
                "easing": segment.transition_in.easing or "easeInOutCubic"
            }
        
        if segment.transition_out:
            seg_dict["transition_out"] = {
                "type": segment.transition_out.type.value if hasattr(segment.transition_out.type, 'value') else segment.transition_out.type,
                "duration": segment.transition_out.duration,
                "easing": segment.transition_out.easing or "easeInOutCubic"
            }
        
        return seg_dict
    
    def _prepare_template_config(self, config: Optional[TemplateConfig]) -> Dict[str, Any]:
        if config is None:
            config = TemplateConfig()
        
        return {
            "name": config.name,
            "theme": config.theme,
            "primary_color": config.primary_color,
            "secondary_color": config.secondary_color,
            "accent_color": config.accent_color,
            "background_color": config.background_color,
            "text_color": config.text_color,
            "font_family": config.font_family,
            "layout": config.layout,
            "show_progress": config.show_progress,
            "show_timeline": config.show_timeline
        }
    
    def _extract_chart_configs(self, segments: List[TimelineSegment]) -> List[Dict[str, Any]]:
        charts = []
        for segment in segments:
            if segment.chart_config:
                charts.append({
                    "segment_id": segment.id,
                    "chart_type": segment.chart_config.chart_type.value if hasattr(segment.chart_config.chart_type, 'value') else segment.chart_config.chart_type,
                    "data": segment.chart_config.data,
                    "options": segment.chart_config.options or {},
                    "colors": segment.chart_config.colors
                })
        return charts
    
    def _generate_transitions_css(self) -> str:
        return """
/* 转场效果 CSS */

/* 淡入淡出 */
.fade-enter {
    opacity: 0;
}
.fade-enter-active {
    opacity: 1;
    transition: opacity var(--transition-duration) ease-in-out;
}
.fade-exit {
    opacity: 1;
}
.fade-exit-active {
    opacity: 0;
    transition: opacity var(--transition-duration) ease-in-out;
}

/* 滑入滑出 - 左 */
.slideLeft-enter {
    transform: translateX(100%);
    opacity: 0;
}
.slideLeft-enter-active {
    transform: translateX(0);
    opacity: 1;
    transition: all var(--transition-duration) ease-out;
}
.slideLeft-exit {
    transform: translateX(0);
    opacity: 1;
}
.slideLeft-exit-active {
    transform: translateX(-100%);
    opacity: 0;
    transition: all var(--transition-duration) ease-in;
}

/* 滑入滑出 - 右 */
.slideRight-enter {
    transform: translateX(-100%);
    opacity: 0;
}
.slideRight-enter-active {
    transform: translateX(0);
    opacity: 1;
    transition: all var(--transition-duration) ease-out;
}
.slideRight-exit {
    transform: translateX(0);
    opacity: 1;
}
.slideRight-exit-active {
    transform: translateX(100%);
    opacity: 0;
    transition: all var(--transition-duration) ease-in;
}

/* 滑入滑出 - 上 */
.slideUp-enter {
    transform: translateY(100%);
    opacity: 0;
}
.slideUp-enter-active {
    transform: translateY(0);
    opacity: 1;
    transition: all var(--transition-duration) ease-out;
}
.slideUp-exit {
    transform: translateY(0);
    opacity: 1;
}
.slideUp-exit-active {
    transform: translateY(-100%);
    opacity: 0;
    transition: all var(--transition-duration) ease-in;
}

/* 滑入滑出 - 下 */
.slideDown-enter {
    transform: translateY(-100%);
    opacity: 0;
}
.slideDown-enter-active {
    transform: translateY(0);
    opacity: 1;
    transition: all var(--transition-duration) ease-out;
}
.slideDown-exit {
    transform: translateY(0);
    opacity: 1;
}
.slideDown-exit-active {
    transform: translateY(100%);
    opacity: 0;
    transition: all var(--transition-duration) ease-in;
}

/* 缩放 */
.zoomIn-enter {
    transform: scale(0.5);
    opacity: 0;
}
.zoomIn-enter-active {
    transform: scale(1);
    opacity: 1;
    transition: all var(--transition-duration) ease-out;
}
.zoomOut-exit {
    transform: scale(1);
    opacity: 1;
}
.zoomOut-exit-active {
    transform: scale(0.5);
    opacity: 0;
    transition: all var(--transition-duration) ease-in;
}

/* 旋转 */
.rotate-enter {
    transform: rotate(-180deg) scale(0.5);
    opacity: 0;
}
.rotate-enter-active {
    transform: rotate(0) scale(1);
    opacity: 1;
    transition: all var(--transition-duration) ease-out;
}
.rotate-exit {
    transform: rotate(0) scale(1);
    opacity: 1;
}
.rotate-exit-active {
    transform: rotate(180deg) scale(0.5);
    opacity: 0;
    transition: all var(--transition-duration) ease-in;
}

/* 翻转 */
.flipX-enter {
    transform: perspective(400px) rotateY(90deg);
    opacity: 0;
}
.flipX-enter-active {
    transform: perspective(400px) rotateY(0);
    opacity: 1;
    transition: all var(--transition-duration) ease-out;
}
.flipX-exit {
    transform: perspective(400px) rotateY(0);
    opacity: 1;
}
.flipX-exit-active {
    transform: perspective(400px) rotateY(-90deg);
    opacity: 0;
    transition: all var(--transition-duration) ease-in;
}

.flipY-enter {
    transform: perspective(400px) rotateX(90deg);
    opacity: 0;
}
.flipY-enter-active {
    transform: perspective(400px) rotateX(0);
    opacity: 1;
    transition: all var(--transition-duration) ease-out;
}
.flipY-exit {
    transform: perspective(400px) rotateX(0);
    opacity: 1;
}
.flipY-exit-active {
    transform: perspective(400px) rotateX(-90deg);
    opacity: 0;
    transition: all var(--transition-duration) ease-in;
}

/* 交叉淡入 */
.crossfade-enter {
    opacity: 0;
}
.crossfade-enter-active {
    opacity: 1;
    transition: opacity var(--transition-duration) ease-in-out;
}
.crossfade-exit {
    opacity: 1;
}
.crossfade-exit-active {
    opacity: 0;
    transition: opacity var(--transition-duration) ease-in-out;
}

/* 擦除效果 */
.wipe-enter {
    clip-path: inset(0 100% 0 0);
}
.wipe-enter-active {
    clip-path: inset(0 0 0 0);
    transition: clip-path var(--transition-duration) ease-in-out;
}
.wipe-exit {
    clip-path: inset(0 0 0 0);
}
.wipe-exit-active {
    clip-path: inset(0 100% 0 0);
    transition: clip-path var(--transition-duration) ease-in-out;
}

/* 溶解效果 */
.dissolve-enter {
    opacity: 0;
    filter: blur(20px);
}
.dissolve-enter-active {
    opacity: 1;
    filter: blur(0);
    transition: all var(--transition-duration) ease-in-out;
}
.dissolve-exit {
    opacity: 1;
    filter: blur(0);
}
.dissolve-exit-active {
    opacity: 0;
    filter: blur(20px);
    transition: all var(--transition-duration) ease-in-out;
}

/* 内容动画 */
@keyframes float {
    0%, 100% { transform: translateY(0); }
    50% { transform: translateY(-10px); }
}

@keyframes pulse {
    0%, 100% { transform: scale(1); }
    50% { transform: scale(1.05); }
}

@keyframes shimmer {
    0% { background-position: -200% center; }
    100% { background-position: 200% center; }
}

@keyframes typing {
    from { width: 0 }
    to { width: 100% }
}

@keyframes blink {
    50% { border-color: transparent }
}

.animate-float {
    animation: float 3s ease-in-out infinite;
}

.animate-pulse {
    animation: pulse 2s ease-in-out infinite;
}
"""
    
    def _get_default_template(self) -> str:
        return '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{{ template_id }} - Text2Video Template</title>
    
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    
    <style>
        :root {
            --primary-color: {{ template_config.primary_color }};
            --secondary-color: {{ template_config.secondary_color }};
            --accent-color: {{ template_config.accent_color }};
            --background-color: {{ template_config.background_color }};
            --text-color: {{ template_config.text_color }};
            --font-family: {{ template_config.font_family }};
            --video-width: {{ video_width }}px;
            --video-height: {{ video_height }}px;
            --transition-duration: 1s;
        }
        
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        html, body {
            width: 100%;
            height: 100%;
            overflow: hidden;
            font-family: var(--font-family);
            background-color: var(--background-color);
            color: var(--text-color);
        }
        
        #video-container {
            width: var(--video-width);
            height: var(--video-height);
            position: relative;
            background: linear-gradient(135deg, var(--background-color) 0%, #111827 100%);
            overflow: hidden;
        }
        
        #video-container::before {
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background: 
                radial-gradient(circle at 20% 80%, rgba(59, 130, 246, 0.1) 0%, transparent 50%),
                radial-gradient(circle at 80% 20%, rgba(16, 185, 129, 0.1) 0%, transparent 50%),
                radial-gradient(circle at 40% 40%, rgba(245, 158, 11, 0.05) 0%, transparent 30%);
            pointer-events: none;
            z-index: 0;
        }
        
        .segment {
            position: absolute;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            display: flex;
            flex-direction: column;
            justify-content: center;
            align-items: center;
            z-index: 1;
            opacity: 0;
            pointer-events: none;
        }
        
        .segment.active {
            opacity: 1;
            pointer-events: auto;
            z-index: 10;
        }
        
        .segment-content {
            text-align: center;
            padding: 40px 60px;
            max-width: 90%;
            position: relative;
            z-index: 2;
        }
        
        .segment-title {
            font-size: 72px;
            font-weight: 800;
            margin-bottom: 20px;
            background: linear-gradient(135deg, var(--text-color) 0%, var(--primary-color) 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            text-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
        }
        
        .segment-subtitle {
            font-size: 36px;
            font-weight: 500;
            margin-bottom: 30px;
            opacity: 0.9;
            color: var(--text-color);
        }
        
        .segment-text {
            font-size: 28px;
            line-height: 1.6;
            opacity: 0.85;
            color: var(--text-color);
            max-width: 1200px;
        }
        
        .chart-container {
            width: 80%;
            height: 60%;
            display: flex;
            justify-content: center;
            align-items: center;
            position: relative;
        }
        
        .chart-title {
            font-size: 36px;
            font-weight: 600;
            margin-bottom: 20px;
            color: var(--text-color);
        }
        
        .chart-wrapper {
            width: 100%;
            height: 100%;
            background: rgba(255, 255, 255, 0.02);
            border-radius: 20px;
            padding: 30px;
            backdrop-filter: blur(10px);
            border: 1px solid rgba(255, 255, 255, 0.1);
        }
        
        .image-container {
            max-width: 80%;
            max-height: 80%;
            display: flex;
            justify-content: center;
            align-items: center;
        }
        
        .image-container img {
            max-width: 100%;
            max-height: 100%;
            border-radius: 20px;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.5);
        }
        
        {% if template_config.show_progress %}
        #progress-bar {
            position: absolute;
            bottom: 0;
            left: 0;
            width: 100%;
            height: 6px;
            background: rgba(255, 255, 255, 0.1);
            z-index: 100;
        }
        
        #progress-fill {
            height: 100%;
            width: 0%;
            background: linear-gradient(90deg, var(--primary-color), var(--accent-color));
            transition: width 0.1s linear;
        }
        {% endif %}
        
        #time-display {
            position: absolute;
            bottom: 20px;
            right: 30px;
            font-size: 24px;
            font-weight: 600;
            color: rgba(255, 255, 255, 0.5);
            z-index: 100;
            font-variant-numeric: tabular-nums;
        }
        
        .decorative-element {
            position: absolute;
            border-radius: 50%;
            filter: blur(80px);
            opacity: 0.3;
            pointer-events: none;
            z-index: 0;
        }
        
        .decor-1 {
            width: 600px;
            height: 600px;
            background: var(--primary-color);
            top: -200px;
            right: -200px;
        }
        
        .decor-2 {
            width: 400px;
            height: 400px;
            background: var(--secondary-color);
            bottom: -100px;
            left: -100px;
        }
        
        .decor-3 {
            width: 300px;
            height: 300px;
            background: var(--accent-color);
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
        }
        
        {{ transitions }}
    </style>
</head>
<body>
    <div id="video-container">
        <div class="decorative-element decor-1"></div>
        <div class="decorative-element decor-2"></div>
        <div class="decorative-element decor-3"></div>
        
        {% for segment in segments %}
        <div id="segment-{{ segment.id }}" class="segment" data-start="{{ segment.start_time }}" data-duration="{{ segment.duration }}" data-end="{{ segment.end_time }}">
            {% if segment.content_type == 'text' %}
            <div class="segment-content">
                {% if segment.title %}
                <h1 class="segment-title">{{ segment.title }}</h1>
                {% endif %}
                {% if segment.subtitle %}
                <h2 class="segment-subtitle">{{ segment.subtitle }}</h2>
                {% endif %}
                {% if segment.content %}
                <p class="segment-text">{{ segment.content }}</p>
                {% endif %}
            </div>
            {% elif segment.content_type == 'chart' %}
            <div class="segment-content" style="width: 100%; height: 100%;">
                {% if segment.chart_config.title %}
                <h2 class="chart-title">{{ segment.chart_config.title }}</h2>
                {% endif %}
                <div class="chart-container">
                    <div class="chart-wrapper">
                        <canvas id="chart-{{ segment.id }}"></canvas>
                    </div>
                </div>
            </div>
            {% elif segment.content_type == 'image' %}
            <div class="image-container">
                {% if segment.image_url %}
                <img src="{{ segment.image_url }}" alt="{{ segment.title or 'Image' }}">
                {% else %}
                <div style="text-align: center; color: rgba(255,255,255,0.5);">
                    <div style="font-size: 120px; margin-bottom: 20px;">🖼️</div>
                    <div style="font-size: 32px;">图片占位</div>
                </div>
                {% endif %}
            </div>
            {% endif %}
        </div>
        {% endfor %}
        
        {% if template_config.show_progress %}
        <div id="progress-bar">
            <div id="progress-fill"></div>
        </div>
        {% endif %}
        
        <div id="time-display">00:00 / {{ '%02d:%02d' % (total_duration // 60, total_duration % 60) }}</div>
    </div>
    
    <script>
        const CONFIG = {
            totalDuration: {{ total_duration }},
            fps: {{ fps }},
            segments: {{ segments | tojson }},
            chartConfigs: {{ chart_configs | tojson }},
            isRecordingMode: {{ is_recording_mode | lower }}
        };
        
        let currentTime = 0;
        let currentSegmentIndex = -1;
        let charts = {};
        let isPlaying = false;
        let animationFrameId = null;
        let lastTimestamp = 0;
        
        function formatTime(seconds) {
            const mins = Math.floor(seconds / 60);
            const secs = Math.floor(seconds % 60);
            return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
        }
        
        function initCharts() {
            const colors = [
                '#3B82F6', '#10B981', '#F59E0B', '#EF4444', 
                '#8B5CF6', '#EC4899', '#06B6D4', '#F97316'
            ];
            
            CONFIG.chartConfigs.forEach(chartConfig => {
                const canvas = document.getElementById(`chart-${chartConfig.segment_id}`);
                if (!canvas) return;
                
                const ctx = canvas.getContext('2d');
                const chartType = chartConfig.chart_type;
                const data = chartConfig.data;
                const options = chartConfig.options || {};
                const chartColors = chartConfig.colors || colors;
                
                let chartData = {
                    labels: data.labels || [],
                    datasets: (data.datasets || []).map((ds, idx) => ({
                        ...ds,
                        backgroundColor: ds.backgroundColor || chartColors[idx % chartColors.length] + 'CC',
                        borderColor: ds.borderColor || chartColors[idx % chartColors.length],
                        borderWidth: ds.borderWidth || 2
                    }))
                };
                
                if (chartType === 'pie' || chartType === 'doughnut') {
                    if (data.datasets && data.datasets.length > 0) {
                        chartData.datasets[0].backgroundColor = data.datasets[0].backgroundColor || chartColors;
                    } else {
                        chartData.datasets = [{
                            data: data.data || [],
                            backgroundColor: chartColors
                        }];
                    }
                }
                
                const defaultOptions = {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: {
                                color: 'rgba(255, 255, 255, 0.9)',
                                font: { size: 18, family: 'Inter' },
                                padding: 20
                            }
                        },
                        tooltip: {
                            backgroundColor: 'rgba(0, 0, 0, 0.8)',
                            titleFont: { size: 16, family: 'Inter' },
                            bodyFont: { size: 14, family: 'Inter' },
                            padding: 12,
                            cornerRadius: 8
                        }
                    },
                    scales: chartType !== 'pie' && chartType !== 'doughnut' && chartType !== 'polarArea' ? {
                        x: {
                            ticks: {
                                color: 'rgba(255, 255, 255, 0.7)',
                                font: { size: 14, family: 'Inter' }
                            },
                            grid: {
                                color: 'rgba(255, 255, 255, 0.1)'
                            }
                        },
                        y: {
                            ticks: {
                                color: 'rgba(255, 255, 255, 0.7)',
                                font: { size: 14, family: 'Inter' }
                            },
                            grid: {
                                color: 'rgba(255, 255, 255, 0.1)'
                            },
                            beginAtZero: true
                        }
                    } : undefined,
                    animation: {
                        duration: 2000,
                        easing: 'easeOutQuart'
                    }
                };
                
                charts[chartConfig.segment_id] = new Chart(ctx, {
                    type: chartType,
                    data: chartData,
                    options: { ...defaultOptions, ...options }
                });
            });
        }
        
        function getActiveSegmentIndex(time) {
            for (let i = 0; i < CONFIG.segments.length; i++) {
                const seg = CONFIG.segments[i];
                if (time >= seg.start_time && time < seg.end_time) {
                    return i;
                }
            }
            return CONFIG.segments.length - 1;
        }
        
        function showSegment(index, transitionType = null) {
            if (index === currentSegmentIndex) return;
            
            const segments = CONFIG.segments;
            const currentSegEl = currentSegmentIndex >= 0 ? 
                document.getElementById(`segment-${segments[currentSegmentIndex].id}`) : null;
            const newSegEl = document.getElementById(`segment-${segments[index].id}`);
            
            if (currentSegEl && newSegEl) {
                const currentSeg = segments[currentSegmentIndex];
                const newSeg = segments[index];
                
                const outTransition = currentSeg.transition_out?.type || 'fade';
                const inTransition = newSeg.transition_in?.type || 'fade';
                
                document.documentElement.style.setProperty(
                    '--transition-duration', 
                    `${Math.max(currentSeg.transition_out?.duration || 0.5, newSeg.transition_in?.duration || 0.5)}s`
                );
                
                currentSegEl.classList.add(`${outTransition}-exit`);
                currentSegEl.classList.add(`${outTransition}-exit-active`);
                
                newSegEl.classList.add(`${inTransition}-enter`);
                newSegEl.classList.add('active');
                
                requestAnimationFrame(() => {
                    newSegEl.classList.add(`${inTransition}-enter-active`);
                });
                
                if (charts[newSeg.id] && !charts[newSeg.id]._animating) {
                    setTimeout(() => {
                        if (charts[newSeg.id]) {
                            charts[newSeg.id].update();
                        }
                    }, 100);
                }
                
                setTimeout(() => {
                    currentSegEl.classList.remove('active');
                    currentSegEl.classList.remove(`${outTransition}-exit`);
                    currentSegEl.classList.remove(`${outTransition}-exit-active`);
                    newSegEl.classList.remove(`${inTransition}-enter`);
                    newSegEl.classList.remove(`${inTransition}-enter-active`);
                }, 1000);
            } else if (newSegEl) {
                newSegEl.classList.add('active');
                
                if (charts[segments[index].id]) {
                    setTimeout(() => {
                        if (charts[segments[index].id]) {
                            charts[segments[index].id].update();
                        }
                    }, 100);
                }
            }
            
            currentSegmentIndex = index;
        }
        
        function updateProgress(time) {
            const progressFill = document.getElementById('progress-fill');
            const timeDisplay = document.getElementById('time-display');
            
            if (progressFill) {
                const progress = (time / CONFIG.totalDuration) * 100;
                progressFill.style.width = `${Math.min(progress, 100)}%`;
            }
            
            if (timeDisplay) {
                timeDisplay.textContent = `${formatTime(time)} / ${formatTime(CONFIG.totalDuration)}`;
            }
        }
        
        function setTime(time) {
            currentTime = Math.max(0, Math.min(time, CONFIG.totalDuration));
            
            const newIndex = getActiveSegmentIndex(currentTime);
            if (newIndex !== currentSegmentIndex) {
                showSegment(newIndex);
            }
            
            updateProgress(currentTime);
        }
        
        function play(timestamp) {
            if (!isPlaying) return;
            
            if (lastTimestamp === 0) {
                lastTimestamp = timestamp;
            }
            
            const delta = (timestamp - lastTimestamp) / 1000;
            lastTimestamp = timestamp;
            
            setTime(currentTime + delta);
            
            if (currentTime >= CONFIG.totalDuration) {
                isPlaying = false;
                if (window.onPlaybackComplete) {
                    window.onPlaybackComplete();
                }
                return;
            }
            
            animationFrameId = requestAnimationFrame(play);
        }
        
        function startPlayback() {
            currentTime = 0;
            currentSegmentIndex = -1;
            lastTimestamp = 0;
            isPlaying = true;
            
            CONFIG.segments.forEach((seg, i) => {
                const el = document.getElementById(`segment-${seg.id}`);
                if (el) {
                    el.classList.remove('active');
                }
            });
            
            showSegment(0);
            animationFrameId = requestAnimationFrame(play);
        }
        
        function stopPlayback() {
            isPlaying = false;
            if (animationFrameId) {
                cancelAnimationFrame(animationFrameId);
                animationFrameId = null;
            }
        }
        
        window.setTime = setTime;
        window.startPlayback = startPlayback;
        window.stopPlayback = stopPlayback;
        window.getCurrentTime = () => currentTime;
        window.getTotalDuration = () => CONFIG.totalDuration;
        
        document.addEventListener('DOMContentLoaded', () => {
            initCharts();
            
            if (CONFIG.isRecordingMode) {
                setTimeout(() => {
                    if (window.onTemplateReady) {
                        window.onTemplateReady();
                    }
                }, 100);
            }
        });
    </script>
</body>
</html>'''
    
    def generate_template(
        self,
        llm_response: LLMGeneratedResponse,
        video_width: int = 1920,
        video_height: int = 1080,
        fps: int = 30
    ) -> Dict[str, Any]:
        import jinja2
        from jinja2 import Environment, BaseLoader
        
        template_id = f"template_{uuid.uuid4().hex[:12]}"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        segments = llm_response.segments
        template_config = llm_response.template_config or TemplateConfig()
        
        current_time = 0.0
        for segment in segments:
            segment.start_time = current_time
            current_time += segment.duration
        
        template_data = {
            "template_id": template_id,
            "timestamp": timestamp,
            "video_width": video_width,
            "video_height": video_height,
            "fps": fps,
            "total_duration": llm_response.total_duration,
            "segments": [self._prepare_segment(seg) for seg in segments],
            "template_config": self._prepare_template_config(template_config),
            "transitions": self._generate_transitions_css(),
            "chart_configs": self._extract_chart_configs(segments),
            "is_recording_mode": True
        }
        
        env = Environment(loader=BaseLoader())
        env.filters['tojson'] = self._tojson_filter
        template = env.from_string(self._get_default_template())
        
        html_content = template.render(**template_data)
        
        output_file = self.temp_path / f"{template_id}_{timestamp}.html"
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        logger.info(f"Template generated: {output_file}")
        
        return {
            "template_id": template_id,
            "output_path": str(output_file),
            "total_duration": llm_response.total_duration,
            "segments_count": len(segments),
            "video_width": video_width,
            "video_height": video_height,
            "fps": fps
        }


class RendererService:
    def __init__(self):
        self.settings = settings
        self.temp_path = Path(self.settings.temp_dir)
        self.output_path = Path(self.settings.output_dir)
        
        self.temp_path.mkdir(parents=True, exist_ok=True)
        self.output_path.mkdir(parents=True, exist_ok=True)
        
        self._browser = None
        self._context = None
        self._playwright = None
        
        self._has_playwright = self._check_playwright()
    
    def _check_playwright(self) -> bool:
        try:
            import playwright
            return True
        except ImportError:
            logger.warning("Playwright not installed. Video rendering will not be available.")
            return False
    
    async def _ensure_browser(self):
        if not self._has_playwright:
            raise RuntimeError("Playwright is not installed. Please install it with 'pip install playwright' and 'playwright install chromium'.")
        
        if self._browser is None:
            from playwright.async_api import async_playwright
            
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=True,
                args=[
                    '--disable-gpu',
                    '--disable-software-rasterizer',
                    '--disable-dev-shm-usage',
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                    '--autoplay-policy=no-user-gesture-required',
                    '--allow-file-access-from-files',
                ]
            )
    
    async def _create_page(self, width: int, height: int):
        if self._context is None:
            self._context = await self._browser.new_context(
                viewport={"width": width, "height": height},
                device_scale_factor=1,
            )
        
        page = await self._context.new_page()
        return page
    
    async def render_to_frames(
        self,
        html_path: str,
        total_duration: float,
        width: int = 1920,
        height: int = 1080,
        fps: int = 30,
        progress_callback: Optional[Callable[[float, str], None]] = None,
        cancellation_check: Optional[Callable[[], bool]] = None
    ) -> Dict[str, Any]:
        await self._ensure_browser()
        
        frame_dir = self.temp_path / f"frames_{uuid.uuid4().hex[:12]}"
        frame_dir.mkdir(parents=True, exist_ok=True)
        
        page = await self._create_page(width, height)
        
        try:
            if progress_callback:
                progress_callback(0.0, "正在加载HTML模板...")
            
            abs_html_path = str(Path(html_path).absolute())
            file_url = f"file://{abs_html_path}"
            
            await page.goto(file_url, wait_until="networkidle", timeout=60000)
            
            template_ready = await page.evaluate("""
                new Promise((resolve) => {
                    if (window.CONFIG) {
                        resolve(true);
                    } else {
                        window.onTemplateReady = () => resolve(true);
                        setTimeout(() => resolve(false), 5000);
                    }
                })
            """)
            
            if progress_callback:
                progress_callback(5.0, "模板加载完成，开始渲染...")
            
            total_frames = int(total_duration * fps)
            frame_duration = 1.0 / fps
            
            frame_files: List[str] = []
            
            for frame_idx in range(total_frames):
                if cancellation_check and cancellation_check():
                    raise TaskProcessingException(
                        message="Rendering cancelled by user",
                        stage="rendering"
                    )
                
                current_time = frame_idx * frame_duration
                
                await page.evaluate(f"""
                    if (window.setTime) {{
                        window.setTime({current_time});
                    }}
                """)
                
                await asyncio.sleep(0.01)
                
                frame_file = frame_dir / f"frame_{frame_idx:06d}.png"
                await page.screenshot(
                    path=str(frame_file),
                    type="png",
                    full_page=False,
                    clip={"x": 0, "y": 0, "width": width, "height": height}
                )
                
                frame_files.append(str(frame_file))
                
                if progress_callback and frame_idx % fps == 0:
                    progress = 5.0 + (frame_idx / total_frames) * 90.0
                    progress_callback(
                        progress,
                        f"正在渲染帧 {frame_idx + 1}/{total_frames} ({current_time:.2f}s)"
                    )
            
            if progress_callback:
                progress_callback(95.0, "渲染完成，准备视频合成...")
            
            return {
                "frame_dir": str(frame_dir),
                "frame_files": frame_files,
                "total_frames": total_frames,
                "fps": fps,
                "width": width,
                "height": height,
                "total_duration": total_duration
            }
            
        except TaskProcessingException:
            raise
        except Exception as e:
            logger.error(f"Rendering error: {e}")
            raise TaskProcessingException(
                message=f"Rendering failed: {str(e)}",
                stage="rendering"
            )
        finally:
            await page.close()
    
    async def close(self):
        if self._context:
            await self._context.close()
            self._context = None
        
        if self._browser:
            await self._browser.close()
            self._browser = None
        
        if self._playwright:
            await self._playwright.stop()
            self._playwright = None


class VideoEncodingService:
    def __init__(self):
        self.settings = settings
        self.output_path = Path(self.settings.output_dir)
        self.temp_path = Path(self.settings.temp_dir)
        self.ffmpeg_path = self.settings.ffmpeg_path
        
        self.output_path.mkdir(parents=True, exist_ok=True)
        self.temp_path.mkdir(parents=True, exist_ok=True)
        
        self._ffmpeg_available = self._check_ffmpeg()
    
    def _check_ffmpeg(self) -> bool:
        try:
            result = subprocess.run(
                [self.ffmpeg_path, '-version'],
                capture_output=True,
                text=True,
                timeout=10
            )
            if result.returncode == 0:
                logger.info(f"FFmpeg found: {self.ffmpeg_path}")
                return True
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
        
        logger.warning(f"FFmpeg not found at {self.ffmpeg_path}. Video encoding may not work.")
        return False
    
    async def frames_to_video(
        self,
        frame_dir: str,
        output_path: Optional[str] = None,
        fps: int = 30,
        width: int = 1920,
        height: int = 1080,
        audio_path: Optional[str] = None,
        progress_callback: Optional[Callable[[float, str], None]] = None
    ) -> Dict[str, Any]:
        if not self._ffmpeg_available:
            raise ServiceUnavailableException(
                message="FFmpeg is not available. Video encoding cannot proceed.",
                service="ffmpeg"
            )
        
        frame_path = Path(frame_dir)
        
        if not frame_path.exists():
            raise NotFoundException(
                message=f"Frame directory not found: {frame_dir}",
                resource_type="directory",
                resource_id=frame_dir
            )
        
        if output_path is None:
            output_file = self.output_path / f"video_{uuid.uuid4().hex[:12]}.mp4"
            output_path = str(output_file)
        else:
            output_file = Path(output_path)
        
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        frame_files = sorted(frame_path.glob("frame_*.png"))
        if not frame_files:
            raise NotFoundException(
                message=f"No frame files found in {frame_dir}",
                resource_type="frames",
                resource_id=frame_dir
            )
        
        total_frames = len(frame_files)
        duration = total_frames / fps
        
        if progress_callback:
            progress_callback(0.0, "正在准备视频编码...")
        
        ffmpeg_cmd = [
            self.ffmpeg_path,
            '-y',
            '-framerate', str(fps),
            '-i', str(frame_path / 'frame_%06d.png'),
            '-c:v', 'libx264',
            '-pix_fmt', 'yuv420p',
            '-preset', 'medium',
            '-crf', '23',
            '-vf', f'scale={width}:{height}:flags=lanczos',
        ]
        
        if audio_path and Path(audio_path).exists():
            ffmpeg_cmd.extend([
                '-i', audio_path,
                '-c:a', 'aac',
                '-b:a', '192k',
                '-map', '0:v:0',
                '-map', '1:a:0',
                '-shortest'
            ])
        
        ffmpeg_cmd.append(str(output_file))
        
        if progress_callback:
            progress_callback(5.0, f"开始编码视频: {total_frames} 帧, {fps} FPS")
        
        try:
            process = await asyncio.create_subprocess_exec(
                *ffmpeg_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, stderr = await process.communicate()
            
            if process.returncode != 0:
                error_msg = stderr.decode('utf-8', errors='ignore') if stderr else "Unknown error"
                logger.error(f"FFmpeg error: {error_msg}")
                raise TaskProcessingException(
                    message=f"Video encoding failed: {error_msg[:500]}",
                    stage="video_encoding"
                )
            
            if progress_callback:
                progress_callback(95.0, "视频编码完成，正在检查输出...")
            
            if not output_file.exists():
                raise TaskProcessingException(
                    message=f"Output file was not created: {output_file}",
                    stage="video_encoding"
                )
            
            file_size = output_file.stat().st_size
            
            if progress_callback:
                progress_callback(100.0, f"视频生成完成: {file_size / 1024 / 1024:.2f} MB")
            
            return {
                "output_path": str(output_file),
                "file_size": file_size,
                "duration": duration,
                "fps": fps,
                "width": width,
                "height": height,
                "total_frames": total_frames,
                "has_audio": audio_path is not None and Path(audio_path).exists()
            }
            
        except TaskProcessingException:
            raise
        except Exception as e:
            logger.error(f"Video generation error: {e}")
            raise TaskProcessingException(
                message=f"Video generation failed: {str(e)}",
                stage="video_encoding"
            )
    
    def cleanup_temp_files(self, frame_dir: str) -> bool:
        try:
            frame_path = Path(frame_dir)
            if frame_path.exists() and frame_path.is_dir():
                shutil.rmtree(frame_path)
                logger.info(f"Cleaned up temp directory: {frame_dir}")
                return True
            return False
        except Exception as e:
            logger.warning(f"Failed to clean up temp files: {e}")
            return False


class VideoService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = settings
        self.llm_service = LLMService()
        self.template_generator = TemplateGeneratorService()
        self.renderer = RendererService()
        self.video_encoder = VideoEncodingService()
        self.task_service = TaskService(db)
    
    def _read_file_data(self, file: File) -> Optional[str]:
        try:
            file_path = Path(file.file_path)
            if not file_path.exists():
                return None
            
            if file.file_type == FileType.EXCEL:
                import pandas as pd
                import io
                
                with open(file_path, 'rb') as f:
                    content = f.read()
                
                df = pd.read_excel(io.BytesIO(content))
                return df.to_csv(index=False)
            
            elif file.file_type in [FileType.CSV, FileType.TEXT, FileType.MARKDOWN, FileType.JSON]:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    return f.read()
            
            return None
            
        except Exception as e:
            logger.error(f"Failed to read file data: {e}")
            return None
    
    async def process_task(
        self,
        task_id: UUID,
        progress_callback: Optional[Callable[[float, str, str], None]] = None
    ) -> Dict[str, Any]:
        task = self.task_service.get_task_by_id(task_id)
        
        def update_progress(progress: float, message: str, stage: Optional[str] = None):
            self.task_service.update_task_progress(
                task_id=task_id,
                progress=progress,
                stage=stage,
                message=message
            )
            if progress_callback:
                progress_callback(progress, message, stage)
        
        try:
            self.task_service.mark_task_started(task_id)
            update_progress(0.0, "任务开始处理", "initializing")
            
            source_data = None
            if task.file_id:
                file = self.db.query(File).filter(File.id == task.file_id).first()
                if file:
                    source_data = self._read_file_data(file)
            
            update_progress(5.0, "正在调用大语言模型生成时间轴...", "llm_processing")
            
            llm_response = await self.llm_service.generate_timeline(
                prompt=task.prompt,
                source_type=task.source_type,
                source_data=source_data,
                total_duration=task.video_duration,
                width=task.video_width,
                height=task.video_height
            )
            
            task.segments = [s.model_dump() for s in llm_response.segments]
            task.template_config = llm_response.template_config.model_dump() if llm_response.template_config else None
            task.audio_config = llm_response.audio_config.model_dump() if llm_response.audio_config else None
            task.video_duration = llm_response.total_duration
            
            self.db.commit()
            
            update_progress(20.0, "正在生成HTML模板...", "template_generating")
            
            template_result = self.template_generator.generate_template(
                llm_response=llm_response,
                video_width=task.video_width,
                video_height=task.video_height,
                fps=task.video_fps
            )
            
            task.template_path = template_result["output_path"]
            self.db.commit()
            
            update_progress(30.0, "正在渲染视频帧...", "rendering")
            
            def cancellation_check() -> bool:
                return self.task_service.is_cancelled(task_id)
            
            render_result = await self.renderer.render_to_frames(
                html_path=template_result["output_path"],
                total_duration=llm_response.total_duration,
                width=task.video_width,
                height=task.video_height,
                fps=task.video_fps,
                progress_callback=lambda p, msg: update_progress(30.0 + p * 0.4, msg, "rendering"),
                cancellation_check=cancellation_check
            )
            
            task.frame_dir = render_result["frame_dir"]
            self.db.commit()
            
            update_progress(75.0, "正在编码视频...", "video_encoding")
            
            audio_path = None
            if task.audio_config and task.audio_config.get("url"):
                audio_path = task.audio_config["url"]
            
            encode_result = await self.video_encoder.frames_to_video(
                frame_dir=render_result["frame_dir"],
                output_path=None,
                fps=task.video_fps,
                width=task.video_width,
                height=task.video_height,
                audio_path=audio_path,
                progress_callback=lambda p, msg: update_progress(75.0 + p * 0.2, msg, "video_encoding")
            )
            
            update_progress(95.0, "正在清理临时文件...", "cleanup")
            
            self.video_encoder.cleanup_temp_files(render_result["frame_dir"])
            
            try:
                template_path = Path(template_result["output_path"])
                if template_path.exists():
                    template_path.unlink()
            except Exception:
                pass
            
            self.task_service.mark_task_completed(
                task_id=task_id,
                output_path=encode_result["output_path"],
                file_size=encode_result["file_size"],
                duration=encode_result["duration"]
            )
            
            update_progress(100.0, "视频生成完成！", "cleanup")
            
            return {
                "task_id": task_id,
                "success": True,
                "output_path": encode_result["output_path"],
                "file_size": encode_result["file_size"],
                "duration": encode_result["duration"],
                "segments_count": len(llm_response.segments)
            }
            
        except TaskProcessingException as e:
            self.task_service.mark_task_failed(
                task_id=task_id,
                error_message=e.message,
                error_details={"stage": e.details.get("stage")}
            )
            raise
        
        except Exception as e:
            logger.error(f"Task processing failed: {e}")
            self.task_service.mark_task_failed(
                task_id=task_id,
                error_message=str(e),
                error_details={}
            )
            raise TaskProcessingException(
                message=f"Task processing failed: {str(e)}",
                task_id=str(task_id)
            )
    
    async def close(self):
        await self.renderer.close()
