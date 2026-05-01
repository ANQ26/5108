import os
import uuid
import asyncio
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any, List
from contextlib import asynccontextmanager

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from starlette.requests import Request

from config import get_settings
from app.models.schemas import (
    VideoRequest,
    VideoResponse,
    VideoStatus,
    ProgressUpdate,
    LLMResponse
)
from app.services.llm_service import LLMService
from app.services.data_processor import DataProcessor
from app.services.template_generator import TemplateGenerator
from app.services.renderer import Renderer
from app.services.video_generator import VideoGenerator

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

settings = get_settings()

tasks: Dict[str, Dict[str, Any]] = {}


class TaskStatus(BaseModel):
    task_id: str
    status: VideoStatus
    progress: float = 0.0
    stage: str = "pending"
    message: str = ""
    error: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    created_at: str = ""


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Text2Video Pipeline...")
    
    templates_path = Path(settings.template_path)
    static_path = Path(settings.static_path)
    output_path = Path(settings.video_output_path)
    temp_path = Path(settings.temp_path)
    
    for p in [templates_path, static_path, output_path, temp_path]:
        p.mkdir(parents=True, exist_ok=True)
    
    yield
    
    logger.info("Shutting down Text2Video Pipeline...")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan
)

try:
    static_path = Path(settings.static_path)
    static_path.mkdir(parents=True, exist_ok=True)
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")
except Exception as e:
    logger.warning(f"Could not mount static files: {e}")

templates = Jinja2Templates(directory="templates")


