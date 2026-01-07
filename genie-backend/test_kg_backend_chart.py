#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
测试 Java 后端是否正确处理 chart_data 消息类型
"""

import requests
import json
import time

def test_kg_backend_chart_data():
    """测试 Java 后端的 KG Deep Search（验证 chart_data 处理）"""
    print("=" * 60)
    print("测试 Java 后端 KG Deep Search - chart_data 消息处理")
    print("=" * 60)
    
    url = "http://127.0.0.1:8080/api/kg/research"
    
    payload = {
        "requestId": "test_chart_001",
        "query": "碳酸锂投资分析",
        "userId": "test_user"
    }
    
    print(f"\n请求 URL: {url}")
    print(f"请求参数: {json.dumps(payload, ensure_ascii=False, indent=2)}")
    print("-" * 60)
    
    try:
        response = requests.post(
            url,
            json=payload,
            headers={"Content-Type": "application/json"},
            stream=True,
            timeout=120
        )
        
        if response.status_code != 200:
            print(f"❌ 请求失败: HTTP {response.status_code}")
            print(response.text)
            return
        
        print("\n📡 接收流式响应:\n")
        
        message_count = 0
        chart_data_received = False
        
        for line in response.iter_lines():
            if not line:
                continue
            
            line_str = line.decode('utf-8')
            
            # 跳过 SSE 注释
            if line_str.startswith(':'):
                continue
            
            # 解析 SSE 数据
            if line_str.startswith('data: '):
                data_str = line_str[6:]
                
                try:
                    data = json.loads(data_str)
                    message_count += 1
                    
                    message_type = data.get('resultMap', {}).get('messageType', 'unknown')
                    
                    # 打印消息类型
                    if message_type == 'status':
                        msg = data.get('resultMap', {}).get('message', '')
                        print(f"📍 [{message_count}] 状态: {msg}")
                    
                    elif message_type == 'entities':
                        entities = data.get('resultMap', {}).get('entities', [])
                        print(f"🔍 [{message_count}] 实体: {entities}")
                    
                    elif message_type == 'kg_data':
                        print(f"📊 [{message_count}] 知识图谱数据已接收")
                    
                    elif message_type == 'graph':
                        entity = data.get('resultMap', {}).get('entity', '')
                        print(f"🕸️  [{message_count}] 关系图: {entity}")
                    
                    elif message_type == 'web_results':
                        count = data.get('resultMap', {}).get('count', 0)
                        print(f"🌐 [{message_count}] 联网搜索: {count} 条结果")
                    
                    elif message_type == 'chart_data':
                        chart_data_received = True
                        chart_data = data.get('resultMap', {}).get('chart_data', {})
                        print(f"📈 [{message_count}] 图表数据已接收:")
                        print(f"   - price_data: {len(chart_data.get('price_data', {}))} 项")
                        print(f"   - capacity_data: {len(chart_data.get('capacity_data', []))} 项")
                        print(f"   - supply_demand: {len(chart_data.get('supply_demand', {}))} 项")
                        print(f"   - market_share: {len(chart_data.get('market_share', []))} 项")
                        print(f"   - source: {chart_data.get('source', 'N/A')}")
                    
                    elif message_type == 'report':
                        is_complete = data.get('resultMap', {}).get('is_complete', False)
                        if is_complete:
                            content = data.get('resultMap', {}).get('content', '')
                            print(f"📝 [{message_count}] 报告生成完成 (长度: {len(content)} 字符)")
                    
                    elif message_type == 'error':
                        error = data.get('resultMap', {}).get('error', '')
                        print(f"❌ [{message_count}] 错误: {error}")
                    
                    elif message_type == 'complete':
                        print(f"✅ [{message_count}] 完成")
                    
                except json.JSONDecodeError:
                    pass
        
        print("\n" + "=" * 60)
        print(f"✅ 测试完成！共接收 {message_count} 条消息")
        
        if chart_data_received:
            print("✅ chart_data 消息已正确接收和处理")
        else:
            print("⚠️  未接收到 chart_data 消息")
        
        print("=" * 60)
        
    except requests.exceptions.Timeout:
        print("❌ 请求超时")
    except requests.exceptions.ConnectionError:
        print("❌ 连接失败，请确保 Java 后端服务已启动 (端口 8080)")
    except Exception as e:
        print(f"❌ 测试失败: {e}")


if __name__ == "__main__":
    # 等待服务启动
    print("等待 Java 后端服务启动...")
    time.sleep(2)
    
    test_kg_backend_chart_data()
