"""
LLM 提供商管理 API
基于 cc-switch 项目的架构设计
"""

from fastapi import APIRouter, HTTPException, status
from typing import List, Optional
from pydantic import BaseModel
from services.llm_service import llm_service, ProviderType, ModelStatus, ModelConfig
from config import get_config

router = APIRouter(prefix="/llm/providers", tags=["LLM Providers"])


class ProviderRequest(BaseModel):
    """提供商请求"""
    id: str
    name: str
    type: str
    base_url: str
    api_key: str
    models: List[dict] = []
    enabled: bool = True
    failover_enabled: bool = True
    timeout: int = 120
    max_retries: int = 3


class ModelRequest(BaseModel):
    """模型请求"""
    id: str
    name: str
    model: str
    max_tokens: int = 4000
    temperature: float = 0.7
    top_p: float = 1.0
    frequency_penalty: float = 0.0
    presence_penalty: float = 0.0
    stop_sequences: Optional[List[str]] = None
    streaming: bool = True
    status: str = "active"


@router.get("/")
async def list_providers():
    """获取所有提供商"""
    return {
        "providers": llm_service.get_available_providers(),
        "current": llm_service.get_current_provider()
    }


@router.get("/{provider_id}")
async def get_provider(provider_id: str):
    """获取指定提供商"""
    config = get_config()
    provider = config.get_llm_provider(provider_id)

    if not provider:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Provider {provider_id} not found"
        )

    # 获取提供商状态
    provider_data = {
        "id": provider.id,
        "name": provider.name,
        "type": provider.type,
        "base_url": provider.base_url,
        "models": provider.models,
        "enabled": provider.enabled,
        "failover_enabled": provider.failover_enabled,
        "timeout": provider.timeout,
        "max_retries": provider.max_retries,
        "is_current": provider_id == llm_service.get_current_provider(),
        "health_status": "unknown"  # TODO: 实现健康检查
    }

    return provider_data


@router.post("/")
async def create_provider(request: ProviderRequest):
    """创建新的提供商"""
    # 检查提供商是否已存在
    config = get_config()
    if config.get_llm_provider(request.id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Provider {request.id} already exists"
        )

    # 验证提供商类型
    try:
        provider_type = ProviderType(request.type)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported provider type: {request.type}"
        )

    # 添加到配置
    from config import LLMProviderConfig
    provider_config = LLMProviderConfig(
        id=request.id,
        name=request.name,
        type=request.type,
        base_url=request.base_url,
        api_key=request.api_key,
        models=request.models,
        enabled=request.enabled,
        failover_enabled=request.failover_enabled,
        timeout=request.timeout,
        max_retries=request.max_retries
    )

    config.update_llm_provider(provider_config)

    # 重新加载 LLM 服务
    await llm_service.stop()
    await llm_service.start()

    return {"message": "Provider created successfully"}


@router.put("/{provider_id}")
async def update_provider(provider_id: str, request: ProviderRequest):
    """更新提供商"""
    config = get_config()
    provider = config.get_llm_provider(provider_id)

    if not provider:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Provider {provider_id} not found"
        )

    # 更新配置
    provider.id = request.id
    provider.name = request.name
    provider.type = request.type
    provider.base_url = request.base_url
    provider.api_key = request.api_key
    provider.models = request.models
    provider.enabled = request.enabled
    provider.failover_enabled = request.failover_enabled
    provider.timeout = request.timeout
    provider.max_retries = request.max_retries

    config.update_llm_provider(provider)

    return {"message": "Provider updated successfully"}


@router.delete("/{provider_id}")
async def delete_provider(provider_id: str):
    """删除提供商"""
    config = get_config()
    provider = config.get_llm_provider(provider_id)

    if not provider:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Provider {provider_id} not found"
        )

    # 如果是当前提供商，需要先切换
    if llm_service.get_current_provider() == provider_id:
        # 切换到第一个可用的提供商
        available_providers = config.get_active_llm_providers()
        if len(available_providers) > 1:
            new_provider = available_providers[0] if available_providers[0].id != provider_id else available_providers[1]
            await llm_service.switch_provider(new_provider.id)

    # 从配置中删除
    config.config.llm_providers = [p for p in config.config.llm_providers if p.id != provider_id]
    config.save()

    return {"message": "Provider deleted successfully"}


