"""
LLM Service Module
基于 cc-switch 项目的架构设计的模型 API 接入模块
支持多种 LLM 提供商的统一管理和切换
"""

import asyncio
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Any, AsyncGenerator
import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
import logging

logger = logging.getLogger(__name__)


class ProviderType(Enum):
    """LLM 提供商类型"""
    MIMO = "mimo"           # MiMo (OpenAI compatible)
    OPENAI = "openai"       # OpenAI
    ANTHROPIC = "anthropic" # Anthropic Claude
    GEMINI = "gemini"       # Google Gemini
    CUSTOM = "custom"       # 自定义 API


class ModelStatus(Enum):
    """模型状态"""
    ACTIVE = "active"       # 活跃
    STANDBY = "standby"     # 待机
    FAILED = "failed"       # 失败
    MAINTENANCE = "maintenance"  # 维护中


@dataclass
class ModelConfig:
    """模型配置"""
    id: str
    name: str
    provider: ProviderType
    model: str
    max_tokens: int = 4000
    temperature: float = 0.7
    top_p: float = 1.0
    frequency_penalty: float = 0.0
    presence_penalty: float = 0.0
    stop_sequences: Optional[List[str]] = None
    streaming: bool = True
    status: ModelStatus = ModelStatus.ACTIVE

    # 特定提供商配置
    custom_config: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ProviderConfig:
    """提供商配置"""
    id: str
    name: str
    type: ProviderType
    base_url: str
    api_key: str
    models: List[ModelConfig] = field(default_factory=list)
    timeout: int = 120
    max_retries: int = 3
    enabled: bool = True
    failover_enabled: bool = True

    # 健康检查配置
    health_check_interval: int = 30  # 秒
    health_check_timeout: int = 10   # 秒


@dataclass
class LLMRequest:
    """LLM 请求"""
    prompt: str
    model: str
    provider: str
    temperature: float = 0.7
    max_tokens: int = 4000
    stream: bool = False
    messages: Optional[List[Dict[str, str]]] = None
    context: Optional[Dict[str, Any]] = None

    @classmethod
    def from_messages(cls, messages: List[Dict[str, str]], **kwargs):
        """从消息列表创建请求"""
        # 提取系统消息
        system_message = next((msg for msg in messages if msg.get("role") == "system"), None)
        user_message = next((msg for msg in messages if msg.get("role") == "user"), None)

        if user_message:
            return cls(
                prompt=user_message.get("content", ""),
                messages=messages,
                **kwargs
            )
        return cls(prompt="", messages=messages, **kwargs)


@dataclass
class LLMResponse:
    """LLM 响应"""
    content: str
    model: str
    provider: str
    usage: Dict[str, int] = field(default_factory=dict)
    finish_reason: Optional[str] = None
    error: Optional[str] = None
    latency: float = 0.0


@dataclass
class StreamingChunk:
    """流式响应块"""
    content: str
    delta: str
    model: str
    provider: str
    finish_reason: Optional[str] = None
    error: Optional[str] = None


class CircuitBreaker:
    """熔断器实现"""

    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 60):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.last_failure_time = None
        self.state = "closed"  # closed, open, half_open

    def record_failure(self):
        """记录失败"""
        self.failure_count += 1
        self.last_failure_time = time.time()
        if self.failure_count >= self.failure_threshold:
            self.state = "open"
            logger.warning(f"Circuit breaker opened for provider")

    def record_success(self):
        """记录成功"""
        if self.state == "open":
            self.state = "half_open"
        self.failure_count = 0

    def allow_request(self) -> bool:
        """是否允许请求"""
        if self.state == "closed":
            return True

        if self.state == "open":
            # 检查是否应该进入半开状态
            if self.last_failure_time and (time.time() - self.last_failure_time) > self.recovery_timeout:
                self.state = "half_open"
                return True
            return False

        # half_open 状态，允许一个请求尝试恢复
        return True


class BaseLLMProvider(ABC):
    """LLM 提供商基类"""

    def __init__(self, config: ProviderConfig):
        self.config = config
        self.circuit_breaker = CircuitBreaker()
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(config.timeout),
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=100)
        )

    @abstractmethod
    async def chat_completion(self, request: LLMRequest) -> LLMResponse:
        """聊天补全"""
        pass

    @abstractmethod
    async def chat_completion_stream(self, request: LLMRequest) -> AsyncGenerator[StreamingChunk, None]:
        """流式聊天补全"""
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """健康检查"""
        pass

    async def close(self):
        """关闭客户端"""
        await self._client.aclose()


