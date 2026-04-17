# 实时数字人对话系统

真人形象 + 语音交互 + AI 对话，支持私有化部署。

## 系统架构

```
用户输入 (文字/语音)
    │
    ▼
┌─────────────────┐
│   ASR 引擎      │ ◄── 语音识别 (可选，浏览器端零配置)
└────────┬────────┘
         ▼
┌─────────────────┐
│   LLM 大模型    │ ◄── DeepSeek / Qwen / Ollama / GPT
└────────┬────────┘
         ▼
┌─────────────────┐
│   TTS 引擎      │ ◄── Edge-TTS / CosyVoice / GPT-SoVITS
└────────┬────────┘
         ▼
┌─────────────────┐
│  面部驱动引擎   │ ◄── Wav2Lip / SadTalker / LatentSync / HeyGem
└────────┬────────┘
         ▼
   数字人视频输出
```

## 快速开始

### 方式一：直接运行

```bash
# 安装依赖
pip install -r requirements.txt

# 编辑 config.yaml 填写 LLM API Key
vim config.yaml

# 启动服务
python server.py

# 浏览器打开 http://localhost:8000
```

### 方式二：Docker 部署

```bash
# 设置 API Key
export LLM_API_KEY="your-key-here"

# 启动
docker-compose up -d

# 访问 http://your-server-ip:8000
```

## 使用流程

1. 打开浏览器访问系统
2. 点击头像区域上传**真人照片或视频**（支持 jpg/png/mp4/webm/mov）
3. 输入文字或按住麦克风按钮说话
4. 顶部切换场景：智能客服 / 带货主播 / AI教师 / 通用助手
5. 设置面板可注入领域知识（RAG）

## 配置文件

编辑 `config.yaml`：

### LLM 大语言模型

支持所有 OpenAI 兼容接口：

| 方案 | api_base | model |
|------|----------|-------|
| DeepSeek (推荐) | `https://api.siliconflow.cn/v1` | `deepseek-ai/DeepSeek-R1-0528-Qwen3-8B` |
| Qwen | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
| Ollama 本地 | `http://localhost:11434/v1` | `qwen2.5:7b` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |

### TTS 语音合成

| 引擎 | 配置 | 说明 |
|------|------|------|
| `edge-tts` | 无需额外部署 | 微软免费 TTS，推荐 |
| `cosyvoice` | `api_url` 设为 CosyVoice 服务地址 | 阿里开源，效果好 |
| `gpt-sovits` | `api_url` 设为 GPT-SoVITS 地址 | 声音克隆 |
| `api` | `api_url` 自定义 TTS 接口 | 适配任意 TTS API |

**edge-tts 声音选项**：
- 女声：zh-CN-XiaoxiaoNeural / zh-CN-XiaohanNeural / zh-CN-XiaomengNeural
- 男声：zh-CN-YunxiNeural / zh-CN-YunjianNeural

### ASR 语音识别

| 引擎 | 配置 | 说明 |
|------|------|------|
| `browser` | 无需配置 | 浏览器端 Web Speech API，零配置 |
| `funasr` | `model_path` 设置模型 | 阿里 FunASR，效果好 |
| `whisper` | `model_path` 设置模型大小 | OpenAI Whisper |
| `api` | `api_url` 自定义接口 | 适配任意 ASR API |

### 真人面部驱动

| 引擎 | 说明 | 延迟 |
|------|------|------|
| `idle_video` | 循环播放预录视频 | 最低 |
| `wav2lip` | 实时唇形同步，需部署 Wav2Lip | 低 |
| `sadtalker` | 3D 面部动画，需部署 SadTalker | 中 |
| `latentsync` | 字节开源效果最佳，需部署 LatentSync | 中 |
| `heygem_api` | 调用 HeyGem 本地 API | 低 |

## 部署面部驱动

### Wav2Lip

```bash
# 克隆仓库
git clone https://github.com/Rudrabha/Wav2Lip.git

# 下载预训练模型到 checkpoints/
# wav2lip_gan.pth

# 修改 config.yaml
face:
  engine: "wav2lip"
  checkpoint_path: "checkpoints/wav2lip_gan.pth"
  reference_image: "uploads/your-photo.jpg"
```

### HeyGem API

```bash
# 克隆并部署 HeyGem
git clone https://github.com/GuijiAI/HeyGem.ai.git
# 按文档启动 HeyGem 服务

# config.yaml 配置
face:
  engine: "heygem_api"
  api_url: "http://localhost:8080/api/generate"
  reference_image: "uploads/your-photo.jpg"
```

## 项目结构

```
digital-human/
├── server.py              # FastAPI 主服务 (WebSocket 对话)
├── config.yaml            # 配置文件
├── requirements.txt       # Python 依赖
├── setup.sh               # 一键部署脚本
├── Dockerfile             # Docker 构建
├── docker-compose.yml     # Docker 编排
│
├── modules/
│   ├── llm_engine.py      # LLM 对话引擎 (OpenAI 兼容)
│   ├── tts_engine.py      # 语音合成 (Edge-TTS/CosyVoice/GPT-SoVITS)
│   ├── asr_engine.py      # 语音识别 (Browser/FunASR/Whisper)
│   └── face_driver.py     # 面部驱动 (Wav2Lip/SadTalker/LatentSync/HeyGem)
│
├── templates/
│   └── index.html         # Web 前端界面
├── static/                # 静态资源 + 音视频缓存
│   ├── audio_cache/       # TTS 音频缓存
│   └── video_cache/       # 面部驱动视频缓存
├── uploads/               # 用户上传的真人素材
├── models/                # AI 模型文件
└── checkpoints/          # 预训练模型 (Wav2Lip 等)
```

## 硬件要求

| 模式 | CPU | 内存 | GPU |
|------|-----|------|-----|
| API + Edge-TTS | 4 核+ | 4G+ | 不需要 |
| 本地 LLM + 面部驱动 | 8 核+ | 16G+ | NVIDIA 8G+ VRAM |

## API 接口

### WebSocket 对话

```
ws://localhost:8000/ws/chat
```

消息格式：

**发送文字**
```json
{"type": "text", "text": "你好"}
```

**发送语音**
```json
{"type": "audio", "audio": "<base64编码的wav>"}
```

**接收回复**
```json
{"type": "speech", "text": "回复内容", "audio": "<base64音频>", "video": "<base64视频>"}
```

### REST API

| 接口 | 方法 | 说明 |
|------|------|------|
| `/api/config` | GET | 获取系统配置 |
| `/api/upload-avatar` | POST | 上传真人头像 |
| `/api/tts` | POST | 文字转语音 |
| `/api/asr` | POST | 语音转文字 |

## 生产部署

### Nginx 反向代理 + HTTPS

```nginx
server {
    listen 443 ssl;
    server_name your-domain.com;

    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }
}
```

### 环境变量

| 变量 | 说明 |
|------|------|
| `LLM_API_KEY` | LLM API 密钥 |
| `LLM_API_BASE` | LLM API 地址 |
| `CONFIG_PATH` | 配置文件路径 |

## 开发

```bash
# 安装开发依赖
pip install -r requirements.txt

# 启动开发服务器 (热重载)
uvicorn server:app --reload --host 0.0.0.0 --port 8000
```
