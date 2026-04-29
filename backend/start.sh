#!/bin/bash

# Nature-AI 后端启动脚本

set -e

# 颜色定义
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# 打印带颜色的消息
print_message() {
    echo -e "${1}${2}${NC}"
}

print_message $GREEN "Starting Nature-AI Backend..."

# 检查 Python 环境
if ! command -v python3 &> /dev/null; then
    print_message $RED "Error: Python 3 is not installed"
    exit 1
fi

# 检查虚拟环境
if [ ! -d "venv" ]; then
    print_message $YELLOW "Creating virtual environment..."
    python3 -m venv venv
fi

# 激活虚拟环境
print_message $GREEN "Activating virtual environment..."
source venv/bin/activate

# 安装依赖
print_message $GREEN "Installing dependencies..."
pip install -r requirements.txt

# 检查配置文件
if [ ! -f "config.yaml" ]; then
    print_message $YELLOW "Creating config.yaml from example..."
    cp config.yaml.example config.yaml
    print_message $YELLOW "Please edit config.yaml with your API keys"
    print_message $YELLOW "LLM_API_KEY environment variable: ${LLM_API_KEY:-'Not set'}"
fi

# 启动服务
print_message $GREEN "Starting the service..."
print_message $YELLOW "API will be available at: http://localhost:8000"
print_message $YELLOW "API documentation: http://localhost:8000/docs"
print_message $YELLOW "LLM endpoints: http://localhost:8000/llm"

python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000