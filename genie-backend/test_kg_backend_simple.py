#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
简单测试 Java 后端的 KG Deep Search
"""

import requests
import json

def test_kg_backend():
    """测试 Java 后端"""
    print("=" * 60)
    print("测试 Java 后端 KG Deep Search")
    print("=" * 60)
    
    url = "http://127.0.0.1:8080/api/kg/research"
    
    payload = {
        "requestId": "test_simple_001",
        "query": "碳酸锂投资分析",
        "userId": "test_user"
    }
    
    print(f"\n请求: {url}")
    print(f"参数: {json.dumps(payload, ensure_ascii=False)}\n")
    
    try:
        response = requests.post(
            url,
            json=payload,
            headers={"Content-Type": "application/json"},
            stream=True,
            timeout=120
        )
        
        print(f"状态码: {response.status_code}\n")
        
        if response.status_code != 200:
            print(f"❌ 失败: {response.text}")
            return
        
        print("📡 接收响应:\n")
        
        line_count = 0
        chart_data_found = False
        
        for line in response.iter_lines(decode_unicode=True):
            if not line or line.startswith(':'):
                continue
            
            line_count += 1
            
            # 打印原始行（前200字符）
            print(f"[{line_count}] {line[:200]}")
            
            # 检查是否包含 chart_data
            if 'chart_data' in line:
                chart_data_found = True
                print("    ✅ 发现 chart_data!")
        
        print(f"\n总共接收 {line_count} 行")
        
        if chart_data_found:
            print("✅ chart_data 消息已接收")
        else:
            print("⚠️  未发现 chart_data 消息")
        
    except Exception as e:
        print(f"❌ 错误: {e}")


if __name__ == "__main__":
    test_kg_backend()
