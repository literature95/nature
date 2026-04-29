"""
API 依赖注入
"""

from fastapi import Depends, HTTPException, status
from typing import Optional
from services.llm_service import llm_service


def get_current_provider():
    """获取当前提供商"""
    provider_id = llm_service.get_current_provider()
    if not provider_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No LLM provider available"
        )
    return provider_id


def get_llm_service():
    """获取 LLM 服务实例"""
    return llm_service