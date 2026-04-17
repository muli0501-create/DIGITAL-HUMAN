"""
LLM 对话引擎
支持所有 OpenAI 兼容接口: DeepSeek / Qwen / Ollama / ChatGPT / 本地模型
"""

import asyncio
import json
import os
from typing import List, Dict

import httpx


class LLMEngine:
    def __init__(self, config: dict):
        self.api_base = config.get("api_base", os.environ.get(
            "LLM_API_BASE", "https://api.deepseek.com/v1"
        ))
        self.api_key = config.get("api_key", os.environ.get("LLM_API_KEY", ""))
        self.model = config.get("model", os.environ.get("LLM_MODEL", "deepseek-chat"))
        self.max_tokens = config.get("max_tokens", 512)
        self.temperature = config.get("temperature", 0.7)
        self.timeout = config.get("timeout", 30)

        print(f"[LLM] engine={self.api_base} model={self.model}")

    async def chat(self, system_prompt: str, messages: List[Dict]) -> str:
        """Send chat completion request."""
        url = f"{self.api_base.rstrip('/')}/chat/completions"

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                *messages,
            ],
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "stream": False,
        }

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        # Extract reply
        choices = data.get("choices", [])
        if choices:
            return choices[0].get("message", {}).get("content", "").strip()

        return "抱歉，我暂时无法回答。"

    async def chat_stream(self, system_prompt: str, messages: List[Dict]):
        """Streaming chat - yields text chunks."""
        url = f"{self.api_base.rstrip('/')}/chat/completions"

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                *messages,
            ],
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "stream": True,
        }

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            async with client.stream("POST", url, json=payload, headers=headers) as resp:
                async for line in resp.aiter_lines():
                    if line.startswith("data: "):
                        chunk = line[6:]
                        if chunk.strip() == "[DONE]":
                            break
                        try:
                            obj = json.loads(chunk)
                            delta = obj["choices"][0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                yield content
                        except (json.JSONDecodeError, KeyError, IndexError):
                            continue
