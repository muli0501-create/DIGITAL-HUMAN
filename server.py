"""
实时数字人对话系统 - 主服务
支持真人形象 + 语音交互 + LLM对话

部署: python server.py 或 docker-compose up
"""

import asyncio
import json
import os
import time
import uuid
import base64
from pathlib import Path
from typing import Optional

import uvicorn
import yaml
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware

from modules.llm_engine import LLMEngine
from modules.tts_engine import TTSEngine
from modules.asr_engine import ASREngine
from modules.face_driver import FaceDriver

# ── Load config ──────────────────────────────────────────────
CONFIG_PATH = os.environ.get("CONFIG_PATH", "config.yaml")

def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    return {}

config = load_config()

# ── App init ─────────────────────────────────────────────────
app = FastAPI(title="数字人对话系统", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# Auto-create directories
for d in ["static", "static/audio_cache", "static/video_cache", "uploads", "models"]:
    os.makedirs(d, exist_ok=True)

app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

# ── Engine init ──────────────────────────────────────────────
llm = LLMEngine(config.get("llm", {}))
tts = TTSEngine(config.get("tts", {}))
asr = ASREngine(config.get("asr", {}))
face = FaceDriver(config.get("face", {}))

# ── State ────────────────────────────────────────────────────
sessions = {}  # session_id -> {history, persona, ...}

PERSONAS = {
    "customer_service": {
        "name": "智能客服",
        "system_prompt": "你是一位专业、友善的智能客服。回答简洁准确，不超过3句话。用中文回答。",
        "greeting": "您好！我是智能客服，请问有什么可以帮您的？",
    },
    "live_host": {
        "name": "带货主播",
        "system_prompt": "你是一位热情的直播带货主播。语言生动有感染力，善于营造购买氛围。不超过3句话。用中文回答。",
        "greeting": "家人们欢迎来到直播间！今天给大家带来超多好物！",
    },
    "teacher": {
        "name": "AI教师",
        "system_prompt": "你是一位耐心的教师。用通俗易懂的方式解释概念，循循善诱。不超过3句话。用中文回答。",
        "greeting": "同学你好！有任何问题都可以问我，我们一起学习！",
    },
    "assistant": {
        "name": "通用助手",
        "system_prompt": "你是万能AI助手。友好、简洁、有用。不超过3句话。用中文回答。",
        "greeting": "你好！我是你的AI助手，有什么需要帮忙的？",
    },
}


# ── Routes ───────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index():
    return FileResponse("templates/index.html")


@app.get("/api/config")
async def get_config():
    """Return public config for frontend."""
    return {
        "personas": {k: {"name": v["name"], "greeting": v["greeting"]} for k, v in PERSONAS.items()},
        "default_persona": config.get("default_persona", "customer_service"),
        "avatar_image": config.get("face", {}).get("reference_image", ""),
        "avatar_video": config.get("face", {}).get("reference_video", ""),
    }


@app.post("/api/upload-avatar")
async def upload_avatar(file: UploadFile = File(...)):
    """Upload reference photo/video of the real person."""
    ext = Path(file.filename).suffix.lower()
    if ext not in (".jpg", ".jpeg", ".png", ".mp4", ".webm", ".mov"):
        raise HTTPException(400, "支持格式: jpg/png/mp4/webm/mov")

    filename = f"avatar_{uuid.uuid4().hex[:8]}{ext}"
    filepath = f"uploads/{filename}"
    with open(filepath, "wb") as f:
        content = await file.read()
        f.write(content)

    # Update config
    if ext in (".mp4", ".webm", ".mov"):
        config.setdefault("face", {})["reference_video"] = filepath
    else:
        config.setdefault("face", {})["reference_image"] = filepath

    face.load_reference(filepath)
    return {"path": filepath, "type": "video" if ext in (".mp4", ".webm", ".mov") else "image"}


@app.post("/api/tts")
async def api_tts(data: dict):
    """Generate speech audio from text."""
    text = data.get("text", "")
    if not text:
        raise HTTPException(400, "text required")
    audio_path = await tts.synthesize(text)
    return FileResponse(audio_path, media_type="audio/wav")


@app.post("/api/asr")
async def api_asr(file: UploadFile = File(...)):
    """Speech to text."""
    audio_data = await file.read()
    text = await asr.recognize(audio_data)
    return {"text": text}


# ── WebSocket: Main real-time dialogue ───────────────────────

@app.websocket("/ws/chat")
async def ws_chat(ws: WebSocket):
    await ws.accept()
    session_id = str(uuid.uuid4())
    persona_key = config.get("default_persona", "customer_service")
    persona = PERSONAS[persona_key]
    history = []
    custom_knowledge = ""

    # Send greeting
    await ws.send_json({
        "type": "greeting",
        "text": persona["greeting"],
        "persona": persona_key,
    })

    try:
        while True:
            data = await ws.receive_json()
            msg_type = data.get("type", "")

            # ── Switch persona ───────────────────────────
            if msg_type == "switch_persona":
                persona_key = data.get("persona", "customer_service")
                if persona_key in PERSONAS:
                    persona = PERSONAS[persona_key]
                    history = []
                    await ws.send_json({
                        "type": "greeting",
                        "text": persona["greeting"],
                        "persona": persona_key,
                    })
                continue

            # ── Update knowledge base ────────────────────
            if msg_type == "set_knowledge":
                custom_knowledge = data.get("knowledge", "")
                await ws.send_json({"type": "ack", "message": "知识库已更新"})
                continue

            # ── Text message ─────────────────────────────
            if msg_type == "text":
                user_text = data.get("text", "").strip()
                if not user_text:
                    continue

                await ws.send_json({"type": "status", "status": "thinking"})

                # Build system prompt
                sys_prompt = persona["system_prompt"]
                if custom_knowledge:
                    sys_prompt += f"\n\n参考知识：\n{custom_knowledge}"

                # Call LLM
                history.append({"role": "user", "content": user_text})
                try:
                    reply = await llm.chat(sys_prompt, history[-20:])
                    history.append({"role": "assistant", "content": reply})
                except Exception as e:
                    reply = f"抱歉，出了点问题：{str(e)[:100]}"
                    history.append({"role": "assistant", "content": reply})

                await ws.send_json({"type": "reply", "text": reply})

                # Generate TTS audio
                await ws.send_json({"type": "status", "status": "synthesizing"})
                try:
                    audio_path = await tts.synthesize(reply)
                    with open(audio_path, "rb") as f:
                        audio_b64 = base64.b64encode(f.read()).decode()

                    # Generate face-driven video if available
                    video_b64 = None
                    if face.is_ready():
                        await ws.send_json({"type": "status", "status": "rendering"})
                        try:
                            video_path = await face.drive(audio_path)
                            if video_path and os.path.exists(video_path):
                                with open(video_path, "rb") as f:
                                    video_b64 = base64.b64encode(f.read()).decode()
                        except Exception as e:
                            print(f"[FaceDriver Error] {e}")

                    await ws.send_json({
                        "type": "speech",
                        "audio": audio_b64,
                        "video": video_b64,
                        "text": reply,
                    })
                except Exception as e:
                    print(f"[TTS Error] {e}")
                    await ws.send_json({"type": "reply", "text": reply})

                await ws.send_json({"type": "status", "status": "idle"})
                continue

            # ── Audio message (ASR → LLM → TTS) ─────────
            if msg_type == "audio":
                audio_b64 = data.get("audio", "")
                if not audio_b64:
                    continue

                await ws.send_json({"type": "status", "status": "recognizing"})
                audio_bytes = base64.b64decode(audio_b64)
                try:
                    user_text = await asr.recognize(audio_bytes)
                except Exception as e:
                    await ws.send_json({"type": "error", "message": f"语音识别失败: {e}"})
                    continue

                if not user_text.strip():
                    await ws.send_json({"type": "status", "status": "idle"})
                    continue

                await ws.send_json({"type": "user_text", "text": user_text})

                # Same flow as text message
                await ws.send_json({"type": "status", "status": "thinking"})
                sys_prompt = persona["system_prompt"]
                if custom_knowledge:
                    sys_prompt += f"\n\n参考知识：\n{custom_knowledge}"

                history.append({"role": "user", "content": user_text})
                try:
                    reply = await llm.chat(sys_prompt, history[-20:])
                    history.append({"role": "assistant", "content": reply})
                except Exception as e:
                    reply = f"抱歉，出了点问题：{str(e)[:100]}"

                await ws.send_json({"type": "reply", "text": reply})

                await ws.send_json({"type": "status", "status": "synthesizing"})
                try:
                    audio_path = await tts.synthesize(reply)
                    with open(audio_path, "rb") as f:
                        audio_b64_out = base64.b64encode(f.read()).decode()

                    video_b64 = None
                    if face.is_ready():
                        await ws.send_json({"type": "status", "status": "rendering"})
                        try:
                            video_path = await face.drive(audio_path)
                            if video_path and os.path.exists(video_path):
                                with open(video_path, "rb") as f:
                                    video_b64 = base64.b64encode(f.read()).decode()
                        except Exception:
                            pass

                    await ws.send_json({
                        "type": "speech",
                        "audio": audio_b64_out,
                        "video": video_b64,
                        "text": reply,
                    })
                except Exception as e:
                    print(f"[TTS Error] {e}")

                await ws.send_json({"type": "status", "status": "idle"})
                continue

    except WebSocketDisconnect:
        print(f"[Session {session_id}] disconnected")
    except Exception as e:
        print(f"[Session {session_id}] error: {e}")


# ── Run ──────────────────────────────────────────────────────

if __name__ == "__main__":
    host = config.get("server", {}).get("host", "0.0.0.0")
    port = config.get("server", {}).get("port", 8000)
    print(f"\n{'='*50}")
    print(f"  数字人对话系统启动")
    print(f"  访问 http://localhost:{port}")
    print(f"{'='*50}\n")
    uvicorn.run(app, host=host, port=port)
