"""
配置管理模块
基于 cc-switch 项目的配置架构设计
"""

import os
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
import yaml
from pathlib import Path


@dataclass
class DatabaseConfig:
    """数据库配置"""
    url: str = "sqlite:///./nature_ai.db"
    echo: bool = False
    pool_size: int = 10
    max_overflow: int = 20


@dataclass
class RedisConfig:
    """Redis 配置"""
    host: str = "localhost"
    port: int = 6379
    password: Optional[str] = None
    db: int = 0
    decode_responses: bool = True


@dataclass
class ChromaConfig:
    """ChromaDB 配置"""
    host: str = "localhost"
    port: int = 8000
    collection_prefix: str = "nature_ai_"
    persist_directory: str = "./chroma_data"


@dataclass
class LLMProviderConfig:
    """LLM 提供商配置"""
    id: str
    name: str
    type: str
    base_url: str
    api_key: str
    models: List[Dict[str, Any]] = field(default_factory=list)
    enabled: bool = True
    failover_enabled: bool = True
    timeout: int = 120
    max_retries: int = 3


@dataclass
class AppConfig:
    """应用配置"""
    app_name: str = "Nature-AI"
    version: str = "1.0.0"
    debug: bool = True
    host: str = "0.0.0.0"
    port: int = 8000
    secret_key: str = "your-secret-key-here"

    # 子配置
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    redis: RedisConfig = field(default_factory=RedisConfig)
    chroma: ChromaConfig = field(default_factory=ChromaConfig)
    llm_providers: List[LLMProviderConfig] = field(default_factory=list)


