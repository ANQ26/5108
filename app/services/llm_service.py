import json
import re
from typing import Optional, Dict, Any, List
from openai import AsyncOpenAI

from config import get_settings
from app.models.schemas import (
    LLMResponse,
    TimelineSegment,
    ChartConfig,
    TemplateConfig,
    AudioConfig,
    TransitionEffect,
    ChartType,
    TransitionType,
    ContentType
)


class LLMService:
    def __init__(self):
        self.settings = get_settings()
        self.client = self._init_client()
        self.model = self.settings.openai_model
        
    def _init_client(self) -> AsyncOpenAI:
        client_kwargs = {
            "api_key": self.settings.openai_api_key,
        }
        if self.settings.openai_base_url:
            client_kwargs["base_url"] = self.settings.openai_base_url
        return AsyncOpenAI(**client_kwargs)
    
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
    
    async def generate_timeline(
        self,
        prompt: str,
        source_type: Optional[str] = None,
        source_data: Optional[str] = None,
        total_duration: Optional[float] = None,
        width: int = 1920,
        height: int = 1080
    ) -> LLMResponse:
        system_prompt = self._build_system_prompt()
        user_prompt = self._build_user_prompt(
            prompt, source_type, source_data, total_duration, width, height
        )
        
        try:
            response = await self.client.chat.completions.create(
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
    
    def _validate_and_convert_response(self, data: Dict[str, Any]) -> LLMResponse:
        segments_data = data.get("segments", [])
        segments = []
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
        
        return LLMResponse(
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
    ) -> LLMResponse:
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
        
        return LLMResponse(
            segments=segments,
            template_config=TemplateConfig(
                theme="modern",
                primary_color="#3B82F6",
                secondary_color="#10B981"
            ),
            total_duration=target_duration,
            reasoning="LLM调用失败，使用备用模板生成。请检查API配置。"
        )
    
    async def enhance_prompt(self, prompt: str) -> str:
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "你是一个专业的视频策划师。用户会给你一个简单的视频需求描述，请将其扩展为更详细、更具体的视频策划方案。"
                    },
                    {
                        "role": "user",
                        "content": f"请扩展这个视频需求描述，使其更加详细和具体：\n{prompt}"
                    }
                ],
                temperature=0.8,
                max_tokens=1000
            )
            
            return response.choices[0].message.content or prompt
        except Exception:
            return prompt