class MimoProvider(BaseLLMProvider):
    """MiMo 提供商实现（OpenAI 兼容）"""

    async def chat_completion(self, request: LLMRequest) -> LLMResponse:
        """聊天补全"""
        if not self.circuit_breaker.allow_request():
            raise Exception("Circuit breaker is open")

        start_time = time.time()

        try:
            # 准请求数据
            payload = {
                "model": request.model,
                "messages": request.messages or [{"role": "user", "content": request.prompt}],
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
                "stream": False
            }

            # 添加自定义配置
            if request.context and "mimo_config" in request.context:
                payload.update(request.context["mimo_config"])

            response = await self._client.post(
                f"{self.config.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.config.api_key}",
                    "Content-Type": "application/json"
                },
                json=payload
            )

            if response.status_code != 200:
                error_msg = f"API request failed: {response.status_code} - {response.text}"
                logger.error(error_msg)
                self.circuit_breaker.record_failure()
                raise Exception(error_msg)

            data = response.json()
            content = data["choices"][0]["message"]["content"]
            usage = data.get("usage", {})

            self.circuit_breaker.record_success()

            return LLMResponse(
                content=content,
                model=request.model,
                provider=self.config.id,
                usage=usage,
                latency=time.time() - start_time
            )

        except Exception as e:
            logger.error(f"Chat completion error: {str(e)}")
            self.circuit_breaker.record_failure()
            raise

    async def chat_completion_stream(self, request: LLMRequest) -> AsyncGenerator[StreamingChunk, None]:
        """流式聊天补全"""
        if not self.circuit_breaker.allow_request():
            raise Exception("Circuit breaker is open")

        start_time = time.time()

        try:
            payload = {
                "model": request.model,
                "messages": request.messages or [{"role": "user", "content": request.prompt}],
                "temperature": request.temperature,
                "max_tokens": request.max_tokens,
                "stream": True,
                "stream_options": {"include_usage": True}
            }

            if request.context and "mimo_config" in request.context:
                payload.update(request.context["mimo_config"])

            async with self._client.stream(
                "POST",
                f"{self.config.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.config.api_key}",
                    "Content-Type": "application/json"
                },
                json=payload
            ) as response:

                if response.status_code != 200:
                    error_msg = f"Streaming request failed: {response.status_code}"
                    logger.error(error_msg)
                    self.circuit_breaker.record_failure()
                    raise Exception(error_msg)

                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        data = json.loads(line[6:])

                        if data.get("choices"):
                            choice = data["choices"][0]
                            delta = choice.get("delta", {}).get("content", "")

                            if delta:
                                chunk = StreamingChunk(
                                    content=delta,
                                    delta=delta,
                                    model=request.model,
                                    provider=self.config.id
                                )
                                yield chunk

                        # 流结束
                        if data.get("choices") and data["choices"][0].get("finish_reason"):
                            yield StreamingChunk(
                                content="",
                                delta="",
                                model=request.model,
                                provider=self.config.id,
                                finish_reason=data["choices"][0]["finish_reason"]
                            )
                            break

                self.circuit_breaker.record_success()

        except Exception as e:
            logger.error(f"Streaming chat completion error: {str(e)}")
            self.circuit_breaker.record_failure()
            # 发送错误 chunk
            yield StreamingChunk(
                content="",
                delta="",
                model=request.model,
                provider=self.config.id,
                error=str(e)
            )

    async def health_check(self) -> bool:
        """健康检查"""
        try:
            response = await self._client.get(
                f"{self.config.base_url}/models",
                headers={"Authorization": f"Bearer {self.config.api_key}"}
            )
            return response.status_code == 200
        except Exception as e:
            logger.error(f"Health check failed: {str(e)}")
            return False


