"""
LLM 测试 API
用于测试和验证 LLM 服务的功能
"""

from fastapi import APIRouter, HTTPException, BackgroundTasks
from typing import Dict, Any, Optional
from pydantic import BaseModel
import json
import asyncio
import logging

from services.llm_service import llm_service, LLMRequest, StreamingChunk
from config import get_config

router = APIRouter(prefix="/llm/test", tags=["LLM Test"])

logger = logging.getLogger(__name__)


class TestRequest(BaseModel):
    """测试请求"""
    provider_id: str = "mimo"
    model: str = "gpt-4-turbo-preview"
    prompt: str = "Hello, world!"
    temperature: float = 0.7
    max_tokens: int = 100
    stream: bool = False
    context: Optional[Dict[str, Any]] = None


class TestBatchRequest(BaseModel):
    """批量测试请求"""
    requests: list[TestRequest]
    concurrent: int = 5
    delay_between: float = 0.5


class ProviderHealthRequest(BaseModel):
    """提供商健康检查请求"""
    provider_ids: list[str] = []
    timeout: int = 10


@router.post("/chat")
async def test_chat_completion(request: TestRequest):
    """测试聊天补全"""
    try:
        # 准备请求
        llm_request = LLMRequest(
            prompt=request.prompt,
            model=request.model,
            provider=request.provider_id,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            stream=False,
            context=request.context
        )

        # 发送请求
        response = await llm_service.chat_completion(llm_request)

        return {
            "success": True,
            "provider": response.provider,
            "model": response.model,
            "content": response.content,
            "usage": response.usage,
            "latency": response.latency,
            "timestamp": asyncio.get_event_loop().time()
        }

    except Exception as e:
        logger.error(f"Chat completion test failed: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "provider": request.provider_id,
            "model": request.model,
            "timestamp": asyncio.get_event_loop().time()
        }


@router.post("/chat/stream")
async def test_chat_completion_stream(request: TestRequest):
    """测试流式聊天补全"""
    try:
        # 准备请求
        llm_request = LLMRequest(
            prompt=request.prompt,
            model=request.model,
            provider=request.provider_id,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            stream=True,
            context=request.context
        )

        # 处理流式响应
        result = {
            "success": True,
            "provider": request.provider_id,
            "model": request.model,
            "chunks": [],
            "timestamp": asyncio.get_event_loop().time()
        }

        content_buffer = ""
        async for chunk in llm_service.chat_completion_stream(llm_request):
            result["chunks"].append({
                "content": chunk.content,
                "delta": chunk.delta,
                "finish_reason": chunk.finish_reason,
                "error": chunk.error
            })
            content_buffer += chunk.delta

        result["full_content"] = content_buffer

        return result

    except Exception as e:
        logger.error(f"Streaming chat completion test failed: {str(e)}")
        return {
            "success": False,
            "error": str(e),
            "provider": request.provider_id,
            "model": request.model,
            "timestamp": asyncio.get_event_loop().time()
        }


@router.post("/batch")
async def test_batch_completion(request: TestBatchRequest):
    """批量测试聊天补全"""
    results = []

    async def process_single(test_request: TestRequest, result_list: list):
        try:
            llm_request = LLMRequest(
                prompt=test_request.prompt,
                model=test_request.model,
                provider=test_request.provider_id,
                temperature=test_request.temperature,
                max_tokens=test_request.max_tokens,
                stream=False
            )

            response = await llm_service.chat_completion(llm_request)
            result_list.append({
                "success": True,
                "provider": response.provider,
                "model": response.model,
                "content": response.content,
                "latency": response.latency,
                "index": len(result_list)
            })
        except Exception as e:
            result_list.append({
                "success": False,
                "error": str(e),
                "provider": test_request.provider_id,
                "model": test_request.model,
                "index": len(result_list)
            })

    # 创建信号量控制并发
    semaphore = asyncio.Semaphore(request.concurrent)

    async def process_with_semaphore(test_request: TestRequest):
        async with semaphore:
            await process_single(test_request, results)

    # 创建并启动任务
    tasks = []
    for i, test_request in enumerate(request.requests):
        # 添加延迟
        if i > 0:
            await asyncio.sleep(request.delay_between)
        task = asyncio.create_task(process_with_semaphore(test_request))
        tasks.append(task)

    # 等待所有任务完成
    await asyncio.gather(*tasks)

    return {
        "total_requests": len(request.requests),
        "successful_requests": len([r for r in results if r.get("success", False)]),
        "failed_requests": len([r for r in results if not r.get("success", False)]),
        "results": results,
        "avg_latency": sum(r.get("latency", 0) for r in results if r.get("success", False)) / max(1, len([r for r in results if r.get("success", False)]))
    }


