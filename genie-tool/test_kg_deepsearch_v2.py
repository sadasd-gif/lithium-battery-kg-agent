#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试改进后的知识图谱深度搜索
验证：联网搜索是否利用了知识图谱的上下游和公司信息
"""

import asyncio
import json
import sys
sys.path.insert(0, '.')

from genie_tool.tool.kg_deepsearch import KGDeepSearch


async def test_kg_deepsearch():
    """测试知识图谱+联网搜索的深度研究"""
    print("=" * 60)
    print("测试改进后的知识图谱深度搜索")
    print("验证：联网搜索是否利用了知识图谱的上下游和公司信息")
    print("=" * 60)
    
    # 初始化
    kg_search = KGDeepSearch(engines=["serp"])
    
    query = "碳酸锂投资分析"
    request_id = "test_v2_001"
    
    print(f"\n用户查询: {query}")
    print("-" * 60)
    
    # 收集所有消息
    messages = []
    
    async for chunk in kg_search.run(query=query, request_id=request_id, stream=True):
        try:
            msg = json.loads(chunk)
            messages.append(msg)
            msg_type = msg.get("messageType", "unknown")
            data = msg.get("data", {})
            
            if msg_type == "status":
                print(f"\n📍 状态: {data.get('message', '')}")
            
            elif msg_type == "entities":
                print(f"\n🔍 识别到实体: {data.get('entities', [])}")
            
            elif msg_type == "kg_data":
                print(f"\n📊 知识图谱数据:")
                kg_data = data.get("data", {})
                for entity, entity_data in kg_data.items():
                    if "error" in entity_data:
                        print(f"  {entity}: 错误 - {entity_data['error']}")
                        continue
                    
                    # 显示上下游
                    if "supply_chain" in entity_data:
                        sc = entity_data["supply_chain"]
                        upstream = [u["name"] for u in sc.get("upstream", []) if u.get("name")]
                        downstream = [d["name"] for d in sc.get("downstream", []) if d.get("name")]
                        print(f"  {entity}:")
                        print(f"    上游: {upstream}")
                        print(f"    下游: {downstream}")
                    
                    # 显示生产商
                    if "producers" in entity_data:
                        producers = [p["company"] for p in entity_data["producers"][:3]]
                        print(f"    生产商: {producers}")
                    
                    # 显示消费商
                    if "consumers" in entity_data:
                        consumers = [c["company"] for c in entity_data["consumers"][:3]]
                        print(f"    消费商: {consumers}")
            
            elif msg_type == "web_results":
                print(f"\n🌐 联网搜索结果 (共 {data.get('count', 0)} 条):")
                for i, result in enumerate(data.get("results", [])[:5], 1):
                    print(f"  {i}. {result.get('title', '')[:50]}...")
            
            elif msg_type == "report":
                if data.get("is_complete"):
                    print(f"\n📝 报告生成完成 (长度: {len(data.get('content', ''))} 字符)")
            
            elif msg_type == "error":
                print(f"\n❌ 错误: {data.get('message', '')}")
        
        except json.JSONDecodeError:
            pass
    
    print("\n" + "=" * 60)
    print("✅ 测试完成！")
    print("=" * 60)
    
    # 验证关键点
    print("\n📋 验证结果:")
    
    # 检查是否有知识图谱数据
    kg_msg = next((m for m in messages if m.get("messageType") == "kg_data"), None)
    if kg_msg:
        print("  ✅ 知识图谱查询成功")
        kg_data = kg_msg.get("data", {}).get("data", {})
        if "碳酸锂" in kg_data:
            entity_data = kg_data["碳酸锂"]
            if "producers" in entity_data and entity_data["producers"]:
                print(f"  ✅ 找到生产商: {[p['company'] for p in entity_data['producers'][:3]]}")
            if "supply_chain" in entity_data:
                downstream = [d["name"] for d in entity_data["supply_chain"].get("downstream", []) if d.get("name")]
                if downstream:
                    print(f"  ✅ 找到下游产品: {downstream[:3]}")
    else:
        print("  ❌ 知识图谱查询失败")
    
    # 检查是否有联网搜索结果
    web_msg = next((m for m in messages if m.get("messageType") == "web_results"), None)
    if web_msg:
        count = web_msg.get("data", {}).get("count", 0)
        print(f"  ✅ 联网搜索成功，获取 {count} 条结果")
    else:
        print("  ❌ 联网搜索失败")


if __name__ == "__main__":
    asyncio.run(test_kg_deepsearch())
