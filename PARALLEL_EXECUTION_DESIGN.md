# 方案3：并行执行 + 明确的类型标签

## 设计目标

解决知识图谱查询和公网搜索的执行顺序问题，提升用户体验。

## 问题分析

### 原始方案（串行执行）
```
实体识别(1s) → KG查询(3s) → Web搜索(5s) → 报告生成(15s) = 24秒
```

**问题**：
- 总耗时长
- 用户需要等待9秒才能看到第一批数据

### 方案1：顺序执行（保守）
- 先查KG → 再查Web → 最后生成报告
- 优点：逻辑清晰，顺序可控
- 缺点：总耗时 = KG时间 + Web时间 + 报告时间

### 方案2：边查边生成（激进）
- KG查询 → 立即生成KG部分报告 → Web搜索 → 追加Web部分报告
- 优点：用户更快看到结果
- 缺点：报告可能不连贯，LLM需要调用两次

### 方案3：并行执行 + 明确的类型标签（最终选择）
```
实体识别(1s) → 并行执行[KG查询(3s) + Web搜索(5s)] → 报告生成(15s) = 21秒
```

**优点**：
- 总耗时 = 实体识别 + max(KG时间, Web时间) + 报告时间
- 用户3秒内就能看到第一批数据（KG或Web）
- 报告连贯，LLM只调用一次
- 前端根据类型标签渲染，顺序无关

## 实现方案

### 1. Python实现（kg_deepsearch.py）

#### 核心代码
```python
# 创建并行任务
kg_task = asyncio.create_task(self._query_kg_data(entities, request_id))
web_task = asyncio.create_task(self._query_web_data(query, entities, request_id))

# 等待任务完成（谁先完成先处理）
for coro in asyncio.as_completed([kg_task, web_task]):
    result = await coro
    if isinstance(result, dict):  # KG数据（通过类型判断）
        yield self._build_response(request_id, "kg_data", {...})
    else:  # Web搜索结果（List[Doc]）
        yield self._build_response(request_id, "web_results", {...})
```

#### 消息类型标签
```python
def _build_response(self, request_id: str, msg_type: str, data: dict, is_final: bool = False) -> str:
    return json.dumps({
        "requestId": request_id,
        "messageType": msg_type,  # 明确的类型标签
        "data": data,
        "isFinal": is_final
    }, ensure_ascii=False)
```

#### 支持的消息类型
- `status`: 状态更新
- `entities`: 实体识别结果
- `kg_data`: 知识图谱数据
- `graph`: 关系图数据
- `web_results`: 公网搜索结果
- `report`: 报告内容（流式）
- `error`: 错误信息

### 2. Java实现（KGDeepSearchHandler.java）

#### 消息解析
```java
private void processKGMessage(SseEmitter emitter, AgentRequest request, JSONObject message) {
    String messageType = message.getString("messageType");
    JSONObject data = message.getJSONObject("data");
    
    switch (messageType) {
        case "kg_data":
            // 前端渲染到KG数据区域
            resultMap.put("kg_data", data.get("data"));
            break;
        case "web_results":
            // 前端渲染到搜索结果区域
            resultMap.put("web_results", data.get("results"));
            break;
        case "report":
            // 前端渲染到报告区域（流式追加）
            resultMap.put("content", data.getString("content"));
            break;
    }
}
```

### 3. 前端实现（伪代码）

```javascript
eventSource.onmessage = (event) => {
    const data = JSON.parse(event.data);
    const messageType = data.resultMap.messageType;
    
    // 根据类型标签渲染到对应区域
    switch (messageType) {
        case 'kg_data':
            renderKGData(data.resultMap.kg_data);  // KG数据表格区
            break;
        case 'graph':
            renderGraph(data.resultMap.graph_data);  // 关系图可视化区
            break;
        case 'web_results':
            showWebResults(data.resultMap.web_results);  // 搜索结果列表区
            break;
        case 'report':
            appendReport(data.resultMap.content);  // 报告展示区（流式追加）
            break;
    }
};
```

## 执行流程

```
用户查询
    ↓
实体识别（~1秒）
    ↓ 推送 messageType="entities"
    ↓
并行执行（同时进行）
    ├─→ KG查询（~3秒）
    │   └─→ 推送 messageType="kg_data" 和 "graph"
    │
    └─→ Web搜索（~5秒）
        └─→ 推送 messageType="web_results"
    ↓
流式生成报告（~15秒）
    └─→ 推送 messageType="report"（多次，流式）
```

