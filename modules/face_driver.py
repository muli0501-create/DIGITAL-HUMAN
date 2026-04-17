"""
真人面部驱动引擎
支持: wav2lip / sadtalker / latentsync / heygem_api / idle_video (预录视频循环)

工作原理:
1. 用户上传一张真人照片或短视频作为参考
2. TTS 生成语音音频
3. 面部驱动模型根据音频生成口型同步的视频片段
4. 视频片段通过 WebSocket 发送到前端播放

对于实时交互，推荐:
- idle_video 模式: 预录一段静态循环视频，说话时切换到驱动视频 (最低延迟)
- wav2lip 模式: 实时性较好，GPU 占用较低
- heygem_api 模式: 调用 HeyGem 本地 API，效果最佳
"""

import asyncio
import os
import uuid
import subprocess
from pathlib import Path


CACHE_DIR = Path("static/video_cache")
CACHE_DIR.mkdir(parents=True, exist_ok=True)


class FaceDriver:
    def __init__(self, config: dict):
        self.engine = config.get("engine", os.environ.get("FACE_ENGINE", "idle_video"))
        self.reference_image = config.get("reference_image", "")
        self.reference_video = config.get("reference_video", "")
        self.model_path = config.get("model_path", "")
        self.api_url = config.get("api_url", os.environ.get("FACE_API_URL", ""))

        # Wav2Lip / SadTalker specific
        self.checkpoint_path = config.get("checkpoint_path", "")

        self._model = None
        self._ready = False

        print(f"[Face] engine={self.engine}")

        if self.reference_image or self.reference_video:
            ref = self.reference_image or self.reference_video
            if os.path.exists(ref):
                self._ready = True
                print(f"[Face] reference loaded: {ref}")

    def is_ready(self) -> bool:
        return self._ready and self.engine != "none"

    def load_reference(self, path: str):
        """Load a new reference image or video."""
        ext = Path(path).suffix.lower()
        if ext in (".mp4", ".webm", ".mov"):
            self.reference_video = path
            self.reference_image = ""
        else:
            self.reference_image = path
            self.reference_video = ""
        self._ready = True
        print(f"[Face] reference updated: {path}")

    async def drive(self, audio_path: str) -> str:
        """
        Generate lip-synced video from audio.
        Returns path to output video file.
        """
        if not self._ready:
            return ""

        out_file = str(CACHE_DIR / f"{uuid.uuid4().hex[:12]}.mp4")

        if self.engine == "wav2lip":
            return await self._wav2lip(audio_path, out_file)
        elif self.engine == "sadtalker":
            return await self._sadtalker(audio_path, out_file)
        elif self.engine == "latentsync":
            return await self._latentsync(audio_path, out_file)
        elif self.engine == "heygem_api":
            return await self._heygem_api(audio_path, out_file)
        elif self.engine == "idle_video":
            # Just return the reference video, frontend handles lip-sync animation
            return self.reference_video or ""
        else:
            return ""

    async def _wav2lip(self, audio_path: str, out_file: str) -> str:
        """
        Wav2Lip: 快速音频驱动唇形同步
        需要预先安装: https://github.com/Rudrabha/Wav2Lip
        """
        ref = self.reference_image or self.reference_video
        if not ref:
            return ""

        # 使用绝对路径
        project_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        checkpoint = self.checkpoint_path or os.path.join(project_dir, "checkpoints", "wav2lip_gan.pth")
        wav2lip_script = os.path.join(project_dir, "Wav2Lip", "inference.py")

        # 复制图片到临时路径（避免中文路径问题）
        ref_copy = ref
        if ref and any(ord(c) > 127 for c in ref):
            import shutil
            temp_ref = os.path.join(project_dir, "temp", "temp_face_ref.jpg")
            os.makedirs(os.path.dirname(temp_ref), exist_ok=True)
            shutil.copy(ref, temp_ref)
            ref_copy = temp_ref

        cmd = [
            "python", wav2lip_script,
            "--checkpoint_path", checkpoint,
            "--face", ref_copy,
            "--audio", audio_path,
            "--outfile", out_file,
            "--resize_factor", "1",
            "--nosmooth",
        ]

        # 设置环境变量，包含 FFmpeg 路径
        env = os.environ.copy()
        ffmpeg_path = r"D:\ffmpeg-stable\ffmpeg-7.1-essentials_build\bin"
        env["PATH"] = ffmpeg_path + os.pathsep + env.get("PATH", "")
        env["Path"] = ffmpeg_path + os.pathsep + env.get("Path", "")

        loop = asyncio.get_event_loop()
        proc = await loop.run_in_executor(
            None,
            lambda: subprocess.run(cmd, capture_output=True, text=True, timeout=120, env=env)
        )

        if proc.returncode == 0 and os.path.exists(out_file):
            return out_file
        else:
            print(f"[Wav2Lip Error] {proc.stderr[:500]}")
            return ""

    async def _sadtalker(self, audio_path: str, out_file: str) -> str:
        """
        SadTalker: 3D感知面部动画
        需要预先安装: https://github.com/OpenTalker/SadTalker
        """
        ref = self.reference_image or self.reference_video
        if not ref:
            return ""

        result_dir = str(CACHE_DIR / "sadtalker_tmp")
        cmd = [
            "python", "SadTalker/inference.py",
            "--driven_audio", audio_path,
            "--source_image", ref,
            "--result_dir", result_dir,
            "--enhancer", "gfpgan",
        ]

        loop = asyncio.get_event_loop()
        proc = await loop.run_in_executor(
            None,
            lambda: subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        )

        # SadTalker outputs to result_dir, find the latest mp4
        if proc.returncode == 0:
            results = sorted(Path(result_dir).glob("**/*.mp4"), key=lambda f: f.stat().st_mtime)
            if results:
                results[-1].rename(out_file)
                return out_file

        print(f"[SadTalker Error] {proc.stderr[:500]}")
        return ""

    async def _latentsync(self, audio_path: str, out_file: str) -> str:
        """
        LatentSync 1.5: 字节开源，效果最佳
        需要预先安装: https://github.com/bytedance/LatentSync
        """
        ref = self.reference_video or self.reference_image
        if not ref:
            return ""

        cmd = [
            "python", "LatentSync/inference.py",
            "--video_path", ref,
            "--audio_path", audio_path,
            "--output_path", out_file,
        ]

        loop = asyncio.get_event_loop()
        proc = await loop.run_in_executor(
            None,
            lambda: subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        )

        if proc.returncode == 0 and os.path.exists(out_file):
            return out_file

        print(f"[LatentSync Error] {proc.stderr[:500]}")
        return ""

    async def _heygem_api(self, audio_path: str, out_file: str) -> str:
        """
        HeyGem API: 调用本地部署的 HeyGem 服务
        需要预先部署: https://github.com/GuijiAI/HeyGem.ai
        """
        import httpx

        api_url = self.api_url or "http://localhost:8080/api/generate"

        with open(audio_path, "rb") as f:
            audio_data = f.read()

        ref = self.reference_image or self.reference_video
        if not ref or not os.path.exists(ref):
            return ""

        with open(ref, "rb") as f:
            ref_data = f.read()

        async with httpx.AsyncClient(timeout=120) as client:
            files = {
                "audio": ("audio.mp3", audio_data, "audio/mpeg"),
                "reference": ("ref" + Path(ref).suffix, ref_data),
            }
            resp = await client.post(api_url, files=files)
            resp.raise_for_status()

            with open(out_file, "wb") as f:
                f.write(resp.content)

        return out_file

    def cleanup_old(self, max_files=50):
        """Remove old cached video files."""
        files = sorted(CACHE_DIR.glob("*.mp4"), key=lambda f: f.stat().st_mtime)
        if len(files) > max_files:
            for f in files[:len(files) - max_files]:
                f.unlink(missing_ok=True)
