#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""测试知识图谱数据更新功能"""

import asyncio
import sys
sys.path.insert(0, '.')

from genie_tool.tool.kg_updater import KGUpdater


async def test_update():
    """测试更新单个化学品"""
    print("=" * 50)
    print("测试知识图谱数据更新")
    print("=" * 50)
    
    updater = KGUpdater()
    
    # 只更新碳酸锂
    updater.CHEMICALS_TO_UPDATE = ["碳酸锂"]
    updater.COMPANIES_TO_UPDATE = []  # 不更新公司
    
    print("\n正在从联网搜索获取碳酸锂最新数据...")
    results = await updater.update_all()
    
    print("\n更新结果:")
    print(f"  更新时间: {results['updated_at']}")
    
    if results['chemicals']:
        for chem, data in results['chemicals'].items():
            print(f"\n  {chem}:")
            print(f"    价格: {data.get('price')} 万元/吨")
            print(f"    趋势: {data.get('price_trend')}")
            print(f"    供给: {data.get('supply')} 万吨")
            print(f"    需求: {data.get('demand')} 万吨")
            print(f"    市场状态: {data.get('market_status')}")
    
    if results['errors']:
        print(f"\n  错误: {results['errors']}")
    
    print("\n✅ 测试完成！")


if __name__ == "__main__":
    asyncio.run(test_update())
