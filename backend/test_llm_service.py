#!/usr/bin/env python3
"""
LLM 服务测试脚本
用于验证服务是否正常工作
"""

import asyncio
import json
import os
import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from services.llm_service import llm_service, LLMRequest
from config import get_config


async def test_health():
    """测试健康检查"""
    print("🔍 测试提供商健康状态...")

    config = get_config()
    for provider in config.llm_providers:
        if provider.enabled:
            try:
                provider_obj = llm_service.providers.get(provider.id)
                if provider_obj:
                    is_healthy = await provider_obj.health_check()
                    print(f"  ✅ {provider.name} ({provider.id}): {'健康' if is_healthy else '不健康'}")
                else:
                    print(f"  ⚠️  {provider.name} ({provider.id}): 未注册")
            except Exception as e:
                print(f"  ❌ {provider.name} ({provider.id}): 错误 - {str(e)}")


async def test_chat_completion():
    """测试聊天补全"""
    print("\n💬 测试聊天补全...")

    try:
        request = LLMRequest(
            prompt="你好，请用一句话介绍自己",
            model="gpt-4-turbo-preview",
            provider="mimo",
            temperature=0.7,
            max_tokens=100
        )

        response = await llm_service.chat_completion(request)
        print(f"  ✅ 成功获取响应")
        print(f"  📝 内容: {response.content[:50]}...")
        print(f"  ⏱️  延迟: {response.latency:.2f}s")
        print(f"  📊 使用量: {response.usage}")

    except Exception as e:
        print(f"  ❌ 聊天补全失败: {str(e)}")


async def test_streaming():
    """测试流式聊天"""
    print("\n🌊 测试流式聊天...")

    try:
        request = LLMRequest(
            prompt="请写一个简短的科幻故事开头",
            model="gpt-4-turbo-preview",
            provider="mimo",
            temperature=0.8,
            max_tokens=200,
            stream=True
        )

        chunks = []
        async for chunk in llm_service.chat_completion_stream(request):
            chunks.append(chunk)
            if chunk.delta:
                print(f"  🔤 {chunk.delta}", end="", flush=True)

        print(f"\n  ✅ 流式完成，共收到 {len(chunks)} 个块")

    except Exception as e:
        print(f"  ❌ 流式聊天失败: {str(e)}")


async def test_provider_switch():
    """测试提供商切换"""
    print("\n🔄 测试提供商切换...")

    current = llm_service.get_current_provider()
    print(f"  当前提供商: {current}")

    # 获取其他提供商
    config = get_config()
    other_providers = [p for p in config.llm_providers if p.enabled and p.id != current]

    if other_providers:
        target = other_providers[0]
        print(f"  切换到: {target.name}")

        success = await llm_service.switch_provider(target.id)
        if success:
            print(f"  ✅ 切换成功")
            print(f"  新提供商: {llm_service.get_current_provider()}")
        else:
            print(f"  ❌ 切换失败")
    else:
        print("  ⚠️  没有其他可用提供商")


async def main():
    """主测试函数"""
    print("=" * 50)
    print("🚀 Nature-AI LLM 服务测试")
    print("=" * 50)

    # 检查 API 密钥
    api_key = os.getenv('LLM_API_KEY')
    if not api_key:
        print("❌ 错误: 未设置 LLM_API_KEY 环境变量")
        print("请运行: export LLM_API_KEY='your_api_key_here'")
        return

    # 启动服务
    print("\n📦 启动 LLM 服务...")
    await llm_service.start()

    try:
        # 运行测试
        await test_health()
        await test_chat_completion()
        await test_streaming()
        await test_provider_switch()

    except Exception as e:
        print(f"\n❌ 测试过程中出现错误: {str(e)}")

    finally:
        # 停止服务
        print("\n🛑 停止服务...")
        await llm_service.stop()

    print("\n✨ 测试完成")


if __name__ == "__main__":
    asyncio.run(main())