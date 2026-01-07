#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试知识图谱深度研究端点
验证并行执行 + 类型标签的实现
"""

import asyncio
import json
import sys
from typing import Dict, List

# 添加路径
sys.path.insert(0, '.')

# 加载环境变量
from dotenv import load_dotenv
load_dotenv()

from genie_tool.tool.kg_deepsearch import KGDeepSearch


async def test_kg_deepsearch():
    """测试KG深度研究"""
    print("=" * 80)
    print("测试知识图谱深度研究（方案3：并行执行 + 类型标签）")
    print("=" * 80)
    
    kg_search = KGDeepSearch(engines=["serp"])
    
    query = "分析碳酸锂的供需趋势和投资价值"
    request_id = "test-kg-001"
    
    print(f"\n查询: {query}")
    print(f"请求ID: {request_id}\n")
    
    # 记录消息类型和顺序
    message_types = []
    message_count = {"status": 0, "entities": 0, "kg_data": 0, "graph": 0, 
                     "web_results": 0, "report": 0, "error": 0}
    
    print("开始流式输出：\n")
    print("-" * 80)
    
    try:
        async for chunk in kg_search.run(
            query=query,
            request_id=request_id,
            stream=True
        ):
            # 解析消息
            try:
                message = json.loads(chunk)
                msg_type = message.get("messageType", "unknown")
                data = message.get("data", {})
                is_final = message.get("isFinal", False)
                
                # 记录消息类型
                message_types.append(msg_type)
                if msg_type in message_count:
                    message_count[msg_type] += 1
                
                # 打印消息（简化版）
                if msg_type == "status":
                    print(f"[状态] {data.get('message', '')}")
                    
                elif msg_type == "entities":
                    entities = data.get('entities', [])
                    print(f"[实体] 识别到: {', '.join(entities)}")
                    
                elif msg_type == "kg_data":
                    kg_data = data.get('data', {})
                    print(f"[KG数据] 查询完成，包含 {len(kg_data)} 个实体的数据")
                    for entity, entity_data in kg_data.items():
                        if "error" in entity_data:
                            print(f"  - {entity}: {entity_data['error']}")
                        else:
                            print(f"  - {entity}: 供应链、生产商、供需数据已获取")
                    
                elif msg_type == "graph":
                    entity = data.get('entity', '')
                    graph = data.get('graph', {})
                    nodes = graph.get('nodes', [])
                    edges = graph.get('edges', [])
                    print(f"[关系图] {entity} - {len(nodes)} 个节点, {len(edges)} 条边")
                    
                elif msg_type == "web_results":
                    results = data.get('results', [])
                    count = data.get('count', 0)
                    print(f"[Web搜索] 获取 {count} 条结果")
                    for i, result in enumerate(results[:3], 1):
                        print(f"  {i}. {result.get('title', '')[:50]}...")
                    
                elif msg_type == "report":
                    content = data.get('content', '')
                    is_chunk = data.get('is_chunk', False)
                    is_complete = data.get('is_complete', False)
                    
                    if is_complete:
                        print(f"[报告] 完整报告已生成（共 {len(content)} 字符）")
                    elif is_chunk:
                        # 只打印前50个字符
                        preview = content[:50].replace('\n', ' ')
                        print(f"[报告块] {preview}...")
                    
                elif msg_type == "error":
                    error_msg = data.get('message', '')
                    print(f"[错误] {error_msg}")
                
                if is_final:
                    print("\n[完成] 研究流程结束")
                    
            except json.JSONDecodeError as e:
                print(f"[解析错误] {chunk[:100]}")
                
    except Exception as e:
        print(f"\n[异常] {e}")
        import traceback
        traceback.print_exc()
    
    print("-" * 80)
    print("\n统计信息：")
    print(f"消息类型顺序: {' → '.join(message_types[:10])}...")
    print(f"消息类型计数:")
    for msg_type, count in message_count.items():
        if count > 0:
            print(f"  - {msg_type}: {count} 条")
    
    # 验证并行执行
    print("\n并行执行验证：")
    kg_index = message_types.index("kg_data") if "kg_data" in message_types else -1
    web_index = message_types.index("web_results") if "web_results" in message_types else -1
    
    if kg_index > 0 and web_index > 0:
        if abs(kg_index - web_index) <= 3:
            print("  ✓ KG和Web消息位置接近，说明是并行执行")
            if kg_index < web_index:
                print("  ✓ KG先完成，Web后完成")
            else:
                print("  ✓ Web先完成，KG后完成")
        else:
            print("  ✗ KG和Web消息位置相差较大，可能不是并行执行")
    
    print("\n" + "=" * 80)


if __name__ == "__main__":
    asyncio.run(test_kg_deepsearch())