class LLMService:
    """LLM 服务主类"""

    def __init__(self):
        self.providers: Dict[str, BaseLLMProvider] = {}
        self.current_provider: Optional[str] = None
        self.provider_configs: Dict[str, ProviderConfig] = {}
        self._health_check_task: Optional[asyncio.Task] = None
        self._is_running = False

    def register_provider(self, config: ProviderConfig):
        """注册提供商"""
        provider = self._create_provider(config)
        self.providers[config.id] = provider
        self.provider_configs[config.id] = config
        logger.info(f"Registered LLM provider: {config.name}")

        # 如果是第一个提供商，设为当前提供商
        if self.current_provider is None:
            self.current_provider = config.id

    def _create_provider(self, config: ProviderConfig) -> BaseLLMProvider:
        """创建提供商实例"""
        if config.type == ProviderType.MIMO:
            return MimoProvider(config)
        elif config.type == ProviderType.OPENAI:
            # TODO: 实现 OpenAI Provider
            raise NotImplementedError("OpenAI provider not implemented yet")
        elif config.type == ProviderType.ANTHROPIC:
            # TODO: 实现 Anthropic Provider
            raise NotImplementedError("Anthropic provider not implemented yet")
        else:
            raise ValueError(f"Unsupported provider type: {config.type}")

    async def switch_provider(self, provider_id: str) -> bool:
        """切换当前提供商"""
        if provider_id not in self.providers:
            logger.error(f"Provider {provider_id} not found")
            return False

        # 停止当前提供商的健康检查
        if self.current_provider and self._health_check_task:
            self._health_check_task.cancel()
            try:
                await self._health_check_task
            except asyncio.CancelledError:
                pass

        # 切换到新提供商
        self.current_provider = provider_id

        # 启动新提供商的健康检查
        if self._is_running:
            self._health_check_task = asyncio.create_task(self._health_check_loop())

        logger.info(f"Switched to provider: {provider_id}")
        return True

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type(Exception)
    )
    async def chat_completion(self, request: LLMRequest) -> LLMResponse:
        """聊天补全"""
        if not self.current_provider:
            raise Exception("No provider available")

        provider = self.providers[self.current_provider]

        # 健康检查
        if not await provider.health_check():
            logger.warning(f"Provider {self.current_provider} health check failed")
            # 尝试切换到备用提供商
            await self._try_failover()

        return await provider.chat_completion(request)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type(Exception)
    )
    async def chat_completion_stream(self, request: LLMRequest) -> AsyncGenerator[StreamingChunk, None]:
        """流式聊天补全"""
        if not self.current_provider:
            raise Exception("No provider available")

        provider = self.providers[self.current_provider]

        # 健康检查
        if not await provider.health_check():
            logger.warning(f"Provider {self.current_provider} health check failed")
            # 尝试切换到备用提供商
            await self._try_failover()

        async for chunk in provider.chat_completion_stream(request):
            yield chunk

    async def _try_failover(self):
        """故障转移"""
        for provider_id, provider in self.providers.items():
            if provider_id != self.current_provider and provider.config.failover_enabled:
                logger.info(f"Attempting failover to {provider_id}")
                if await provider.health_check():
                    await self.switch_provider(provider_id)
                    return

    async def _health_check_loop(self):
        """健康检查循环"""
        while self._is_running:
            try:
                for provider_id, provider in self.providers.items():
                    if provider.config.enabled:
                        is_healthy = await provider.health_check()
                        logger.debug(f"Provider {provider_id} health: {is_healthy}")

                await asyncio.sleep(30)  # 30秒检查一次

            except Exception as e:
                logger.error(f"Health check error: {str(e)}")
                await asyncio.sleep(10)

    async def start(self):
        """启动服务"""
        self._is_running = True
        self._health_check_task = asyncio.create_task(self._health_check_loop())
        logger.info("LLM Service started")

    async def stop(self):
        """停止服务"""
        self._is_running = False
        if self._health_check_task:
            self._health_check_task.cancel()

        # 关闭所有提供商
        for provider in self.providers.values():
            await provider.close()

        logger.info("LLM Service stopped")

    def get_current_provider(self) -> Optional[str]:
        """获取当前提供商"""
        return self.current_provider

    def get_available_providers(self) -> List[str]:
        """获取可用提供商列表"""
        return [
            pid for pid, config in self.provider_configs.items()
            if config.enabled
        ]


# 全局 LLM 服务实例
llm_service = LLMService()


# 初始化默认配置
async def init_default_providers():
    """初始化默认提供商配置"""
    # 默认 MiMo 配置
    mimo_config = ProviderConfig(
        id="mimo",
        name="MiMo (Default)",
        type=ProviderType.MIMO,
        base_url="https://api.mimo.ai/v1",
        api_key="your_api_key_here",  # 应该从环境变量获取
        models=[
            ModelConfig(
                id="gpt-4-turbo",
                name="GPT-4 Turbo",
                provider=ProviderType.MIMO,
                model="gpt-4-turbo-preview",
                max_tokens=4000,
                temperature=0.7
            ),
            ModelConfig(
                id="gpt-3.5",
                name="GPT-3.5",
                provider=ProviderType.MIMO,
                model="gpt-3.5-turbo",
                max_tokens=4000,
                temperature=0.7
            )
        ]
    )

    llm_service.register_provider(mimo_config)