async def process_video_task(task_id: str, request: VideoRequest):
    global tasks
    
    tasks[task_id]["status"] = VideoStatus.PROCESSING
    tasks[task_id]["stage"] = "initializing"
    tasks[task_id]["progress"] = 0.0
    tasks[task_id]["message"] = "任务初始化中..."
    
    llm_service = LLMService()
    data_processor = DataProcessor()
    template_generator = TemplateGenerator()
    renderer = Renderer()
    video_generator = VideoGenerator()
    
    def update_progress(progress: float, message: str):
        tasks[task_id]["progress"] = progress
        tasks[task_id]["message"] = message
        logger.info(f"[{task_id}] Progress: {progress:.1f}% - {message}")
    
    try:
        processed_data = None
        if request.source_type != "text" and request.source_data:
            update_progress(5.0, "正在处理数据源...")
            source_type = data_processor.detect_source_type(request.source_data)
            
            if source_type == "excel" or source_type == "csv":
                if os.path.isfile(request.source_data):
                    processed_data = data_processor.process_file(request.source_data)
                else:
                    processed_data = {"type": source_type, "data": request.source_data}
            elif source_type == "git_log":
                processed_data = data_processor.process_git_log(request.source_data)
            elif source_type in ["json", "json_string"]:
                processed_data = {"type": "json", "data": request.source_data}
            
            if processed_data:
                processed_text = data_processor.prepare_for_llm(processed_data)
                request.prompt = f"{request.prompt}\n\n以下是数据源信息：\n{processed_text}"
        
        update_progress(10.0, "正在分析需求并生成时间轴...")
        
        llm_response: LLMResponse = await llm_service.generate_timeline(
            prompt=request.prompt,
            source_type=request.source_type,
            source_data=request.source_data,
            total_duration=request.total_duration,
            width=request.width,
            height=request.height
        )
        
        tasks[task_id]["generated_segments"] = [
            seg.model_dump() for seg in llm_response.segments
        ]
        tasks[task_id]["reasoning"] = llm_response.reasoning
        
        update_progress(25.0, f"已生成 {len(llm_response.segments)} 个时间轴片段，总时长 {llm_response.total_duration}秒")
        
        update_progress(30.0, "正在生成HTML5时间轴模板...")
        
        template_result = template_generator.generate_template(
            llm_response=llm_response,
            video_width=request.width,
            video_height=request.height,
            fps=request.fps
        )
        
        tasks[task_id]["template_path"] = template_result["output_path"]
        
        update_progress(40.0, f"模板已生成: {template_result['output_path']}")
        
        update_progress(45.0, "启动无头浏览器进行渲染...")
        
        def render_progress(progress: float, message: str):
            adjusted_progress = 45.0 + (progress / 100.0) * 45.0
            update_progress(adjusted_progress, message)
        
        render_result = await renderer.render_to_frames(
            html_path=template_result["output_path"],
            total_duration=llm_response.total_duration,
            width=request.width,
            height=request.height,
            fps=request.fps,
            progress_callback=render_progress
        )
        
        update_progress(90.0, "正在编码视频...")
        
        audio_path = None
        if request.audio_config and request.audio_config.url:
            audio_path = request.audio_config.url
        
        output_filename = request.output_filename or f"video_{task_id}.mp4"
        output_path = str(Path(settings.video_output_path) / output_filename)
        
        video_result = await video_generator.frames_to_video(
            frame_dir=render_result["frame_dir"],
            output_path=output_path,
            fps=request.fps,
            width=request.width,
            height=request.height,
            audio_path=audio_path,
            progress_callback=lambda p, m: update_progress(90.0 + (p / 100.0) * 8.0, m)
        )
        
        update_progress(99.0, "正在清理临时文件...")
        
        video_generator.cleanup_temp_files(render_result["frame_dir"])
        
        await renderer.close()
        
        tasks[task_id]["status"] = VideoStatus.COMPLETED
        tasks[task_id]["progress"] = 100.0
        tasks[task_id]["stage"] = "completed"
        tasks[task_id]["message"] = "视频生成完成"
        tasks[task_id]["result"] = {
            "output_path": video_result["output_path"],
            "file_size": video_result["file_size"],
            "duration": video_result["duration"],
            "resolution": f"{video_result['width']}x{video_result['height']}",
            "fps": video_result["fps"]
        }
        
        logger.info(f"[{task_id}] Task completed successfully!")
        
    except Exception as e:
        logger.error(f"[{task_id}] Task failed: {e}", exc_info=True)
        tasks[task_id]["status"] = VideoStatus.FAILED
        tasks[task_id]["stage"] = "failed"
        tasks[task_id]["error"] = str(e)
        tasks[task_id]["message"] = f"任务失败: {str(e)[:100]}"
        
        try:
            await renderer.close()
        except Exception:
            pass


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    html_content = '''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Text2Video Pipeline - 智能文本转视频系统</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <style>
        :root {
            --primary: #3B82F6;
            --primary-dark: #2563EB;
            --secondary: #10B981;
            --accent: #F59E0B;
            --danger: #EF4444;
            --bg-dark: #111827;
            --bg-card: #1F2937;
            --bg-input: #374151;
            --text-primary: #F9FAFB;
            --text-secondary: #9CA3AF;
            --border: #4B5563;
            --success: #10B981;
        }
        
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, var(--bg-dark) 0%, #0F172A 100%);
            min-height: 100vh;
            color: var(--text-primary);
            line-height: 1.6;
        }
        
        .container {
            max-width: 1400px;
            margin: 0 auto;
            padding: 20px;
        }
        
        header {
            text-align: center;
            padding: 40px 20px;
            margin-bottom: 30px;
        }
        
        .logo {
            font-size: 48px;
            font-weight: 800;
            background: linear-gradient(135deg, var(--primary), var(--secondary));
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            margin-bottom: 10px;
        }
        
        .tagline {
            font-size: 18px;
            color: var(--text-secondary);
        }
        
        .grid {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 30px;
        }
        
        @media (max-width: 1024px) {
            .grid {
                grid-template-columns: 1fr;
            }
        }
        
        .card {
            background: var(--bg-card);
            border-radius: 20px;
            padding: 30px;
            border: 1px solid var(--border);
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3);
        }
        
        .card-header {
            font-size: 24px;
            font-weight: 700;
            margin-bottom: 25px;
            padding-bottom: 15px;
            border-bottom: 1px solid var(--border);
            display: flex;
            align-items: center;
            gap: 12px;
        }
        
        .card-icon {
            width: 40px;
            height: 40px;
            background: linear-gradient(135deg, var(--primary), var(--primary-dark));
            border-radius: 12px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 20px;
        }
        
        .form-group {
            margin-bottom: 20px;
        }
        
        label {
            display: block;
            margin-bottom: 8px;
            font-weight: 600;
            color: var(--text-secondary);
            font-size: 14px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }
        
        input[type="text"],
        input[type="number"],
        select,
        textarea {
            width: 100%;
            padding: 14px 18px;
            background: var(--bg-input);
            border: 2px solid var(--border);
            border-radius: 12px;
            color: var(--text-primary);
            font-size: 16px;
            transition: all 0.3s ease;
            font-family: inherit;
        }
        
        input[type="text"]:focus,
        input[type="number"]:focus,
        select:focus,
        textarea:focus {
            outline: none;
            border-color: var(--primary);
            box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.2);
        }
        
        textarea {
            min-height: 120px;
            resize: vertical;
            line-height: 1.8;
        }
        
        .row {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 20px;
        }
        
        @media (max-width: 640px) {
            .row {
                grid-template-columns: 1fr;
            }
        }
        
        .btn {
            padding: 16px 32px;
            border: none;
            border-radius: 12px;
            font-size: 16px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s ease;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            gap: 10px;
        }
        
        .btn-primary {
            background: linear-gradient(135deg, var(--primary), var(--primary-dark));
            color: white;
            box-shadow: 0 4px 20px rgba(59, 130, 246, 0.4);
        }
        
        .btn-primary:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 30px rgba(59, 130, 246, 0.5);
        }
        
        .btn-primary:disabled {
            opacity: 0.6;
            cursor: not-allowed;
            transform: none;
        }
        
        .btn-secondary {
            background: var(--bg-input);
            color: var(--text-primary);
            border: 2px solid var(--border);
        }
        
        .btn-secondary:hover {
            border-color: var(--primary);
        }
        
        .file-upload {
            border: 2px dashed var(--border);
            border-radius: 16px;
            padding: 40px;
            text-align: center;
            cursor: pointer;
            transition: all 0.3s ease;
            background: var(--bg-input);
        }
        
        .file-upload:hover,
        .file-upload.dragover {
            border-color: var(--primary);
            background: rgba(59, 130, 246, 0.1);
        }
        
        .file-upload-icon {
            font-size: 48px;
            margin-bottom: 15px;
        }
        
        .file-upload-text {
            color: var(--text-secondary);
        }
        
        .file-upload input {
            display: none;
        }
        
        .progress-section {
            display: none;
        }
        
        .progress-section.active {
            display: block;
        }
        
        .progress-bar-container {
            background: var(--bg-input);
            border-radius: 100px;
            height: 12px;
            overflow: hidden;
            margin: 15px 0;
        }
        
        .progress-bar {
            height: 100%;
            background: linear-gradient(90deg, var(--primary), var(--secondary));
            border-radius: 100px;
            transition: width 0.3s ease;
            width: 0%;
        }
        
        .progress-text {
            display: flex;
            justify-content: space-between;
            color: var(--text-secondary);
            font-size: 14px;
        }
        
        .status-badge {
            display: inline-flex;
            align-items: center;
            padding: 8px 16px;
            border-radius: 100px;
            font-size: 14px;
            font-weight: 600;
        }
        
        .status-pending {
            background: rgba(245, 158, 11, 0.2);
            color: #F59E0B;
        }
        
        .status-processing {
            background: rgba(59, 130, 246, 0.2);
            color: #3B82F6;
        }
        
        .status-completed {
            background: rgba(16, 185, 129, 0.2);
            color: #10B981;
        }
        
        .status-failed {
            background: rgba(239, 68, 68, 0.2);
            color: #EF4444;
        }
        
        .result-section {
            display: none;
            margin-top: 30px;
        }
        
        .result-section.active {
            display: block;
        }
        
        .result-item {
            display: flex;
            justify-content: space-between;
            padding: 15px 0;
            border-bottom: 1px solid var(--border);
        }
        
        .result-label {
            color: var(--text-secondary);
        }
        
        .result-value {
            font-weight: 600;
            color: var(--text-primary);
        }
        
        .steps {
            display: flex;
            justify-content: space-between;
            margin-bottom: 30px;
        }
        
        .step {
            display: flex;
            flex-direction: column;
            align-items: center;
            text-align: center;
            flex: 1;
            position: relative;
        }
        
        .step:not(:last-child)::after {
            content: '';
            position: absolute;
            top: 20px;
            left: 50%;
            width: 100%;
            height: 2px;
            background: var(--border);
        }
        
        .step.active:not(:last-child)::after,
        .step.completed:not(:last-child)::after {
            background: var(--primary);
        }
        
        .step-number {
            width: 42px;
            height: 42px;
            background: var(--bg-input);
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 700;
            margin-bottom: 10px;
            z-index: 1;
            border: 2px solid var(--border);
        }
        
        .step.active .step-number {
            background: var(--primary);
            border-color: var(--primary);
            box-shadow: 0 0 20px rgba(59, 130, 246, 0.5);
        }
        
        .step.completed .step-number {
            background: var(--secondary);
            border-color: var(--secondary);
        }
        
        .step-text {
            font-size: 12px;
            color: var(--text-secondary);
        }
        
        .step.active .step-text,
        .step.completed .step-text {
            color: var(--text-primary);
        }
        
        .spinner {
            width: 20px;
            height: 20px;
            border: 2px solid transparent;
            border-top-color: currentColor;
            border-radius: 50%;
            animation: spin 1s linear infinite;
        }
        
        @keyframes spin {
            to { transform: rotate(360deg); }
        }
        
        .error-message {
            background: rgba(239, 68, 68, 0.1);
            border: 1px solid var(--danger);
            border-radius: 12px;
            padding: 16px;
            color: #FCA5A5;
            margin-top: 20px;
        }
        
        .quick-examples {
            margin-top: 20px;
        }
        
        .example-title {
            font-size: 14px;
            color: var(--text-secondary);
            margin-bottom: 12px;
        }
        
        .example-tags {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
        }
        
        .example-tag {
            background: var(--bg-input);
            border: 1px solid var(--border);
            border-radius: 100px;
            padding: 8px 16px;
            font-size: 13px;
            cursor: pointer;
            transition: all 0.2s ease;
        }
        
        .example-tag:hover {
            border-color: var(--primary);
            background: rgba(59, 130, 246, 0.1);
        }
        
        .download-btn {
            display: inline-flex;
            align-items: center;
            gap: 10px;
            padding: 14px 28px;
            background: linear-gradient(135deg, var(--secondary), #059669);
            color: white;
            border-radius: 12px;
            text-decoration: none;
            font-weight: 600;
            transition: all 0.3s ease;
        }
        
        .download-btn:hover {
            transform: translateY(-2px);
            box-shadow: 0 8px 30px rgba(16, 185, 129, 0.4);
        }
        
        .hidden {
            display: none !important;
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div class="logo">🎬 Text2Video</div>
            <div class="tagline">智能文本转视频系统 - 结合LLM与HyperFrames渲染理念</div>
        </header>
        
        <div id="create-section">
            <div class="grid">
                <div class="card">
                    <div class="card-header">
                        <div class="card-icon">✍️</div>
                        视频描述
                    </div>
                    
                    <div class="form-group">
                        <label>数据源类型</label>
                        <select id="sourceType">
                            <option value="text">纯文本 / 营销文案</option>
                            <option value="excel">Excel / CSV 报表</option>
                            <option value="git_log">Git 提交日志</option>
                            <option value="markdown">Markdown 文档</option>
                        </select>
                    </div>
                    
                    <div class="form-group">
                        <label for="prompt">描述您想要的视频</label>
                        <textarea id="prompt" placeholder="例如：生成一个30秒的产品宣传视频，展示2024年销售数据趋势，包含柱状图和折线图，使用现代科技风格..."></textarea>
                    </div>
                    
                    <div class="form-group hidden" id="fileUploadGroup">
                        <label>上传数据文件</label>
                        <div class="file-upload" id="fileUpload">
                            <div class="file-upload-icon">📁</div>
                            <div class="file-upload-text">点击或拖拽文件到此处<br>支持 .xlsx, .xls, .csv, .md, .txt</div>
                            <input type="file" id="fileInput" accept=".xlsx,.xls,.csv,.md,.txt">
                        </div>
                        <div id="fileName" class="hidden" style="margin-top: 10px; padding: 10px; background: var(--bg-input); border-radius: 8px;">
                            <span id="fileNameText"></span>
                            <button type="button" id="removeFile" style="margin-left: 10px; background: none; border: none; color: var(--danger); cursor: pointer;">✕</button>
                        </div>
                    </div>
                    
                    <div class="quick-examples">
                        <div class="example-title">快速示例（点击填充）:</div>
                        <div class="example-tags">
                            <span class="example-tag" data-prompt="生成一个30秒的产品发布宣传视频，包含：开场标题、产品特性列表、用户增长趋势图（近6个月数据）、价格对比表格、结尾CTA。使用现代科技风格，蓝色主色调。">📦 产品发布</span>
                            <span class="example-tag" data-prompt="根据以下销售数据生成年度报告视频：Q1销售额120万，Q2 150万，Q3 180万，Q4 220万。包含柱状图和折线图，展示增长趋势。时长45秒。">📊 销售报告</span>
                            <span class="example-tag" data-prompt="将以下Git提交记录转换为开发进度视频：本月共156次提交，修复28个bug，新增12个功能。包含提交趋势图和贡献者排行榜。">💻 开发进度</span>
                            <span class="example-tag" data-prompt="生成一个欢迎介绍视频：第一帧显示公司Logo和名称，第二帧显示核心价值观，第三帧显示团队照片，第四帧显示联系方式。总时长20秒，淡入淡出转场。">👋 公司介绍</span>
                        </div>
                    </div>
                </div>
                
                <div class="card">
                    <div class="card-header">
                        <div class="card-icon">⚙️</div>
                        视频参数
                    </div>
                    
                    <div class="row">
                        <div class="form-group">
                            <label>分辨率</label>
                            <select id="resolution">
                                <option value="1920x1080">1080p (1920×1080)</option>
                                <option value="1280x720">720p (1280×720)</option>
                                <option value="1080x1920">竖屏 1080×1920</option>
                                <option value="1080x1080">方形 1080×1080</option>
                            </select>
                        </div>
                        <div class="form-group">
                            <label>帧率 (FPS)</label>
                            <select id="fps">
                                <option value="30" selected>30 FPS</option>
                                <option value="24">24 FPS (电影感)</option>
                                <option value="60">60 FPS (流畅)</option>
                            </select>
                        </div>
                    </div>
                    
                    <div class="row">
                        <div class="form-group">
                            <label>目标时长 (秒)</label>
                            <input type="number" id="duration" value="30" min="5" max="300">
                        </div>
                        <div class="form-group">
                            <label>主题风格</label>
                            <select id="theme">
                                <option value="modern">现代科技</option>
                                <option value="corporate">商务专业</option>
                                <option value="creative">创意活泼</option>
                                <option value="minimal">简约清新</option>
                            </select>
                        </div>
                    </div>
                    
                    <div class="form-group">
                        <label>主色调</label>
                        <div style="display: flex; gap: 10px; flex-wrap: wrap;">
                            <label style="cursor: pointer;">
                                <input type="radio" name="color" value="#3B82F6" checked style="display: none;">
                                <div style="width: 40px; height: 40px; background: #3B82F6; border-radius: 8px; border: 3px solid transparent;" class="color-option selected"></div>
                            </label>
                            <label style="cursor: pointer;">
                                <input type="radio" name="color" value="#10B981" style="display: none;">
                                <div style="width: 40px; height: 40px; background: #10B981; border-radius: 8px; border: 3px solid transparent;" class="color-option"></div>
                            </label>
                            <label style="cursor: pointer;">
                                <input type="radio" name="color" value="#F59E0B" style="display: none;">
                                <div style="width: 40px; height: 40px; background: #F59E0B; border-radius: 8px; border: 3px solid transparent;" class="color-option"></div>
                            </label>
                            <label style="cursor: pointer;">
                                <input type="radio" name="color" value="#EF4444" style="display: none;">
                                <div style="width: 40px; height: 40px; background: #EF4444; border-radius: 8px; border: 3px solid transparent;" class="color-option"></div>
                            </label>
                            <label style="cursor: pointer;">
                                <input type="radio" name="color" value="#8B5CF6" style="display: none;">
                                <div style="width: 40px; height: 40px; background: #8B5CF6; border-radius: 8px; border: 3px solid transparent;" class="color-option"></div>
                            </label>
                            <label style="cursor: pointer;">
                                <input type="radio" name="color" value="#EC4899" style="display: none;">
                                <div style="width: 40px; height: 40px; background: #EC4899; border-radius: 8px; border: 3px solid transparent;" class="color-option"></div>
                            </label>
                        </div>
                    </div>
                    
                    <div class="form-group">
                        <label style="display: flex; align-items: center; gap: 10px; cursor: pointer;">
                            <input type="checkbox" id="showProgress" checked>
                            <span style="text-transform: none; color: var(--text-primary);">显示进度条</span>
                        </label>
                    </div>
                    
                    <div style="margin-top: 30px;">
                        <button id="generateBtn" class="btn btn-primary" style="width: 100%;">
                            <span>🚀 生成视频</span>
                        </button>
                    </div>
                </div>
            </div>
        </div>
        
        <div id="processing-section" class="hidden">
            <div class="card">
                <div class="card-header">
                    <div class="card-icon">⏳</div>
                    正在生成视频
                </div>
                
                <div class="steps">
                    <div class="step active" id="step-1">
                        <div class="step-number">1</div>
                        <div class="step-text">LLM分析需求</div>
                    </div>
                    <div class="step" id="step-2">
                        <div class="step-number">2</div>
                        <div class="step-text">生成时间轴模板</div>
                    </div>
                    <div class="step" id="step-3">
                        <div class="step-number">3</div>
                        <div class="step-text">浏览器渲染帧</div>
                    </div>
                    <div class="step" id="step-4">
                        <div class="step-number">4</div>
                        <div class="step-text">编码MP4视频</div>
                    </div>
                </div>
                
                <div class="progress-bar-container">
                    <div class="progress-bar" id="progressBar"></div>
                </div>
                
                <div class="progress-text">
                    <span id="progressMessage">准备中...</span>
                    <span id="progressPercent">0%</span>
                </div>
                
                <div style="margin-top: 30px; text-align: center;">
                    <div class="status-badge status-processing" id="statusBadge">
                        <span class="spinner"></span>
                        <span id="statusText">处理中</span>
                    </div>
                </div>
            </div>
        </div>
        
        <div id="result-section" class="hidden">
            <div class="card">
                <div class="card-header">
                    <div class="card-icon">✅</div>
                    视频生成完成
                </div>
                
                <div class="result-item">
                    <span class="result-label">输出文件</span>
                    <span class="result-value" id="resultFilename">-</span>
                </div>
                <div class="result-item">
                    <span class="result-label">分辨率</span>
                    <span class="result-value" id="resultResolution">-</span>
                </div>
                <div class="result-item">
                    <span class="result-label">时长</span>
                    <span class="result-value" id="resultDuration">-</span>
                </div>
                <div class="result-item">
                    <span class="result-label">文件大小</span>
                    <span class="result-value" id="resultSize">-</span>
                </div>
                
                <div style="margin-top: 30px; display: flex; gap: 15px; justify-content: center;">
                    <a id="downloadBtn" href="#" class="download-btn" download>
                        📥 下载视频
                    </a>
                    <button id="newTaskBtn" class="btn btn-secondary">
                        🔄 新建任务
                    </button>
                </div>
            </div>
        </div>
        
        <div id="error-section" class="hidden">
            <div class="card">
                <div class="card-header">
                    <div class="card-icon">❌</div>
                    任务失败
                </div>
                <div class="error-message" id="errorMessage">
                    发生未知错误
                </div>
                <div style="margin-top: 20px; text-align: center;">
                    <button id="retryBtn" class="btn btn-secondary">
                        🔄 重试
                    </button>
                </div>
            </div>
        </div>
    </div>
    
    <script>
        const state = {
            currentTaskId: null,
            uploadedFile: null,
            pollInterval: null
        };
        
        const elements = {
            createSection: document.getElementById('create-section'),
            processingSection: document.getElementById('processing-section'),
            resultSection: document.getElementById('result-section'),
            errorSection: document.getElementById('error-section'),
            
            sourceType: document.getElementById('sourceType'),
            prompt: document.getElementById('prompt'),
            fileUploadGroup: document.getElementById('fileUploadGroup'),
            fileUpload: document.getElementById('fileUpload'),
            fileInput: document.getElementById('fileInput'),
            fileName: document.getElementById('fileName'),
            fileNameText: document.getElementById('fileNameText'),
            removeFile: document.getElementById('removeFile'),
            
            resolution: document.getElementById('resolution'),
            fps: document.getElementById('fps'),
            duration: document.getElementById('duration'),
            theme: document.getElementById('theme'),
            
            generateBtn: document.getElementById('generateBtn'),
            
            progressBar: document.getElementById('progressBar'),
            progressMessage: document.getElementById('progressMessage'),
            progressPercent: document.getElementById('progressPercent'),
            statusBadge: document.getElementById('statusBadge'),
            statusText: document.getElementById('statusText'),
            
            resultFilename: document.getElementById('resultFilename'),
            resultResolution: document.getElementById('resultResolution'),
            resultDuration: document.getElementById('resultDuration'),
            resultSize: document.getElementById('resultSize'),
            downloadBtn: document.getElementById('downloadBtn'),
            newTaskBtn: document.getElementById('newTaskBtn'),
            
            errorMessage: document.getElementById('errorMessage'),
            retryBtn: document.getElementById('retryBtn')
        };
        
        function showSection(sectionName) {
            elements.createSection.classList.add('hidden');
            elements.processingSection.classList.add('hidden');
            elements.resultSection.classList.add('hidden');
            elements.errorSection.classList.add('hidden');
            
            const section = document.getElementById(sectionName + '-section');
            if (section) {
                section.classList.remove('hidden');
            }
        }
        
        function updateStep(stepNumber, status) {
            for (let i = 1; i <= 4; i++) {
                const step = document.getElementById(`step-${i}`);
                step.classList.remove('active', 'completed');
                
                if (i < stepNumber || status === 'completed') {
                    step.classList.add('completed');
                } else if (i === stepNumber) {
                    step.classList.add('active');
                }
            }
        }
        
        function updateProgress(progress, message) {
            elements.progressBar.style.width = `${progress}%`;
            elements.progressPercent.textContent = `${Math.round(progress)}%`;
            elements.progressMessage.textContent = message;
            
            if (progress < 25) {
                updateStep(1);
            } else if (progress < 45) {
                updateStep(2);
            } else if (progress < 90) {
                updateStep(3);
            } else {
                updateStep(4);
            }
        }
        
        elements.sourceType.addEventListener('change', (e) => {
            if (e.target.value === 'text') {
                elements.fileUploadGroup.classList.add('hidden');
            } else {
                elements.fileUploadGroup.classList.remove('hidden');
            }
        });
        
        elements.fileUpload.addEventListener('click', () => {
            elements.fileInput.click();
        });
        
        elements.fileUpload.addEventListener('dragover', (e) => {
            e.preventDefault();
            elements.fileUpload.classList.add('dragover');
        });
        
        elements.fileUpload.addEventListener('dragleave', () => {
            elements.fileUpload.classList.remove('dragover');
        });
        
        elements.fileUpload.addEventListener('drop', (e) => {
            e.preventDefault();
            elements.fileUpload.classList.remove('dragover');
            const files = e.dataTransfer.files;
            if (files.length > 0) {
                handleFileSelect(files[0]);
            }
        });
        
        elements.fileInput.addEventListener('change', (e) => {
            if (e.target.files.length > 0) {
                handleFileSelect(e.target.files[0]);
            }
        });
        
        function handleFileSelect(file) {
            state.uploadedFile = file;
            elements.fileNameText.textContent = file.name;
            elements.fileName.classList.remove('hidden');
            elements.fileUpload.style.display = 'none';
        }
        
        elements.removeFile.addEventListener('click', () => {
            state.uploadedFile = null;
            elements.fileInput.value = '';
            elements.fileName.classList.add('hidden');
            elements.fileUpload.style.display = 'block';
        });
        
        document.querySelectorAll('.example-tag').forEach(tag => {
            tag.addEventListener('click', () => {
                elements.prompt.value = tag.dataset.prompt;
            });
        });
        
        document.querySelectorAll('.color-option').forEach((option, index) => {
            option.addEventListener('click', () => {
                document.querySelectorAll('.color-option').forEach(o => {
                    o.classList.remove('selected');
                    o.style.borderColor = 'transparent';
                });
                option.classList.add('selected');
                option.style.borderColor = 'var(--text-primary)';
                
                const radios = document.querySelectorAll('input[name="color"]');
                if (radios[index]) {
                    radios[index].checked = true;
                }
            });
        });
        
        const firstColorOption = document.querySelector('.color-option');
        if (firstColorOption) {
            firstColorOption.style.borderColor = 'var(--text-primary)';
        }
        
        async function generateVideo() {
            const prompt = elements.prompt.value.trim();
            if (!prompt) {
                alert('请输入视频描述');
                return;
            }
            
            const [width, height] = elements.resolution.value.split('x').map(Number);
            const fps = parseInt(elements.fps.value);
            const duration = parseFloat(elements.duration.value);
            const selectedColor = document.querySelector('input[name="color"]:checked')?.value || '#3B82F6';
            
            showSection('processing');
            updateProgress(0, '正在创建任务...');
            
            let formData = new FormData();
            
            const requestData = {
                prompt: prompt,
                source_type: elements.sourceType.value,
                width: width,
                height: height,
                fps: fps,
                total_duration: duration,
                template_config: {
                    theme: elements.theme.value,
                    primary_color: selectedColor,
                    show_progress: document.getElementById('showProgress').checked
                }
            };
            
            formData.append('request', JSON.stringify(requestData));
            
            if (state.uploadedFile) {
                formData.append('file', state.uploadedFile);
            }
            
            try {
                const response = await fetch('/api/generate', {
                    method: 'POST',
                    body: formData
                });
                
                const result = await response.json();
                
                if (!response.ok) {
                    throw new Error(result.detail || '请求失败');
                }
                
                state.currentTaskId = result.task_id;
                startPolling(result.task_id);
                
            } catch (error) {
                console.error('Error:', error);
                showError(error.message);
            }
        }
        
        function startPolling(taskId) {
            if (state.pollInterval) {
                clearInterval(state.pollInterval);
            }
            
            state.pollInterval = setInterval(async () => {
                try {
                    const response = await fetch(`/api/tasks/${taskId}`);
                    const status = await response.json();
                    
                    updateProgress(status.progress, status.message);
                    
                    if (status.status === 'completed') {
                        clearInterval(state.pollInterval);
                        showResult(status.result);
                    } else if (status.status === 'failed') {
                        clearInterval(state.pollInterval);
                        showError(status.error || '任务失败');
                    }
                    
                } catch (error) {
                    console.error('Polling error:', error);
                }
            }, 1000);
        }
        
        function showResult(result) {
            elements.resultFilename.textContent = result.output_path?.split('/').pop() || '-';
            elements.resultResolution.textContent = result.resolution || '-';
            elements.resultDuration.textContent = result.duration ? `${result.duration} 秒` : '-';
            elements.resultSize.textContent = result.file_size ? `${(result.file_size / 1024 / 1024).toFixed(2)} MB` : '-';
            
            const taskId = state.currentTaskId;
            elements.downloadBtn.href = `/api/download/${taskId}`;
            
            showSection('result');
        }
        
        function showError(message) {
            elements.errorMessage.textContent = message;
            showSection('error');
        }
        
        elements.generateBtn.addEventListener('click', generateVideo);
        
        elements.newTaskBtn.addEventListener('click', () => {
            state.currentTaskId = null;
            if (state.pollInterval) {
                clearInterval(state.pollInterval);
                state.pollInterval = null;
            }
            showSection('create');
            updateProgress(0, '准备中...');
            updateStep(0);
        });
        
        elements.retryBtn.addEventListener('click', () => {
            generateVideo();
        });
    </script>
</body>
</html>'''
    return HTMLResponse(content=html_content)


