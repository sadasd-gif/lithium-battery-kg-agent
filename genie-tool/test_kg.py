#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
知识图谱功能测试脚本
"""

import asyncio
import sys
import os

# 添加路径
sys.path.insert(0, os.path.dirname(__file__))

from genie_tool.tool.kg_tool import KGTool, KGEntityNotFoundError
from genie_tool.tool.kg_deepsearch import KGDeepSearch


def test_kg_tool():
    """测试知识图谱查询工具"""
    print("\n" + "=" * 50)
    print("测试知识图谱查询工具")
    print("=" * 50)
    
    kg_tool = KGTool()
    
    try:
        # 测试 1: 查询供应链
        print("\n1. 查询碳酸锂的供应链关系...")
        result = kg_tool.query_supply_chain("碳酸锂")
        print(f"   上游: {[u['name'] for u in result['upstream']]}")
        print(f"   下游: {[d['name'] for d in result['downstream']]}")
        
        # 测试 2: 查询生产商
        print("\n2. 查询碳酸锂的生产商...")
        producers = kg_tool.query_producers("碳酸锂")
        for p in producers[:3]:
            print(f"   - {p['company']}: {p['capacity']} 万吨/年")
        
        # 测试 3: 查询消费商
        print("\n3. 查询磷酸铁锂的消费商...")
        consumers = kg_tool.query_consumers("磷酸铁锂")
        for c in consumers[:3]:
            print(f"   - {c['company']}: {c['volume']} 万吨/年")
        
        # 测试 4: 供需分析
        print("\n4. 分析碳酸锂的供需...")
        sd = kg_tool.analyze_supply_demand("碳酸锂")
        print(f"   总供给: {sd['total_supply']} 万吨")
        print(f"   总需求: {sd['total_demand']} 万吨")
        print(f"   供需比: {sd['supply_demand_ratio']}")
        print(f"   状态: {sd['status']}")
        
        # 测试 5: 获取关系图数据
        print("\n5. 获取碳酸锂的关系图数据...")
        graph = kg_tool.get_graph_data("碳酸锂")
        print(f"   节点数: {len(graph['nodes'])}")
        print(f"   边数: {len(graph['edges'])}")
        
        # 测试 6: 查询不存在的实体
        print("\n6. 测试异常处理（查询不存在的实体）...")
        try:
            kg_tool.query_supply_chain("不存在的化学品")
        except KGEntityNotFoundError as e:
            print(f"   ✅ 正确捕获异常: {e}")
        
        print("\n✅ 所有测试通过！")
        
    finally:
        kg_tool.close()


async def test_kg_deepsearch():
    """测试知识图谱深度搜索"""
    print("\n" + "=" * 50)
    print("测试知识图谱深度搜索")
    print("=" * 50)
    
    kg_search = KGDeepSearch(engines=["bing"])
    
    query = "分析碳酸锂的供需趋势"
    request_id = "test_001"
    
    print(f"\n查询: {query}")
    print("=" * 50)
    
    async for response in kg_search.run(query, request_id, stream=True):
        import json
        data = json.loads(response)
        msg_type = data.get("messageType")
        
        if msg_type == "status":
            print(f"\n[状态] {data['data']['message']}")
        elif msg_type == "entities":
            print(f"[实体] {data['data']['entities']}")
        elif msg_type == "kg_data":
            print(f"[KG数据] 已获取知识图谱数据")
        elif msg_type == "graph":
            print(f"[关系图] 实体: {data['data']['entity']}")
        elif msg_type == "search_queries":
            print(f"[搜索] 查询词: {data['data']['queries']}")
        elif msg_type == "web_results":
            print(f"[搜索] 获取 {data['data']['count']} 条结果")
        elif msg_type == "report":
            if not data['data']['accumulated']:
                print(data['data']['content'], end='', flush=True)
        elif msg_type == "error":
            print(f"\n[错误] {data['data']['message']}")
    
    print("\n\n✅ 深度搜索测试完成！")


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='知识图谱功能测试')
    parser.add_argument('--test', choices=['tool', 'search', 'all'], default='all',
                       help='测试类型: tool(工具), search(深度搜索), all(全部)')
    
    args = parser.parse_args()
    
    if args.test in ['tool', 'all']:
        test_kg_tool()
    
    if args.test in ['search', 'all']:
        asyncio.run(test_kg_deepsearch())
