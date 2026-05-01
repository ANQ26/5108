import os
import json
import uuid
from pathlib import Path
from typing import Optional, Dict, Any, List
from datetime import datetime

from jinja2 import Environment, FileSystemLoader, select_autoescape

from config import get_settings
from app.models.schemas import (
    LLMResponse,
    TimelineSegment,
    TemplateConfig,
    AudioConfig,
    ChartType,
    TransitionType,
    ContentType
)


class TemplateGenerator:
    def __init__(self):
        self.settings = get_settings()
        self.template_path = Path(self.settings.template_path)
        self.static_path = Path(self.settings.static_path)
        self.temp_path = Path(self.settings.temp_path)
        
        self.template_path.mkdir(parents=True, exist_ok=True)
        self.static_path.mkdir(parents=True, exist_ok=True)
        self.temp_path.mkdir(parents=True, exist_ok=True)
        
        self.jinja_env = Environment(
            loader=FileSystemLoader(str(self.template_path)),
            autoescape=select_autoescape(['html', 'xml'])
        )
        self.jinja_env.filters['tojson'] = self._tojson_filter
        
    def _tojson_filter(self, value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, default=str)
    
    def generate_template(
        self,
        llm_response: LLMResponse,
        video_width: int = 1920,
        video_height: int = 1080,
        fps: int = 30,
        custom_template: Optional[str] = None
    ) -> Dict[str, Any]:
        template_id = f"template_{uuid.uuid4().hex[:12]}"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        segments = llm_response.segments
        template_config = llm_response.template_config or TemplateConfig()
        audio_config = llm_response.audio_config
        
        total_duration = llm_response.total_duration
        
        self._update_segment_timings(segments)
        
        template_data = {
            "template_id": template_id,
            "timestamp": timestamp,
            "video_width": video_width,
            "video_height": video_height,
            "fps": fps,
            "total_duration": total_duration,
            "segments": [self._prepare_segment(seg) for seg in segments],
            "template_config": self._prepare_template_config(template_config),
            "audio_config": self._prepare_audio_config(audio_config) if audio_config else None,
            "transitions": self._generate_transitions_css(),
            "chart_configs": self._extract_chart_configs(segments),
            "is_recording_mode": True
        }
        
        html_content = self._render_html(template_data, custom_template)
        
        output_file = self.temp_path / f"{template_id}_{timestamp}.html"
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(html_content)
        
        return {
            "template_id": template_id,
            "output_path": str(output_file),
            "total_duration": total_duration,
            "segments_count": len(segments),
            "video_width": video_width,
            "video_height": video_height,
            "fps": fps
        }
    
    def _update_segment_timings(self, segments: List[TimelineSegment]) -> None:
        current_time = 0.0
        for segment in segments:
            segment.start_time = current_time
            current_time += segment.duration
    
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
    
    def _prepare_template_config(self, config: TemplateConfig) -> Dict[str, Any]:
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
    
    def _prepare_audio_config(self, config: AudioConfig) -> Dict[str, Any]:
        return {
            "url": config.url,
            "volume": config.volume,
            "start_time": config.start_time,
            "end_time": config.end_time,
            "loop": config.loop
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
    
    def _render_html(self, data: Dict[str, Any], custom_template: Optional[str] = None) -> str:
        if custom_template:
            template = self.jinja_env.from_string(custom_template)
        else:
            template = self.jinja_env.from_string(self._get_default_template())
        
        return template.render(**data)
    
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
