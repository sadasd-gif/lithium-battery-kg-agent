#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简化测试：只测试知识图谱和搜索功能（跳过LLM）
"""

import asyncio
import os
import sys

# 添加路径
sys.path.insert(0, '.')

from dotenv import load_dotenv
load_dotenv()

async def test_kg_only():
    """测试知识图谱查询"""
    print("=" * 60)
    print("测试1: 知识图谱查询")
    print("=" * 60)
    
    from genie_tool.tool.kg_tool import KGTool
    
    kg = KGTool()
    try:
        # 测试供应链查询
        print("\n1.1 查询碳酸锂供应链...")
        result = kg.query_supply_chain("碳酸锂")
        print(f"  化学品: {result['chemical']}")
        print(f"  上游: {[u['name'] for u in result['upstream']]}")
        print(f"  下游: {[d['name'] for d in result['downstream']]}")
        
        # 测试生产商查询
        print("\n1.2 查询碳酸锂生产商...")
        producers = kg.query_producers("碳酸锂")
        print(f"  生产商数量: {len(producers)}")
        for p in producers[:3]:
            print(f"    - {p['company']}: {p.get('capacity', 'N/A')} 万吨/年")
        
        # 测试供需分析
        print("\n1.3 供需分析...")
        sd = kg.analyze_supply_demand("碳酸锂")
        print(f"  总供给: {sd['total_supply']} 万吨")
        print(f"  总需求: {sd['total_demand']} 万吨")
        print(f"  供需比: {sd['supply_demand_ratio']}")
        print(f"  状态: {sd['status']}")
        
        # 测试图数据
        print("\n1.4 获取关系图数据...")
        graph = kg.get_graph_data("碳酸锂")
        print(f"  节点数: {len(graph['nodes'])}")
        print(f"  边数: {len(graph['edges'])}")
        
        print("\n✅ 知识图谱测试通过!")
        
    except Exception as e:
        print(f"\n❌ 知识图谱测试失败: {e}")
        import traceback
        traceback.print_exc()
    finally:
        kg.close()


async def test_serper_search():
    """测试Serper搜索"""
    print("\n" + "=" * 60)
    print("测试2: Serper搜索")
    print("=" * 60)
    
    serper_url = os.getenv("SERPER_SEARCH_URL")
    serper_key = os.getenv("SERPER_SEARCH_API_KEY")
    
    print(f"  SERPER_SEARCH_URL: {serper_url}")
    print(f"  SERPER_SEARCH_API_KEY: {serper_key[:10]}..." if serper_key else "  SERPER_SEARCH_API_KEY: None")
    
    if not serper_url or not serper_key:
        print("\n❌ Serper配置缺失，跳过测试")
        return
    
    from genie_tool.tool.search_component.search_engine import SerperSearch
    
    try:
        search = SerperSearch()
        print(f"\n2.1 搜索 '碳酸锂 价格走势'...")
        
        docs = await search.search("碳酸锂 价格走势")
        print(f"  返回 {len(docs)} 条结果")
        
        for i, doc in enumerate(docs[:3], 1):
            print(f"  {i}. {doc.title[:50]}...")
            print(f"     URL: {doc.link[:60]}...")
        
        print("\n✅ Serper搜索测试通过!")
        
    except Exception as e:
        print(f"\n❌ Serper搜索测试失败: {e}")
        import traceback
        traceback.print_exc()


async def test_deepseek():
    """测试DeepSeek LLM"""
    print("\n" + "=" * 60)
    print("测试3: DeepSeek LLM")
    print("=" * 60)
    
    deepseek_key = os.getenv("DEEPSEEK_API_KEY")
    print(f"  DEEPSEEK_API_KEY: {deepseek_key[:10]}..." if deepseek_key else "  DEEPSEEK_API_KEY: None")
    
    if not deepseek_key:
        print("\n❌ DeepSeek配置缺失，跳过测试")
        return
    
    from genie_tool.util.llm_util import ask_llm
    
    try:
        print("\n3.1 测试简单对话...")
        response = ""
        async for chunk in ask_llm(
            "你好，请用一句话介绍碳酸锂",
            model="deepseek/deepseek-chat",
            stream=False,
            only_content=True
        ):
            response = chunk
        
        print(f"  响应: {response[:100]}...")
        print("\n✅ DeepSeek测试通过!")
        
    except Exception as e:
        print(f"\n❌ DeepSeek测试失败: {e}")


async def main():
    print("开始测试各组件...\n")
    
    await test_kg_only()
    await test_serper_search()
    await test_deepseek()
    
    print("\n" + "=" * 60)
    print("测试完成!")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
