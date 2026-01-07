@echo off
REM 测试 Java 后端的知识图谱 API
REM 需要先启动 Java 后端（端口 8080）

echo ============================================================
echo 测试 Java 后端 KG Research API
echo ============================================================

echo.
echo 发送请求到 http://127.0.0.1:8080/api/kg/research
echo.

curl -X POST "http://127.0.0.1:8080/api/kg/research" ^
  -H "Content-Type: application/json" ^
  -H "Accept: text/event-stream" ^
  -d "{\"requestId\":\"test-java-001\",\"query\":\"分析碳酸锂的供需趋势\"}" ^
  --no-buffer

echo.
echo ============================================================
echo 测试完成
echo ============================================================