@router.post("/provider-health")
async def test_provider_health(request: ProviderHealthRequest):
    """测试提供商健康状态"""
    config = get_config()
    results = []

    if not request.provider_ids:
        # 检查所有活跃的提供商
        provider_ids = [p.id for p in config.get_active_llm_providers()]
    else:
        provider_ids = request.provider_ids

    async def check_health(provider_id: str):
        try:
            provider = llm_service.providers.get(provider_id)
            if provider:
                is_healthy = await provider.health_check()
                return {
                    "provider_id": provider_id,
                    "healthy": is_healthy,
                    "circuit_breaker_state": provider.circuit_breaker.state,
                    "failure_count": provider.circuit_breaker.failure_count
                }
            else:
                return {
                    "provider_id": provider_id,
                    "healthy": False,
                    "error": "Provider not registered"
                }
        except Exception as e:
            logger.error(f"Health check failed for {provider_id}: {str(e)}")
            return {
                "provider_id": provider_id,
                "healthy": False,
                "error": str(e)
            }

    # 并行检查所有提供商
    health_results = await asyncio.gather(*[check_health(pid) for pid in provider_ids])

    return {
        "total_providers": len(provider_ids),
        "healthy_providers": len([r for r in health_results if r.get("healthy", False)]),
        "unhealthy_providers": len([r for r in health_results if not r.get("healthy", False)]),
        "results": health_results
    }


@router.get("/current-provider")
async def get_current_provider_info():
    """获取当前提供商信息"""
    current = llm_service.get_current_provider()
    config = get_config()

    if not current:
        return {
            "current_provider": None,
            "available_providers": [],
            "message": "No provider configured"
        }

    provider_config = config.get_llm_provider(current)

    return {
        "current_provider": current,
        "provider_info": {
            "id": provider_config.id,
            "name": provider_config.name,
            "type": provider_config.type,
            "base_url": provider_config.base_url,
            "models": provider_config.models,
            "enabled": provider_config.enabled,
            "failover_enabled": provider_config.failover_enabled
        },
        "available_providers": llm_service.get_available_providers()
    }


@router.post("/switch-provider/{provider_id}")
async def switch_test_provider(provider_id: str):
    """测试切换提供商"""
    try:
        success = await llm_service.switch_provider(provider_id)

        if success:
            return {
                "success": True,
                "message": f"Switched to provider {provider_id}",
                "new_provider": provider_id
            }
        else:
            return {
                "success": False,
                "message": f"Failed to switch to provider {provider_id}",
                "error": "Provider not found or not available"
            }

    except Exception as e:
        logger.error(f"Failed to switch provider: {str(e)}")
        return {
            "success": False,
            "message": f"Error switching provider: {str(e)}"
        }


@router.get("/providers/status")
async def get_providers_status():
    """获取所有提供商状态"""
    config = get_config()
    results = []

    for provider in config.config.llm_providers:
        provider_info = {
            "id": provider.id,
            "name": provider.name,
            "type": provider.type,
            "enabled": provider.enabled,
            "failover_enabled": provider.failover_enabled,
            "is_current": provider.id == llm_service.get_current_provider()
        }

        # 添加健康状态
        try:
            llm_provider = llm_service.providers.get(provider.id)
            if llm_provider and provider.enabled:
                is_healthy = await llm_provider.health_check()
                provider_info["healthy"] = is_healthy
                provider_info["circuit_breaker"] = llm_provider.circuit_breaker.state
                provider_info["failure_count"] = llm_provider.circuit_breaker.failure_count
            else:
                provider_info["healthy"] = False
                provider_info["circuit_breaker"] = "unknown"
                provider_info["failure_count"] = 0
        except Exception as e:
            provider_info["healthy"] = False
            provider_info["health_error"] = str(e)

        results.append(provider_info)

    return {
        "total_providers": len(results),
        "active_providers": len([r for r in results if r["enabled"]]),
        "current_provider": llm_service.get_current_provider(),
        "providers": results
    }