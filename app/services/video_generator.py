import os
import json
import asyncio
import subprocess
import shutil
import uuid
import logging
from pathlib import Path
from typing import Optional, Dict, Any, Callable, List
from datetime import datetime

from config import get_settings

logger = logging.getLogger(__name__)


class VideoGenerator:
    def __init__(self):
        self.settings = get_settings()
        self.output_path = Path(self.settings.video_output_path)
        self.temp_path = Path(self.settings.temp_path)
        self.ffmpeg_path = self.settings.ffmpeg_path
        
        self.output_path.mkdir(parents=True, exist_ok=True)
        self.temp_path.mkdir(parents=True, exist_ok=True)
        
        self._check_ffmpeg()
    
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
        frame_path = Path(frame_dir)
        
        if not frame_path.exists():
            raise FileNotFoundError(f"Frame directory not found: {frame_dir}")
        
        if output_path is None:
            output_file = self.output_path / f"video_{uuid.uuid4().hex[:12]}.mp4"
            output_path = str(output_file)
        else:
            output_file = Path(output_path)
        
        output_file.parent.mkdir(parents=True, exist_ok=True)
        
        frame_files = sorted(frame_path.glob("frame_*.png"))
        if not frame_files:
            raise FileNotFoundError(f"No frame files found in {frame_dir}")
        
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
                raise RuntimeError(f"Video encoding failed: {error_msg[:500]}")
            
            if progress_callback:
                progress_callback(95.0, "视频编码完成，正在检查输出...")
            
            if not output_file.exists():
                raise RuntimeError(f"Output file was not created: {output_file}")
            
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
            
        except Exception as e:
            logger.error(f"Video generation error: {e}")
            raise
    
    async def generate_video_from_frames(
        self,
        frame_files: List[str],
        output_path: Optional[str] = None,
        fps: int = 30,
        width: int = 1920,
        height: int = 1080,
        audio_path: Optional[str] = None,
        progress_callback: Optional[Callable[[float, str], None]] = None
    ) -> Dict[str, Any]:
        if not frame_files:
            raise ValueError("No frame files provided")
        
        temp_frame_dir = self.temp_path / f"temp_frames_{uuid.uuid4().hex[:12]}"
        temp_frame_dir.mkdir(parents=True, exist_ok=True)
        
        try:
            for idx, src_path in enumerate(frame_files):
                src = Path(src_path)
                dst = temp_frame_dir / f"frame_{idx:06d}.png"
                
                if src == dst:
                    continue
                
                if src.exists():
                    shutil.copy2(src, dst)
            
            return await self.frames_to_video(
                frame_dir=str(temp_frame_dir),
                output_path=output_path,
                fps=fps,
                width=width,
                height=height,
                audio_path=audio_path,
                progress_callback=progress_callback
            )
        finally:
            try:
                shutil.rmtree(temp_frame_dir)
            except Exception:
                pass
    
    async def add_audio_to_video(
        self,
        video_path: str,
        audio_path: str,
        output_path: Optional[str] = None,
        progress_callback: Optional[Callable[[float, str], None]] = None
    ) -> Dict[str, Any]:
        video_file = Path(video_path)
        audio_file = Path(audio_path)
        
        if not video_file.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")
        if not audio_file.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")
        
        if output_path is None:
            output_file = self.output_path / f"video_with_audio_{uuid.uuid4().hex[:12]}.mp4"
            output_path = str(output_file)
        
        if progress_callback:
            progress_callback(0.0, "正在添加音频...")
        
        ffmpeg_cmd = [
            self.ffmpeg_path,
            '-y',
            '-i', video_path,
            '-i', audio_path,
            '-c:v', 'copy',
            '-c:a', 'aac',
            '-b:a', '192k',
            '-map', '0:v:0',
            '-map', '1:a:0',
            '-shortest',
            output_path
        ]
        
        try:
            process = await asyncio.create_subprocess_exec(
                *ffmpeg_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            await process.communicate()
            
            if process.returncode != 0:
                raise RuntimeError("Failed to add audio to video")
            
            if progress_callback:
                progress_callback(100.0, "音频添加完成")
            
            output_file = Path(output_path)
            return {
                "output_path": output_path,
                "file_size": output_file.stat().st_size if output_file.exists() else 0,
                "has_audio": True
            }
            
        except Exception as e:
            logger.error(f"Audio adding error: {e}")
            raise
    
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
    
    async def create_gif_preview(
        self,
        video_path: str,
        output_path: Optional[str] = None,
        duration: float = 5.0,
        fps: int = 10,
        width: int = 640
    ) -> str:
        video_file = Path(video_path)
        
        if not video_file.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")
        
        if output_path is None:
            output_file = self.output_path / f"preview_{uuid.uuid4().hex[:12]}.gif"
            output_path = str(output_file)
        
        ffmpeg_cmd = [
            self.ffmpeg_path,
            '-y',
            '-i', video_path,
            '-t', str(duration),
            '-vf', f'fps={fps},scale={width}:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse',
            '-loop', '0',
            output_path
        ]
        
        try:
            process = await asyncio.create_subprocess_exec(
                *ffmpeg_cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            await process.communicate()
            
            if process.returncode != 0:
                raise RuntimeError("Failed to create GIF preview")
            
            return output_path
            
        except Exception as e:
            logger.error(f"GIF generation error: {e}")
            raise


def get_video_info(video_path: str) -> Dict[str, Any]:
    try:
        result = subprocess.run(
            ['ffprobe', '-v', 'quiet', '-print_format', 'json',
             '-show_format', '-show_streams', video_path],
            capture_output=True,
            text=True,
            timeout=30
        )
        
        if result.returncode == 0:
            info = json.loads(result.stdout)
            return info
    except Exception:
        pass
    
    return {}
