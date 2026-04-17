#!/bin/bash
# ╔══════════════════════════════════════════════════════════════╗
# ║           数字人对话系统 - 一键部署脚本                       ║
# ╚══════════════════════════════════════════════════════════════╝

set -e

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${BLUE}"
echo "  ╔══════════════════════════════════════╗"
echo "  ║     数字人对话系统 - 部署工具         ║"
echo "  ╚══════════════════════════════════════╝"
echo -e "${NC}"

# ── Check Python ────────────────────────────────────────────
echo -e "${YELLOW}[1/5] 检查 Python...${NC}"
if command -v python3 &> /dev/null; then
    PY=python3
elif command -v python &> /dev/null; then
    PY=python
else
    echo -e "${RED}错误: 未找到 Python，请先安装 Python 3.8+${NC}"
    exit 1
fi
echo -e "${GREEN}  ✓ $($PY --version)${NC}"

# ── Create venv ─────────────────────────────────────────────
echo -e "${YELLOW}[2/5] 创建虚拟环境...${NC}"
if [ ! -d "venv" ]; then
    $PY -m venv venv
fi
# Windows uses Scripts, Unix uses bin
if [ -f "venv/Scripts/activate" ]; then
    source venv/Scripts/activate
else
    source venv/bin/activate
fi
echo -e "${GREEN}  ✓ 虚拟环境已激活${NC}"

# ── Install deps ────────────────────────────────────────────
echo -e "${YELLOW}[3/5] 安装依赖...${NC}"
pip install -q -r requirements.txt
echo -e "${GREEN}  ✓ 依赖安装完成${NC}"

# ── Create dirs ─────────────────────────────────────────────
echo -e "${YELLOW}[4/5] 初始化目录...${NC}"
mkdir -p static/audio_cache static/video_cache uploads models
echo -e "${GREEN}  ✓ 目录已创建${NC}"

# ── Configure API Key ───────────────────────────────────────
echo -e "${YELLOW}[5/5] 检查配置...${NC}"
if [ -z "$LLM_API_KEY" ]; then
    # Check if key is in config.yaml
    KEY_IN_CONFIG=$(grep -oP 'api_key:\s*"\K[^"]+' config.yaml 2>/dev/null || echo "")
    if [ -z "$KEY_IN_CONFIG" ]; then
        echo ""
        echo -e "${YELLOW}  ⚠ 未设置 LLM API Key${NC}"
        echo "  请选择:"
        echo "  1) 输入 DeepSeek API Key (推荐, https://platform.deepseek.com)"
        echo "  2) 使用 Ollama 本地模型 (需要 GPU)"
        echo "  3) 稍后手动配置"
        echo ""
        read -p "  选择 (1/2/3): " choice

        case $choice in
            1)
                read -p "  输入 API Key: " api_key
                export LLM_API_KEY="$api_key"
                sed -i "s|api_key: \"\"|api_key: \"$api_key\"|" config.yaml
                echo -e "${GREEN}  ✓ API Key 已设置${NC}"
                ;;
            2)
                sed -i 's|api_base: "https://api.deepseek.com/v1"|api_base: "http://localhost:11434/v1"|' config.yaml
                sed -i 's|model: "deepseek-chat"|model: "qwen2.5:7b"|' config.yaml
                sed -i 's|api_key: ""|api_key: "ollama"|' config.yaml
                echo -e "${GREEN}  ✓ 已配置为 Ollama 模式${NC}"
                echo -e "${YELLOW}  请确保 Ollama 正在运行: ollama serve${NC}"
                echo -e "${YELLOW}  并已拉取模型: ollama pull qwen2.5:7b${NC}"
                ;;
            3)
                echo -e "${YELLOW}  请编辑 config.yaml 设置 LLM 配置${NC}"
                ;;
        esac
    else
        echo -e "${GREEN}  ✓ API Key 已在配置文件中${NC}"
    fi
else
    echo -e "${GREEN}  ✓ API Key 已通过环境变量设置${NC}"
fi

# ── Start ───────────────────────────────────────────────────
echo ""
echo -e "${GREEN}══════════════════════════════════════════${NC}"
echo -e "${GREEN}  启动数字人对话系统...${NC}"
echo -e "${GREEN}  访问 http://localhost:8000${NC}"
echo -e "${GREEN}══════════════════════════════════════════${NC}"
echo ""
echo -e "${BLUE}使用方法:${NC}"
echo "  1. 浏览器打开 http://localhost:8000"
echo "  2. 上传真人照片/视频作为数字人形象"
echo "  3. 输入文字或按住麦克风说话"
echo "  4. 点击顶部标签切换场景 (客服/主播/教师/助手)"
echo ""
echo -e "${YELLOW}停止: Ctrl+C${NC}"
echo ""

$PY server.py
