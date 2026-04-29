@echo off
chcp 65001 >nul

REM Nature-AI 后端启动脚本 (Windows)

echo Starting Nature-AI Backend...

REM 检查 Python 环境
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo Error: Python is not installed
    pause
    exit /b 1
)

REM 检查虚拟环境
if not exist "venv" (
    echo Creating virtual environment...
    python -m venv venv
)

REM 激活虚拟环境
echo Activating virtual environment...
call venv\Scripts\activate.bat

REM 安装依赖
echo Installing dependencies...
pip install -r requirements.txt

REM 检查配置文件
if not exist "config.yaml" (
    echo Creating config.yaml from example...
    copy config.yaml.example config.yaml
    echo Please edit config.yaml with your API keys
    echo LLM_API_KEY environment variable: %LLM_API_KEY%
)

REM 启动服务
echo Starting the service...
echo API will be available at: http://localhost:8000
echo API documentation: http://localhost:8000/docs
echo LLM endpoints: http://localhost:8000/llm

uvicorn main:app --reload --host 0.0.0.0 --port 8000

pause