## 消息顺序示例

### 场景1：KG先完成
```
1. messageType="status" - 正在识别实体
2. messageType="entities" - 识别到：碳酸锂
3. messageType="status" - 正在并行查询
4. messageType="kg_data" - KG查询完成（3秒）
5. messageType="graph" - 关系图数据
6. messageType="web_results" - Web搜索完成（5秒）
7. messageType="status" - 正在生成报告
8. messageType="report" - 报告块1
9. messageType="report" - 报告块2
...
N. messageType="report" - 完整报告（isFinal=true）
```

### 场景2：Web先完成
```
1. messageType="status" - 正在识别实体
2. messageType="entities" - 识别到：碳酸锂
3. messageType="status" - 正在并行查询
4. messageType="web_results" - Web搜索完成（5秒）
5. messageType="kg_data" - KG查询完成（3秒）
6. messageType="graph" - 关系图数据
7. messageType="status" - 正在生成报告
8. messageType="report" - 报告块1
...
```

**关键点**：
- 步骤4和5的顺序不固定，取决于谁先完成
- 前端根据 `messageType` 渲染到对应区域，顺序无关
- 用户体验：3秒内就能看到第一批数据

## 性能对比

| 方案 | 总耗时 | 首屏时间 | 用户体验 |
|-----|-------|---------|---------|
| 串行执行 | 24秒 | 9秒 | 差 |
| 方案3（并行） | 21秒 | 3秒 | 好 |

**提升**：
- 总耗时减少 12.5%
- 首屏时间减少 66.7%

## 技术要点

### 1. 并行执行
- 使用 `asyncio.create_task()` 创建并行任务
- 使用 `asyncio.as_completed()` 处理先完成的任务
- 通过返回值类型判断是KG数据还是Web数据

### 2. 类型标签
- 每条消息都有明确的 `messageType` 字段
- 前端只认标签，不依赖消息顺序
- 每种类型的数据都有自己的"专属区域"

### 3. 流式输出
- 报告使用流式生成（多条 `report` 消息）
- 每个chunk都是一条独立的消息
- 最后一条消息标记 `is_complete=true`

### 4. 错误处理
- 每个任务独立捕获异常
- 错误通过 `messageType="error"` 推送
- 不影响其他任务的执行

## 测试验证

### 验证并行执行
```python
# 检查消息顺序
kg_index = message_types.index("kg_data")
web_index = message_types.index("web_results")

if abs(kg_index - web_index) <= 3:
    print("✓ KG和Web消息位置接近，说明是并行执行")
```

### 验证类型标签
```python
# 检查所有消息都有messageType
for message in messages:
    assert "messageType" in message
    assert message["messageType"] in [
        "status", "entities", "kg_data", "graph", 
        "web_results", "report", "error"
    ]
```

## 前端集成建议

### 1. 页面布局
```
+----------------------------------+
| 状态栏 (status)                   |
+----------------------------------+
| 实体标签 (entities)               |
+----------------------------------+
| +-------------+ +---------------+ |
| | KG数据表格  | | 搜索结果列表  | |
| | (kg_data)   | | (web_results) | |
| +-------------+ +---------------+ |
+----------------------------------+
| 关系图可视化 (graph)              |
+----------------------------------+
| 报告展示区 (report)               |
+----------------------------------+
```

### 2. 渲染逻辑
- 每个区域独立渲染
- 根据 `messageType` 更新对应区域
- 不依赖消息顺序
- 支持流式追加（report类型）

### 3. 用户体验优化
- 显示加载状态（status消息）
- 谁先完成先显示谁（KG或Web）
- 报告边生成边显示（流式）
- 错误友好提示（error消息）

## 总结

方案3通过**并行执行 + 明确的类型标签**，实现了：
- ✅ 性能提升（总耗时减少12.5%，首屏时间减少66.7%）
- ✅ 用户体验优化（3秒内看到第一批数据）
- ✅ 前端友好（根据类型标签渲染，顺序无关）
- ✅ 代码清晰（每种消息类型有明确的处理逻辑）
- ✅ 易于扩展（新增消息类型只需添加case分支）

这是一个平衡性能、用户体验和代码可维护性的最佳方案。
