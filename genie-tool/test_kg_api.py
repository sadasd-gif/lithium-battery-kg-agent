#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试知识图谱 API 端点
模拟 Java 后端调用 Python 服务
"""

import asyncio
import aiohttp
import json

async def test_kg_deepsearch_api():
    """测试 /v1/tool/kg_deepsearch 端点"""
    print("=" * 60)
    print("测试 KG DeepSearch API 端点")
    print("=" * 60)
    
    url = "http://127.0.0.1:1601/v1/tool/kg_deepsearch"
    
    payload = {
        "request_id": "test-api-001",
        "query": "分析碳酸锂的供需趋势和投资价值",
        "search_engines": ["serp"],
        "stream": True
    }
    
    print(f"\n请求URL: {url}")
    print(f"请求参数: {json.dumps(payload, ensure_ascii=False, indent=2)}")
    print("\n开始接收流式响应...\n")
    print("-" * 60)
    
    message_count = {"status": 0, "entities": 0, "kg_data": 0, 
                     "graph": 0, "web_results": 0, "report": 0, "error": 0}
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=300)) as response:
                print(f"响应状态码: {response.status}")
                print(f"响应头: {dict(response.headers)}\n")
                
                async for line in response.content:
                    line = line.decode('utf-8').strip()
                    
                    if not line:
                        continue
                    
                    if line.startswith("data: "):
                        data = line[6:]
                        
                        if data == "[DONE]":
                            print("\n[DONE] 流式响应结束")
                            break
                        
                        if data == "heartbeat":
                            continue
                        
                        try:
                            message = json.loads(data)
                            msg_type = message.get("messageType", "unknown")
                            msg_data = message.get("data", {})
                            
                            if msg_type in message_count:
                                message_count[msg_type] += 1
                            
                            # 打印消息摘要
                            if msg_type == "status":
                                print(f"[状态] {msg_data.get('message', '')}")
                            elif msg_type == "entities":
                                print(f"[实体] {msg_data.get('entities', [])}")
                            elif msg_type == "kg_data":
                                kg = msg_data.get('data', {})
                                print(f"[KG数据] 包含 {len(kg)} 个实体")
                            elif msg_type == "graph":
                                graph = msg_data.get('graph', {})
                                print(f"[关系图] {msg_data.get('entity', '')} - {len(graph.get('nodes', []))} 节点")
                            elif msg_type == "web_results":
                                print(f"[Web搜索] {msg_data.get('count', 0)} 条结果")
                            elif msg_type == "report":
                                if msg_data.get('is_complete'):
                                    content = msg_data.get('content', '')
                                    print(f"[报告完成] 共 {len(content)} 字符")
                                elif message_count["report"] <= 3:
                                    # 只打印前几个报告块
                                    content = msg_data.get('content', '')[:30]
                                    print(f"[报告块] {content}...")
                            elif msg_type == "error":
                                print(f"[错误] {msg_data.get('message', '')}")
                                
                        except json.JSONDecodeError:
                            print(f"[解析错误] {data[:100]}")
                    
    except aiohttp.ClientError as e:
        print(f"\n❌ 连接错误: {e}")
        print("\n请确保 Python 服务已启动:")
        print("  cd joyagent-jdgenie-data_agent/genie-tool")
        print("  python -m uvicorn genie_tool.server:app --host 0.0.0.0 --port 1601")
        return
    
    print("-" * 60)
    print("\n消息统计:")
    for msg_type, count in message_count.items():
        if count > 0:
            print(f"  - {msg_type}: {count} 条")
    
    print("\n✅ API 测试完成!")


async def test_kg_query_api():
    """测试 /v1/tool/kg/query 端点"""
    print("\n" + "=" * 60)
    print("测试 KG Query API 端点")
    print("=" * 60)
    
    url = "http://127.0.0.1:1601/v1/tool/kg/query"
    
    # 测试供应链查询
    payload = {
        "query_type": "supply_chain",
        "chemical_name": "碳酸锂",
        "year": 2024,
        "depth": 2
    }
    
    print(f"\n请求: {json.dumps(payload, ensure_ascii=False)}")
    
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload) as response:
                result = await response.json()
                print(f"响应: {json.dumps(result, ensure_ascii=False, indent=2)[:500]}...")
                
                if result.get("success"):
                    print("\n✅ KG Query API 测试通过!")
                else:
                    print(f"\n❌ KG Query API 测试失败: {result.get('error')}")
                    
    except aiohttp.ClientError as e:
        print(f"\n❌ 连接错误: {e}")


if __name__ == "__main__":
    print("开始测试 API 端点...\n")
    print("注意: 请先启动 Python 服务:")
    print("  cd joyagent-jdgenie-data_agent/genie-tool")
    print("  python -m uvicorn genie_tool.server:app --host 0.0.0.0 --port 1601")
    print()
    
    asyncio.run(test_kg_query_api())
    asyncio.run(test_kg_deepsearch_api())