class ConfigManager:
    """配置管理器"""

    def __init__(self, config_file: str = "config.yaml"):
        self.config_file = Path(config_file)
        self.config: AppConfig = AppConfig()
        self._load_config()

    def _load_config(self):
        """加载配置"""
        if self.config_file.exists():
            with open(self.config_file, 'r', encoding='utf-8') as f:
                if self.config_file.suffix.lower() == '.yaml':
                    data = yaml.safe_load(f)
                else:
                    data = json.load(f)

            self._update_config_from_dict(data)
        else:
            # 创建默认配置文件
            self._create_default_config()

    def _update_config_from_dict(self, data: Dict[str, Any]):
        """从字典更新配置"""
        # 更新基础配置
        for key, value in data.items():
            if key in ['app_name', 'version', 'debug', 'host', 'port', 'secret_key']:
                setattr(self.config, key, value)

        # 更新子配置
        if 'database' in data:
            self.config.database = DatabaseConfig(**data['database'])

        if 'redis' in data:
            self.config.redis = RedisConfig(**data['redis'])

        if 'chroma' in data:
            self.config.chroma = ChromaConfig(**data['chroma'])

        if 'llm_providers' in data:
            self.config.llm_providers = [
                LLMProviderConfig(**provider)
                for provider in data['llm_providers']
            ]

    def _create_default_config(self):
        """创建默认配置文件"""
        default_config = {
            'app_name': 'Nature-AI',
            'version': '1.0.0',
            'debug': True,
            'host': '0.0.0.0',
            'port': 8000,
            'secret_key': os.getenv('SECRET_KEY', 'nature-ai-secret-key'),

            'database': {
                'url': os.getenv('DATABASE_URL', 'sqlite:///./nature_ai.db'),
                'echo': False,
                'pool_size': 10,
                'max_overflow': 20
            },

            'redis': {
                'host': os.getenv('REDIS_HOST', 'localhost'),
                'port': int(os.getenv('REDIS_PORT', 6379)),
                'password': os.getenv('REDIS_PASSWORD'),
                'db': 0,
                'decode_responses': True
            },

            'chroma': {
                'host': os.getenv('CHROMADB_HOST', 'localhost'),
                'port': int(os.getenv('CHROMADB_PORT', 8000)),
                'collection_prefix': 'nature_ai_',
                'persist_directory': os.getenv('CHROMADB_PERSIST_DIR', './chroma_data')
            },

            'llm_providers': [
                {
                    'id': 'mimo',
                    'name': 'MiMo (Default)',
                    'type': 'mimo',
                    'base_url': 'https://api.mimo.ai/v1',
                    'api_key': os.getenv('LLM_API_KEY', ''),
                    'models': [
                        {
                            'id': 'gpt-4-turbo',
                            'name': 'GPT-4 Turbo',
                            'model': 'gpt-4-turbo-preview',
                            'max_tokens': 4000,
                            'temperature': 0.7
                        },
                        {
                            'id': 'gpt-3.5',
                            'name': 'GPT-3.5',
                            'model': 'gpt-3.5-turbo',
                            'max_tokens': 4000,
                            'temperature': 0.7
                        }
                    ],
                    'enabled': True,
                    'failover_enabled': True,
                    'timeout': 120,
                    'max_retries': 3
                }
            ]
        }

        # 写入配置文件
        with open(self.config_file, 'w', encoding='utf-8') as f:
            if self.config_file.suffix.lower() == '.yaml':
                yaml.dump(default_config, f, default_flow_style=False, allow_unicode=True)
            else:
                json.dump(default_config, f, indent=2, ensure_ascii=False)

        self._update_config_from_dict(default_config)

    def get(self) -> AppConfig:
        """获取配置"""
        return self.config

    def update_llm_provider(self, provider: LLMProviderConfig):
        """更新 LLM 提供商配置"""
        for i, p in enumerate(self.config.llm_providers):
            if p.id == provider.id:
                self.config.llm_providers[i] = provider
                break
        else:
            self.config.llm_providers.append(provider)

        self.save()

    def get_llm_provider(self, provider_id: str) -> Optional[LLMProviderConfig]:
        """获取指定的 LLM 提供商配置"""
        for provider in self.config.llm_providers:
            if provider.id == provider_id:
                return provider
        return None

    def get_active_llm_providers(self) -> List[LLMProviderConfig]:
        """获取活跃的 LLM 提供商"""
        return [p for p in self.config.llm_providers if p.enabled]

    def save(self):
        """保存配置到文件"""
        config_dict = {
            'app_name': self.config.app_name,
            'version': self.config.version,
            'debug': self.config.debug,
            'host': self.config.host,
            'port': self.config.port,
            'secret_key': self.config.secret_key,
            'database': {
                'url': self.config.database.url,
                'echo': self.config.database.echo,
                'pool_size': self.config.database.pool_size,
                'max_overflow': self.config.database.max_overflow
            },
            'redis': {
                'host': self.config.redis.host,
                'port': self.config.redis.port,
                'password': self.config.redis.password,
                'db': self.config.redis.db,
                'decode_responses': self.config.redis.decode_responses
            },
            'chroma': {
                'host': self.config.chroma.host,
                'port': self.config.chroma.port,
                'collection_prefix': self.config.chroma.collection_prefix,
                'persist_directory': self.config.chroma.persist_directory
            },
            'llm_providers': [
                {
                    'id': p.id,
                    'name': p.name,
                    'type': p.type,
                    'base_url': p.base_url,
                    'api_key': p.api_key,
                    'models': p.models,
                    'enabled': p.enabled,
                    'failover_enabled': p.failover_enabled,
                    'timeout': p.timeout,
                    'max_retries': p.max_retries
                }
                for p in self.config.llm_providers
            ]
        }

        with open(self.config_file, 'w', encoding='utf-8') as f:
            if self.config_file.suffix.lower() == '.yaml':
                yaml.dump(config_dict, f, default_flow_style=False, allow_unicode=True)
            else:
                json.dump(config_dict, f, indent=2, ensure_ascii=False)


# 全局配置管理器实例
config_manager = ConfigManager()


def get_config() -> AppConfig:
    """获取配置的便捷函数"""
    return config_manager.get()