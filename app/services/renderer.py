import asyncio
import os
import uuid
import logging
from pathlib import Path
from typing import Optional, Dict, Any, Callable, List
from datetime import datetime

from config import get_settings

logger = logging.getLogger(__name__)

try:
    from playwright.async_api import async_playwright, Browser, Page, BrowserContext
    HAS_PLAYWRIGHT = True
except ImportError:
    HAS_PLAYWRIGHT = False


class Renderer:
    def __init__(self):
        self.settings = get_settings()
        self.temp_path = Path(self.settings.temp_path)
        self.output_path = Path(self.settings.video_output_path)
        
        self.temp_path.mkdir(parents=True, exist_ok=True)
        self.output_path.mkdir(parents=True, exist_ok=True)
        
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.playwright = None
        
        if not HAS_PLAYWRIGHT:
            logger.warning("Playwright not installed. Video rendering will not be available.")
    
    async def _ensure_browser(self):
        if not HAS_PLAYWRIGHT:
            raise RuntimeError("Playwright is not installed. Please install it with 'pip install playwright' and 'playwright install chromium'.")
        
        if self.browser is None:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(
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
    
    async def _create_page(self, width: int, height: int) -> Page:
        if self.context is None:
            self.context = await self.browser.new_context(
                viewport={"width": width, "height": height},
                device_scale_factor=1,
            )
        
        page = await self.context.new_page()
        return page
    
    async def render_to_frames(
        self,
        html_path: str,
        total_duration: float,
        width: int = 1920,
        height: int = 1080,
        fps: int = 30,
        progress_callback: Optional[Callable[[float, str], None]] = None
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
            
        except Exception as e:
            logger.error(f"Rendering error: {e}")
            raise
        finally:
            await page.close()
    
    async def render_to_video(
        self,
        html_path: str,
        total_duration: float,
        output_path: Optional[str] = None,
        width: int = 1920,
        height: int = 1080,
        fps: int = 30,
        progress_callback: Optional[Callable[[float, str], None]] = None
    ) -> Dict[str, Any]:
        render_result = await self.render_to_frames(
            html_path=html_path,
            total_duration=total_duration,
            width=width,
            height=height,
            fps=fps,
            progress_callback=progress_callback
        )
        
        return {
            "render_result": render_result,
            "needs_video_encoding": True,
            "frame_dir": render_result["frame_dir"],
            "frame_files": render_result["frame_files"],
            "total_frames": render_result["total_frames"],
            "fps": fps,
            "width": width,
            "height": height,
            "output_path": output_path
        }
    
    async def close(self):
        if self.context:
            await self.context.close()
            self.context = None
        
        if self.browser:
            await self.browser.close()
            self.browser = None
        
        if self.playwright:
            await self.playwright.stop()
            self.playwright = None
    
    async def __aenter__(self):
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()


class FrameRenderer:
    def __init__(self):
        self.settings = get_settings()
    
    async def render_single_frame(
        self,
        html_path: str,
        time: float,
        width: int = 1920,
        height: int = 1080,
        output_path: Optional[str] = None
    ) -> str:
        if not HAS_PLAYWRIGHT:
            raise RuntimeError("Playwright is not installed.")
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                viewport={"width": width, "height": height}
            )
            page = await context.new_page()
            
            try:
                abs_html_path = str(Path(html_path).absolute())
                file_url = f"file://{abs_html_path}"
                await page.goto(file_url, wait_until="networkidle", timeout=30000)
                
                await page.evaluate(f"""
                    if (window.setTime) {{
                        window.setTime({time});
                    }}
                """)
                
                await asyncio.sleep(0.1)
                
                if output_path is None:
                    temp_path = Path(self.settings.temp_path)
                    temp_path.mkdir(parents=True, exist_ok=True)
                    output_path = str(temp_path / f"frame_{uuid.uuid4().hex[:12]}.png")
                
                await page.screenshot(
                    path=output_path,
                    type="png",
                    clip={"x": 0, "y": 0, "width": width, "height": height}
                )
                
                return output_path
            finally:
                await page.close()
                await context.close()
                await browser.close()