@app.post("/api/generate")
async def generate_video(
    background_tasks: BackgroundTasks,
    request: str = Form(...),
    file: Optional[UploadFile] = File(None)
):
    import json
    
    try:
        request_data = json.loads(request)
        video_request = VideoRequest(**request_data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid request: {e}")
    
    task_id = f"vid_{uuid.uuid4().hex[:12]}"
    created_at = datetime.now().isoformat()
    
    if file:
        temp_file_path = Path(settings.temp_path) / f"{task_id}_{file.filename}"
        content = await file.read()
        with open(temp_file_path, "wb") as f:
            f.write(content)
        video_request.source_data = str(temp_file_path)
    
    global tasks
    tasks[task_id] = {
        "task_id": task_id,
        "status": VideoStatus.PENDING,
        "progress": 0.0,
        "stage": "pending",
        "message": "任务已创建，等待处理...",
        "error": None,
        "result": None,
        "created_at": created_at,
        "request": video_request.model_dump()
    }
    
    background_tasks.add_task(process_video_task, task_id, video_request)
    
    return JSONResponse(content={
        "task_id": task_id,
        "status": VideoStatus.PENDING,
        "message": "任务已创建",
        "created_at": created_at
    })


@app.get("/api/tasks/{task_id}")
async def get_task_status(task_id: str):
    global tasks
    
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task = tasks[task_id]
    
    return JSONResponse(content={
        "task_id": task_id,
        "status": task["status"].value if hasattr(task["status"], "value") else str(task["status"]),
        "progress": task.get("progress", 0.0),
        "stage": task.get("stage", "pending"),
        "message": task.get("message", ""),
        "error": task.get("error"),
        "result": task.get("result")
    })


@app.get("/api/download/{task_id}")
async def download_video(task_id: str):
    global tasks
    
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task = tasks[task_id]
    
    if task["status"] != VideoStatus.COMPLETED:
        raise HTTPException(status_code=400, detail="Task not completed")
    
    result = task.get("result", {})
    output_path = result.get("output_path")
    
    if not output_path or not Path(output_path).exists():
        raise HTTPException(status_code=404, detail="Video file not found")
    
    return FileResponse(
        path=output_path,
        media_type="video/mp4",
        filename=Path(output_path).name
    )


@app.get("/api/health")
async def health_check():
    return JSONResponse(content={
        "status": "healthy",
        "app_name": settings.app_name,
        "version": settings.app_version,
        "debug": settings.debug
    })


@app.get("/api/templates/{template_id}")
async def get_template_preview(template_id: str):
    temp_path = Path(settings.temp_path)
    template_files = list(temp_path.glob(f"template_{template_id}*.html"))
    
    if not template_files:
        raise HTTPException(status_code=404, detail="Template not found")
    
    return FileResponse(
        path=str(template_files[0]),
        media_type="text/html"
    )
