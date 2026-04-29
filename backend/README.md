# Nature-AI LLM Service

基于 cc-switch 项目架构的模型 API 接入模块，支持多种 LLM 提供商的统一管理和切换。

## 功能特性

- ✅ 多提供商支持（MiMo/OpenAI/Anthropic/自定义）
- ✅ 自动故障转移
- ✅ 熔断器机制
- ✅ 流式和非流式响应
- ✅ 健康检查
- ✅ 动态提供商切换
- ✅ 配置热重载
- ✅ Docker 支持

## 快速开始

### 1. 环境变量设置

```bash
# 设置你的 MiMo API 密钥
export LLM_API_KEY="your_mimo_api_key_here"

# 可选：设置其他提供商密钥
export OPENAI_API_KEY="your_openai_key"
export ANTHROPIC_API_KEY="your_anthropic_key"
```

### 2. 启动服务

#### 方式一：直接启动（推荐开发环境）

```bash
# Linux/macOS
./start.sh

# Windows
start.bat
```

#### 方式二：使用 Docker

```bash
# 构建并启动
docker compose up -d

# 查看日志
docker compose logs -f backend
```

#### 方式三：手动启动

```bash
# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 安装依赖
pip install -r requirements.txt

# 启动服务
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## API 文档

启动服务后访问：
- API 文档：http://localhost:8000/docs
- 交互式文档：http://localhost:8000/redoc

### 核心端点

#### 1. LLM 提供商管理

```bash
# 获取所有提供商
GET /llm/providers/

# 获取指定提供商
GET /llm/providers/{provider_id}

# 创建新提供商
POST /llm/providers/

# 切换提供商
POST /llm/providers/{provider_id}/switch

# 健康检查
GET /llm/providers/{provider_id}/health
```

#### 2. LLM 测试

```bash
# 测试聊天补全
POST /llm/test/chat

# 测试流式聊天
POST /llm/test/chat/stream

# 批量测试
POST /llm/test/batch

# 检查提供商健康
POST /llm/test/provider-health
```

### 使用示例

#### 1. 基础聊天补全

```bash
curl -X POST "http://localhost:8000/llm/test/chat" \
     -H "Content-Type: application/json" \
     -d '{
       "provider_id": "mimo",
       "model": "gpt-4-turbo-preview",
       "prompt": "你好，请介绍一下你自己",
       "temperature": 0.7,
       "max_tokens": 100
     }'
```

#### 2. 流式聊天

```bash
curl -X POST "http://localhost:8000/llm/test/chat/stream" \
     -H "Content-Type: application/json" \
     -d '{
       "provider_id": "mimo",
       "model": "gpt-4-turbo-preview",
       "prompt": "写一个关于AI的小故事",
       "stream": true
     }'
```

#### 3. 添加新提供商

```bash
curl -X POST "http://localhost:8000/llm/providers/" \
     -H "Content-Type: application/json" \
     -d '{
       "id": "openai",
       "name": "OpenAI",
       "type": "openai",
       "base_url": "https://api.openai.com/v1",
       "api_key": "your-openai-key",
       "enabled": true
     }'
```

## 配置说明

### 配置文件 (config.yaml)

```yaml
llm_providers:
  - id: "mimo"
    name: "MiMo (Default)"
    type: "mimo"
    base_url: "https://api.mimo.ai/v1"
    api_key: "${LLM_API_KEY}"
    models:
      - id: "gpt-4-turbo"
        name: "GPT-4 Turbo"
        model: "gpt-4-turbo-preview"
        max_tokens: 4000
        temperature: 0.7
    enabled: true
    failover_enabled: true
    timeout: 120
    max_retries: 3
```

### 支持的提供商类型

- `mimo`: MiMo (OpenAI 兼容)
- `openai`: OpenAI
- `anthropic`: Anthropic Claude
- `custom`: 自定义 API

## 开发指南

### 项目结构

```
backend/
├── api/
│   ├── routes/
│   │   ├── llm_providers.py    # 提供商管理
│   │   └── llm_test.py        # 测试端点
│   └── deps.py                # 依赖注入
├── services/
│   └── llm_service.py         # LLM 服务核心
├── config.py                  # 配置管理
├── main.py                    # 应用入口
└── requirements.txt           # 依赖列表
```

### 添加新提供商

1. 在 `services/llm_service.py` 中创建新的 Provider 类
2. 继承 `BaseLLMProvider` 基类
3. 实现 `chat_completion` 和 `chat_completion_stream` 方法
4. 在 `llm_service.py` 的 `_create_provider` 中添加分支
5. 更新配置文件模板

### 测试

```bash
# 运行 API 测试
curl http://localhost:8000/health

# 测试健康检查
curl -X POST "http://localhost:8000/llm/test/provider-health"
```

## 故障排除

### 常见问题

1. **API 密钥错误**
   - 检查环境变量 `LLM_API_KEY`
   - 确认配置文件中的 `api_key`

2. **提供商不可用**
   - 检查网络连接
   - 使用健康检查端点
   - 尝试切换到其他提供商

3. **熔断器打开**
   - 查看失败计数
   - 使用 `/llm/providers/{id}/reset-circuit` 重置

### 日志查看

```bash
# Docker 环境
docker compose logs -f backend

# 直接运行
tail -f logs/api.log
```

## 性能优化

- 使用 Redis 缓存响应
- 启用 Gzip 压缩
- 合理设置连接池大小
- 使用流式响应减少延迟

## 安全注意事项

- 不要在代码中硬编码 API 密钥
- 使用 HTTPS 在生产环境
- 定期轮换 API 密钥
- 限制 API 调用频率

## 贡献指南

1. Fork 项目
2. 创建特性分支
3. 提交更改
4. 创建 Pull Request

## 许可证

MIT License