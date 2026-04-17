"""
TTS 语音合成引擎
支持: edge-tts (免费) / cosyvoice / gpt-sovits / custom API
"""

import asyncio
import os
import uuid
import subprocess
from pathlib import Path


CACHE_DIR = Path("static/audio_cache")
CACHE_DIR.mkdir(parents=True, exist_ok=True)


class TTSEngine:
    def __init__(self, config: dict):
        self.engine = config.get("engine", os.environ.get("TTS_ENGINE", "edge-tts"))
        self.voice = config.get("voice", os.environ.get("TTS_VOICE", "zh-CN-XiaoxiaoNeural"))
        self.rate = config.get("rate", "+0%")
        self.api_url = config.get("api_url", os.environ.get("TTS_API_URL", ""))
        self.output_dir = str(CACHE_DIR)

        print(f"[TTS] engine={self.engine} voice={self.voice}")

    async def synthesize(self, text: str) -> str:
        """
        Synthesize text to audio file. Returns path to WAV/MP3 file.
        """
        if not text.strip():
            raise ValueError("Empty text")

        out_file = os.path.join(self.output_dir, f"{uuid.uuid4().hex[:12]}.mp3")

        if self.engine == "edge-tts":
            return await self._edge_tts(text, out_file)
        elif self.engine == "cosyvoice":
            return await self._cosyvoice(text, out_file)
        elif self.engine == "gpt-sovits":
            return await self._gpt_sovits(text, out_file)
        elif self.engine == "api":
            return await self._custom_api(text, out_file)
        else:
            return await self._edge_tts(text, out_file)

    async def _edge_tts(self, text: str, out_file: str) -> str:
        """Edge-TTS: Microsoft免费TTS，质量好，零配置。"""
        import edge_tts

        communicate = edge_tts.Communicate(text, self.voice, rate=self.rate)
        await communicate.save(out_file)
        return out_file

    async def _cosyvoice(self, text: str, out_file: str) -> str:
        """CosyVoice: 阿里开源TTS，需要单独部署CosyVoice服务。"""
        import httpx

        api_url = self.api_url or "http://localhost:9880/tts"
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(api_url, json={
                "text": text,
                "speaker": self.voice,
            })
            resp.raise_for_status()
            with open(out_file, "wb") as f:
                f.write(resp.content)
        return out_file

    async def _gpt_sovits(self, text: str, out_file: str) -> str:
        """GPT-SoVITS: 声音克隆TTS，需要单独部署。"""
        import httpx

        api_url = self.api_url or "http://localhost:9880/tts"
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(api_url, json={
                "text": text,
                "text_language": "zh",
            })
            resp.raise_for_status()
            with open(out_file, "wb") as f:
                f.write(resp.content)
        return out_file

    async def _custom_api(self, text: str, out_file: str) -> str:
        """Custom TTS API endpoint."""
        import httpx

        if not self.api_url:
            raise ValueError("TTS api_url not configured")

        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(self.api_url, json={"text": text})
            resp.raise_for_status()
            with open(out_file, "wb") as f:
                f.write(resp.content)
        return out_file

    def cleanup_old(self, max_files=200):
        """Remove old cached audio files."""
        files = sorted(CACHE_DIR.glob("*.mp3"), key=lambda f: f.stat().st_mtime)
        if len(files) > max_files:
            for f in files[:len(files) - max_files]:
                f.unlink(missing_ok=True)
