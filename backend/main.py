"""
Nature-AI 主服务
基于 cc-switch 项目的架构设计实现
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
import uvicorn

from api.routes import llm_providers, llm_test
from services.llm_service import llm_service, init_default_providers
from config import get_config

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 启动时初始化
    logger.info("Starting Nature-AI service...")

    # 初始化默认提供商
    await init_default_providers()

    # 启动 LLM 服务
    await llm_service.start()

    logger.info("Nature-AI service started successfully")

    yield

    # 关闭时清理
    logger.info("Shutting down Nature-AI service...")
    await llm_service.stop()
    logger.info("Nature-AI service shut down successfully")


# 创建 FastAPI 应用
app = FastAPI(
    title="Nature-AI API",
    description="AI-powered novel creation platform - LLM Service",
    version="1.0.0",
    lifespan=lifespan
)

# 添加中间件
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # Next.js 开发服务器
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(GZipMiddleware, minimum_size=1000)


# 请求日志中间件
@app.middleware("http")
async def log_requests(request: Request, call_next):
    """记录请求日志"""
    logger.info(f"{request.method} {request.url}")
    response = await call_next(request)
    logger.info(f"{request.method} {request.url} - {response.status_code}")
    return response


# 全局异常处理
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """全局异常处理"""
    logger.error(f"Unhandled exception: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": "Internal server error",
            "detail": str(exc) if app.debug else None
        }
    )


# 注册路由
app.include_router(llm_providers.router)
app.include_router(llm_test.router)


@app.get("/")
async def root():
    """根端点"""
    return {
        "message": "Nature-AI API",
        "version": "1.0.0",
        "status": "running",
        "docs": "/docs",
        "llm": "/llm"
    }


@app.get("/health")
async def health_check():
    """健康检查端点"""
    return {
        "status": "healthy",
        "service": "nature-ai",
        "timestamp": asyncio.get_event_loop().time()
    }


@app.get("/config")
async def get_config_info():
    """获取配置信息"""
    config = get_config()
    return {
        "app_name": config.app_name,
        "version": config.version,
        "debug": config.debug,
        "host": config.host,
        "port": config.port,
        "llm_providers": [p.id for p in config.llm_providers if p.enabled]
    }


if __name__ == "__main__":
    config = get_config()

    uvicorn.run(
        "main:app",
        host=config.host,
        port=config.port,
        reload=config.debug,
        log_level="info" if not config.debug else "debug"
    )