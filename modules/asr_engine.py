"""
ASR 语音识别引擎
支持: browser (前端Web Speech API) / funasr / whisper / custom API

注意: 默认使用浏览器端语音识别(零配置)，服务端ASR需要额外安装模型。
"""

import asyncio
import os
import uuid
import tempfile
from pathlib import Path


class ASREngine:
    def __init__(self, config: dict):
        self.engine = config.get("engine", os.environ.get("ASR_ENGINE", "browser"))
        self.model_path = config.get("model_path", "")
        self.api_url = config.get("api_url", os.environ.get("ASR_API_URL", ""))
        self.language = config.get("language", "zh")

        self._model = None
        print(f"[ASR] engine={self.engine}")

        if self.engine == "funasr":
            self._init_funasr()
        elif self.engine == "whisper":
            self._init_whisper()

    def _init_funasr(self):
        """初始化 FunASR (阿里达摩院)"""
        try:
            from funasr import AutoModel
            self._model = AutoModel(
                model=self.model_path or "iic/speech_seaco_paraformer_large_asr_nat-zh-cn-16k-common-vocab8404-pytorch",
                vad_model="iic/speech_fsmn_vad_zh-cn-16k-common-pytorch",
                punc_model="iic/punc_ct-transformer_zh-cn-common-vocab272727-pytorch",
            )
            print("[ASR] FunASR loaded")
        except ImportError:
            print("[ASR] FunASR not installed. pip install funasr")
            self.engine = "browser"

    def _init_whisper(self):
        """初始化 OpenAI Whisper"""
        try:
            import whisper
            model_size = self.model_path or "base"
            self._model = whisper.load_model(model_size)
            print(f"[ASR] Whisper loaded (model={model_size})")
        except ImportError:
            print("[ASR] Whisper not installed. pip install openai-whisper")
            self.engine = "browser"

    async def recognize(self, audio_bytes: bytes) -> str:
        """
        Recognize speech from audio bytes.
        Returns transcribed text.
        """
        if self.engine == "browser":
            # Browser-side ASR: audio already transcribed, this shouldn't be called
            return ""

        elif self.engine == "funasr":
            return await self._funasr_recognize(audio_bytes)

        elif self.engine == "whisper":
            return await self._whisper_recognize(audio_bytes)

        elif self.engine == "api":
            return await self._api_recognize(audio_bytes)

        return ""

    async def _funasr_recognize(self, audio_bytes: bytes) -> str:
        """FunASR recognition."""
        if not self._model:
            raise RuntimeError("FunASR model not loaded")

        tmp_path = os.path.join(tempfile.gettempdir(), f"asr_{uuid.uuid4().hex[:8]}.wav")
        try:
            with open(tmp_path, "wb") as f:
                f.write(audio_bytes)

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, lambda: self._model.generate(input=tmp_path))

            if result and len(result) > 0:
                return result[0].get("text", "")
            return ""
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    async def _whisper_recognize(self, audio_bytes: bytes) -> str:
        """Whisper recognition."""
        if not self._model:
            raise RuntimeError("Whisper model not loaded")

        tmp_path = os.path.join(tempfile.gettempdir(), f"asr_{uuid.uuid4().hex[:8]}.wav")
        try:
            with open(tmp_path, "wb") as f:
                f.write(audio_bytes)

            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(
                None,
                lambda: self._model.transcribe(tmp_path, language=self.language)
            )
            return result.get("text", "").strip()
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    async def _api_recognize(self, audio_bytes: bytes) -> str:
        """Custom ASR API."""
        import httpx

        if not self.api_url:
            raise ValueError("ASR api_url not configured")

        async with httpx.AsyncClient(timeout=30) as client:
            files = {"file": ("audio.wav", audio_bytes, "audio/wav")}
            resp = await client.post(self.api_url, files=files)
            resp.raise_for_status()
            data = resp.json()
            return data.get("text", "")