@router.post("/{provider_id}/switch")
async def switch_provider(provider_id: str):
    """切换到指定提供商"""
    config = get_config()
    target_provider = config.get_llm_provider(provider_id)

    if not target_provider:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Provider {provider_id} not found"
        )

    if not target_provider.enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Provider {provider_id} is disabled"
        )

    success = await llm_service.switch_provider(provider_id)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to switch to provider {provider_id}"
        )

    return {"message": f"Switched to provider {provider_id}"}


@router.get("/{provider_id}/health")
async def check_provider_health(provider_id: str):
    """检查提供商健康状态"""
    provider = llm_service.providers.get(provider_id)

    if not provider:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Provider {provider_id} not found"
        )

    try:
        is_healthy = await provider.health_check()
        return {
            "provider_id": provider_id,
            "healthy": is_healthy,
            "circuit_breaker_state": provider.circuit_breaker.state,
            "failure_count": provider.circuit_breaker.failure_count
        }
    except Exception as e:
        return {
            "provider_id": provider_id,
            "healthy": False,
            "error": str(e)
        }


@router.post("/{provider_id}/reset-circuit")
async def reset_circuit_breaker(provider_id: str):
    """重置熔断器"""
    provider = llm_service.providers.get(provider_id)

    if not provider:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Provider {provider_id} not found"
        )

    provider.circuit_breaker.failure_count = 0
    provider.circuit_breaker.state = "closed"

    return {"message": f"Circuit breaker reset for provider {provider_id}"}


# 模型管理端点
@router.get("/{provider_id}/models")
async def list_models(provider_id: str):
    """获取提供商的模型列表"""
    config = get_config()
    provider = config.get_llm_provider(provider_id)

    if not provider:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Provider {provider_id} not found"
        )

    return {"models": provider.models}


@router.post("/{provider_id}/models")
async def add_model(provider_id: str, model_request: ModelRequest):
    """添加模型到提供商"""
    config = get_config()
    provider = config.get_llm_provider(provider_id)

    if not provider:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Provider {provider_id} not found"
        )

    # 检查模型是否已存在
    for model in provider.models:
        if model["id"] == model_request.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Model {model_request.id} already exists"
            )

    # 添加新模型
    new_model = {
        "id": model_request.id,
        "name": model_request.name,
        "model": model_request.model,
        "max_tokens": model_request.max_tokens,
        "temperature": model_request.temperature,
        "top_p": model_request.top_p,
        "frequency_penalty": model_request.frequency_penalty,
        "presence_penalty": model_request.presence_penalty,
        "stop_sequences": model_request.stop_sequences,
        "streaming": model_request.streaming,
        "status": model_request.status
    }

    provider.models.append(new_model)
    config.update_llm_provider(provider)

    return {"message": "Model added successfully"}


@router.put("/{provider_id}/models/{model_id}")
async def update_model(provider_id: str, model_id: str, model_request: ModelRequest):
    """更新模型"""
    config = get_config()
    provider = config.get_llm_provider(provider_id)

    if not provider:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Provider {provider_id} not found"
        )

    # 查找并更新模型
    for model in provider.models:
        if model["id"] == model_id:
            model.update({
                "name": model_request.name,
                "model": model_request.model,
                "max_tokens": model_request.max_tokens,
                "temperature": model_request.temperature,
                "top_p": model_request.top_p,
                "frequency_penalty": model_request.frequency_penalty,
                "presence_penalty": model_request.presence_penalty,
                "stop_sequences": model_request.stop_sequences,
                "streaming": model_request.streaming,
                "status": model_request.status
            })
            break
    else:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Model {model_id} not found"
        )

    config.update_llm_provider(provider)
    return {"message": "Model updated successfully"}


@router.delete("/{provider_id}/models/{model_id}")
async def delete_model(provider_id: str, model_id: str):
    """删除模型"""
    config = get_config()
    provider = config.get_llm_provider(provider_id)

    if not provider:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Provider {provider_id} not found"
        )

    # 删除模型
    provider.models = [m for m in provider.models if m["id"] != model_id]
    config.update_llm_provider(provider)

    return {"message": "Model deleted successfully"}