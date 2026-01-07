#!/bin/bash

# 测试知识图谱后端接口

BASE_URL="http://localhost:8080"

echo "=========================================="
echo "测试 1: 知识图谱深度研究接口"
echo "=========================================="

curl -X POST "${BASE_URL}/api/kg/research" \
  -H "Content-Type: application/json" \
  -d '{
    "requestId": "test-kg-research-001",
    "query": "分析碳酸锂的供需趋势和投资价值"
  }'

echo ""
echo ""
echo "=========================================="
echo "测试完成"
echo "=========================================="
