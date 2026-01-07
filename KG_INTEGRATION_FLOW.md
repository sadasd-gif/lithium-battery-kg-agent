# 知识图谱集成调用流程说明

## 问题修复总结

### 修复的问题

1. **Python端点路径修正**
   - 原问题: Java调用 `/v1/kg_deepsearch`，但Python定义的是 `/kg_deepsearch`
   - 修复: 保持Java调用 `/v1/kg_deepsearch`，Python路由已在 `server.py` 中配置了 `/v1` 前缀

2. **请求参数格式对齐**
   - 原问题: Java只发送 `query` 和 `request_id`
   - 修复: 添加 `search_engines` 和 `stream` 参数，匹配Python的 `KGDeepSearchRequest`

3. **响应格式统一为SSE**
   - 原问题: Python返回 `StreamingResponse`，Java期望SSE格式
   - 修复: Python改用 `EventSourceResponse` + `ServerSentEvent`，与其他工具保持一致

4. **响应JSON格式调整**
   - 原问题: Python返回的JSON带换行符
   - 修复: 移除换行符，由SSE层统一处理

## 完整调用流程

### 执行策略：并行执行 + 明确的类型标签（方案3）

**核心优化：并行执行 + 类型标签 + 流式输出**

```
实体识别（快速，~1秒）
    ↓
并行执行（同时进行，谁先完成先推送）：
    ├─→ 知识图谱查询（Neo4j，~2-3秒）
    │   ├─ 供应链查询
    │   ├─ 生产商查询
    │   ├─ 消费商查询
    │   ├─ 供需分析
    │   └─ 关系图数据
    │   └─→ 推送 messageType="kg_data" 和 "graph"
    │
    └─→ 公网搜索（Bing/SerpAPI，~3-5秒）
        ├─ 生成搜索查询
        ├─ 并行搜索多个查询
        └─ 去重合并结果
        └─→ 推送 messageType="web_results"
    ↓
流式生成报告（LLM，~10-20秒）
    └─→ 推送 messageType="report"（多次，流式）
```

**时间对比**：
- 串行方式：实体识别(1s) + KG查询(3s) + Web搜索(5s) + 报告生成(15s) = **24秒**
- 并行方式：实体识别(1s) + max(KG查询(3s), Web搜索(5s)) + 报告生成(15s) = **21秒**
- 用户感知：并行方式下，3秒就能看到第一批数据（KG或Web），体验更好

**消息类型标签**：

| messageType | 说明 | 前端渲染位置 | 示例数据 |
|------------|------|------------|---------|
| `status` | 状态更新 | 状态栏 | `{"step": "entity_extraction", "message": "正在识别实体..."}` |
| `entities` | 实体识别结果 | 实体标签区 | `{"entities": ["碳酸锂"], "message": "识别到化学品: 碳酸锂"}` |
| `kg_data` | 知识图谱数据 | KG数据表格区 | `{"data": {...}, "message": "知识图谱查询完成"}` |
| `graph` | 关系图数据 | 关系图可视化区 | `{"entity": "碳酸锂", "graph": {"nodes": [...], "edges": [...]}}` |
| `web_results` | 公网搜索结果 | 搜索结果列表区 | `{"results": [...], "count": 10, "message": "公网搜索完成"}` |
| `report` | 报告内容（流式） | 报告展示区 | `{"content": "...", "is_chunk": true}` |
| `error` | 错误信息 | 错误提示区 | `{"message": "查询失败: ..."}` |

**前端处理逻辑**：
- 前端只认 `messageType` 标签，根据类型渲染到对应区域
- 即使 `kg_data` 和 `web_results` 的推送顺序颠倒，也不会混乱
- 每种类型的数据都有自己的"专属区域"

### 1. 前端/用户发起请求

```http
POST http://localhost:8080/api/kg/research
Content-Type: application/json

{
  "requestId": "req-001",
  "query": "分析碳酸锂的供需趋势和投资价值"
}
```

### 2. Java Controller 接收请求

**文件**: `GenieController.java`

```java
@PostMapping("/api/kg/research")
public SseEmitter kgResearch(@RequestBody AgentRequest request) {
    // 1. 创建 SseEmitter (超时1小时)
    SseEmitter emitter = new SseEmitter(60 * 60 * 1000L);
    
    // 2. 启动心跳 (每10秒)
    ScheduledFuture<?> heartbeatFuture = startHeartbeat(emitter, request.getRequestId());
    
    // 3. 注册SSE监听器 (完成、超时、错误)
    registerSSEMonitor(emitter, request.getRequestId(), heartbeatFuture);
    
    // 4. 异步执行
    ThreadUtil.execute(() -> {
        kgDeepSearchHandler.handleKGDeepSearch(emitter, request, request.getQuery());
    });
    
    return emitter;
}
```

**关键点**:
- 使用 `SseEmitter` 实现流式响应
- 异步执行，不阻塞主线程
- 心跳机制保持连接活跃
- 超时和错误处理

### 3. Java Handler 调用Python服务

**文件**: `KGDeepSearchHandler.java`

```java
public void handleKGDeepSearch(SseEmitter emitter, AgentRequest request, String query) {
    String url = kgServiceUrl + "/v1/kg_deepsearch";
    
    // 构建请求参数
    Map<String, Object> params = new HashMap<>();
    params.put("query", query);
    params.put("request_id", request.getRequestId());
    params.put("search_engines", Arrays.asList("bing"));
    params.put("stream", true);
    
    // 调用流式API
    callKGDeepSearchStream(emitter, request, url, params);
}
```

**HTTP请求**:
```http
POST http://localhost:1601/v1/kg_deepsearch
Content-Type: application/json

{
  "query": "分析碳酸锂的供需趋势和投资价值",
  "request_id": "req-001",
  "search_engines": ["bing"],
  "stream": true
}
```

### 4. Python FastAPI 接收请求

**文件**: `genie_tool/api/tool.py`

```python
@router.post("/kg_deepsearch")
async def kg_deepsearch(body: KGDeepSearchRequest):
    kg_search = KGDeepSearch(engines=body.search_engines)
    
    async def _stream():
        async for chunk in kg_search.run(
            query=body.query,
            request_id=body.request_id,
            stream=body.stream
        ):
            # 转换为SSE格式
            yield ServerSentEvent(data=chunk)
        yield ServerSentEvent(data="[DONE]")
    
    return EventSourceResponse(
        _stream(),
        ping_message_factory=lambda: ServerSentEvent(data="heartbeat"),
        ping=15
    )
```

**关键点**:
- 使用 `EventSourceResponse` 返回SSE流
- 每15秒发送心跳
- 结束时发送 `[DONE]` 标记

### 5. Python KGDeepSearch 执行研究

**文件**: `genie_tool/tool/kg_deepsearch.py`

执行步骤：

#### Step 1: 实体识别
```python
yield self._build_response(request_id, "status", {
    "step": "entity_extraction",
    "message": "正在识别查询中的化学品实体..."
})

entities = await self.extract_entities(query)

yield self._build_response(request_id, "entities", {
    "entities": entities,
    "message": f"识别到化学品: {', '.join(entities)}"
})
```

**SSE输出**:
```
data: {"requestId":"req-001","messageType":"status","data":{"step":"entity_extraction","message":"正在识别查询中的化学品实体..."},"isFinal":false}

data: {"requestId":"req-001","messageType":"entities","data":{"entities":["碳酸锂"],"message":"识别到化学品: 碳酸锂"},"isFinal":false}
```

#### Step 2: 并行查询（KG + Web同时进行，谁先完成先推送）

**并行任务创建**：
```python
# 创建并行任务
kg_task = asyncio.create_task(self._query_kg_data(entities, request_id))
web_task = asyncio.create_task(self._query_web_data(query, entities, request_id))

# 等待任务完成（谁先完成先处理）
for coro in asyncio.as_completed([kg_task, web_task]):
    result = await coro
    if isinstance(result, dict):  # KG数据（通过类型判断）
        yield self._build_response(request_id, "kg_data", {...})
        # 推送关系图数据
        for entity, data in kg_data.items():
            if "graph_data" in data:
                yield self._build_response(request_id, "graph", {...})
    else:  # Web搜索结果（List[Doc]）
        yield self._build_response(request_id, "web_results", {...})
```

**知识图谱查询**（异步任务1）：
```python
async def _query_kg_data(self, entities, request_id):
    kg_data = {}
    for entity in entities:
        kg_data[entity] = {
            "supply_chain": self.kg_tool.query_supply_chain(entity),
            "producers": self.kg_tool.query_producers(entity),
            "consumers": self.kg_tool.query_consumers(entity),
            "supply_demand": self.kg_tool.analyze_supply_demand(entity),
            "graph_data": self.kg_tool.get_graph_data(entity)
        }
    return kg_data
```

**公网搜索**（异步任务2）：
```python
async def _query_web_data(self, query, entities, request_id):
    # 生成搜索查询
    search_queries = await self.generate_search_queries(query, entities)
    # 并行搜索
    web_results = await self._search_web(search_queries, request_id)
    return web_results
```

**SSE输出**（动态顺序，取决于谁先完成）：

场景1：KG先完成
```
data: {"requestId":"req-001","messageType":"kg_data","data":{"data":{...},"message":"知识图谱查询完成"},"isFinal":false}

data: {"requestId":"req-001","messageType":"graph","data":{"entity":"碳酸锂","graph":{...}},"isFinal":false}

data: {"requestId":"req-001","messageType":"web_results","data":{"results":[...],"count":10,"message":"公网搜索完成"},"isFinal":false}
```

场景2：Web先完成
```
data: {"requestId":"req-001","messageType":"web_results","data":{"results":[...],"count":10,"message":"公网搜索完成"},"isFinal":false}

data: {"requestId":"req-001","messageType":"kg_data","data":{"data":{...},"message":"知识图谱查询完成"},"isFinal":false}

data: {"requestId":"req-001","messageType":"graph","data":{"entity":"碳酸锂","graph":{...}},"isFinal":false}
```

**关键点**：
- 使用 `asyncio.create_task()` 创建并行任务
- 使用 `asyncio.as_completed()` 处理先完成的任务
- 通过返回值类型判断是KG数据还是Web数据
- 每条消息都有明确的 `messageType` 标签
- 前端根据 `messageType` 渲染到对应区域，顺序无关

#### Step 3: 流式生成报告（基于已获取的KG+Web数据）
```python
yield self._build_response(request_id, "status", {
    "step": "report_generation",
    "message": "正在生成分析报告..."
})

# 流式生成报告（每个chunk都是一条report消息）
report_content = ""
async for chunk in self.generate_report(query, kg_data, web_results):
    report_content += chunk
    yield self._build_response(request_id, "report", {
        "content": chunk,
        "is_chunk": True
    })

# 发送完整报告（最后一条report消息）
yield self._build_response(request_id, "report", {
    "content": report_content,
    "is_chunk": False,
    "is_complete": True
}, is_final=True)
```

**SSE输出**：
```
data: {"requestId":"req-001","messageType":"status","data":{"step":"report_generation","message":"正在生成分析报告..."},"isFinal":false}

data: {"requestId":"req-001","messageType":"report","data":{"content":"# 碳酸锂产业链分析报告\n\n","is_chunk":true},"isFinal":false}

data: {"requestId":"req-001","messageType":"report","data":{"content":"## 1. 产业链定位\n\n碳酸锂是...","is_chunk":true},"isFinal":false}

data: {"requestId":"req-001","messageType":"report","data":{"content":"## 2. 供需分析\n\n根据知识图谱数据...","is_chunk":true},"isFinal":false}

...

data: {"requestId":"req-001","messageType":"report","data":{"content":"<完整报告内容>","is_chunk":false,"is_complete":true},"isFinal":true}

data: [DONE]
```

### 6. Java Handler 解析响应

**文件**: `KGDeepSearchHandler.java`

```java
while ((line = reader.readLine()) != null) {
    if (line.startsWith("data: ")) {
        String data = line.substring(6);
        
        if (data.equals("[DONE]")) {
            break;
        }
        
        if (data.startsWith("heartbeat")) {
            continue;
        }
        
        // 解析JSON消息
        JSONObject message = JSON.parseObject(data);
        processKGMessage(emitter, request, message);
    }
}
```

**消息处理（方案3：明确的类型标签）**:
```java
private void processKGMessage(SseEmitter emitter, AgentRequest request, JSONObject message) {
    String messageType = message.getString("messageType");
    JSONObject data = message.getJSONObject("data");
    
    GptProcessResult result = new GptProcessResult();
    result.setReqId(request.getRequestId());
    result.setResponseType(ResponseTypeEnum.text.name());
    result.setStatus(RUNNING);
    
    Map<String, Object> resultMap = new HashMap<>();
    resultMap.put("messageType", messageType);
    
    switch (messageType) {
        case "status":
            // 状态更新 → 前端状态栏
            result.setResponse(data.getString("message"));
            resultMap.put("step", data.getString("step"));
            break;
            
        case "entities":
            // 实体识别结果 → 前端实体标签区
            result.setResponse(data.getString("message"));
            resultMap.put("entities", data.get("entities"));
            break;
            
        case "kg_data":
            // 知识图谱数据 → 前端KG数据表格区
            result.setResponse("知识图谱查询完成");
            resultMap.put("kg_data", data.get("data"));
            break;
            
        case "graph":
            // 关系图数据 → 前端关系图可视化区
            result.setResponse("关系图数据已生成");
            resultMap.put("entity", data.getString("entity"));
            resultMap.put("graph_data", data.get("graph"));
            break;
            
        case "web_results":
            // 公网搜索结果 → 前端搜索结果列表区
            result.setResponse("公网搜索完成");
            resultMap.put("web_results", data.get("results"));
            resultMap.put("count", data.getInteger("count"));
            break;
            
        case "report":
            // 报告内容 → 前端报告展示区（流式追加）
            String content = data.getString("content");
            Boolean isChunk = data.getBoolean("is_chunk");
            Boolean isComplete = data.getBoolean("is_complete");
            
            result.setResponse(content);
            result.setResponseAll(content);
            resultMap.put("content", content);
            resultMap.put("is_chunk", isChunk);
            
            // 如果是最后一条报告消息，标记为完成
            if (Boolean.TRUE.equals(isComplete)) {
                result.setStatus(SUCCESS);
                result.setFinished(true);
            }
            break;
            
        case "error":
            // 错误信息 → 前端错误提示区
            result.setResponse("错误：" + data.getString("message"));
            result.setStatus(SUCCESS);
            result.setFinished(true);
            break;
    }
    
    result.setResultMap(resultMap);
    emitter.send(JSON.toJSONString(result));
}
```

**关键点**：
- 每条消息都有明确的 `messageType` 标签
- Java从 `data` 字段中提取具体数据
- 前端根据 `messageType` 渲染到对应区域
- 即使消息顺序颠倒（KG和Web），前端也不会混乱

### 7. 前端接收SSE流（方案3：根据类型标签渲染）

前端通过EventSource接收流式响应：

```javascript
const eventSource = new EventSource('/api/kg/research');

eventSource.onmessage = (event) => {
    const data = JSON.parse(event.data);
    const messageType = data.resultMap.messageType;
    
    // 根据类型标签渲染到对应区域
    switch (messageType) {
        case 'status':
            // 渲染到状态栏
            updateStatus(data.resultMap.message);
            break;
            
        case 'entities':
            // 渲染到实体标签区
            showEntities(data.resultMap.entities);
            break;
            
        case 'kg_data':
            // 渲染到KG数据表格区
            renderKGData(data.resultMap.kg_data);
            break;
            
        case 'graph':
            // 渲染到关系图可视化区（ECharts）
            renderGraph(data.resultMap.entity, data.resultMap.graph_data);
            break;
            
        case 'web_results':
            // 渲染到搜索结果列表区
            showWebResults(data.resultMap.web_results);
            break;
            
        case 'report':
            // 渲染到报告展示区（流式追加）
            if (data.resultMap.is_chunk) {
                appendReport(data.resultMap.content);
            } else if (data.resultMap.is_complete) {
                finalizeReport(data.resultMap.content);
            }
            break;
            
        case 'error':
            // 渲染到错误提示区
            showError(data.resultMap.error);
            break;
    }
};
```

**关键优势**：
- 每种类型的数据都有自己的"专属区域"
- 即使 `kg_data` 和 `web_results` 的推送顺序颠倒，也不会混乱
- 前端只认 `messageType` 标签，不依赖消息顺序
- 用户体验更好：谁先完成就先看到谁的数据

## 数据流图（优化后）

```
用户请求
    ↓
Java Controller (GenieController)
    ↓ [创建SseEmitter, 启动心跳]
Java Handler (KGDeepSearchHandler)
    ↓ [HTTP POST /v1/kg_deepsearch]
Python FastAPI (tool.py)
    ↓ [EventSourceResponse]
Python KGDeepSearch (kg_deepsearch.py)
    ↓
    ├─→ Step 1: 实体识别 (LLM/关键词，~1秒)
    │   └─→ SSE: {"messageType":"entities",...}
    │
    ├─→ Step 2: 并行查询（同时进行）
    │   ├─→ 任务1: 知识图谱查询 (Neo4j，~3秒)
    │   │   ├─→ 供应链查询
    │   │   ├─→ 生产商查询
    │   │   ├─→ 消费商查询
    │   │   ├─→ 供需分析
    │   │   └─→ 关系图数据
    │   │   └─→ SSE: {"messageType":"kg_data",...}
    │   │       SSE: {"messageType":"graph",...}
    │   │
    │   └─→ 任务2: 公网搜索 (Bing/SerpAPI，~5秒)
    │       ├─→ 生成搜索查询
    │       ├─→ 并行搜索多个查询
    │       └─→ 去重合并
    │       └─→ SSE: {"messageType":"web_results",...}
    │
    │   注：谁先完成就先推送谁的数据
    │
    └─→ Step 3: 流式生成报告 (LLM，~15秒)
        └─→ SSE: {"messageType":"report","content":"..."}
            SSE: {"messageType":"report","content":"..."}
            ...
            SSE: [DONE]
    ↓
Java Handler 解析SSE流
    ↓ [转换为GptProcessResult]
Java Controller 推送到前端
    ↓ [SseEmitter.send()]
前端接收并渲染
```

**关键优化点**：
1. ✅ **并行执行** - KG和Web同时查询，节省时间
2. ✅ **动态推送** - 谁先完成就先推送，用户更快看到数据
3. ✅ **流式报告** - 报告边生成边推送，不用等全部完成
4. ✅ **用户体验** - 3秒内就能看到第一批数据（KG或Web）

## 关键配置

### application.yml
```yaml
autobots:
  autoagent:
    kg_service_url: "http://127.0.0.1:1601"
    kg_service_timeout: 30000
```

### .env (Python)
```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=lithium_battery_kg_2024

ENTITY_EXTRACT_MODEL=gpt-4o-mini
QUERY_GEN_MODEL=gpt-4o-mini
REPORT_MODEL=gpt-4o-mini

USE_SEARCH_ENGINE=bing
```

## 测试命令

### 测试Python端点
```bash
curl -X POST "http://localhost:1601/v1/kg_deepsearch" \
  -H "Content-Type: application/json" \
  -d '{
    "request_id": "test-001",
    "query": "分析碳酸锂的供需趋势",
    "search_engines": ["bing"],
    "stream": true
  }'
```

### 测试Java端点
```bash
curl -X POST "http://localhost:8080/api/kg/research" \
  -H "Content-Type: application/json" \
  -d '{
    "requestId": "test-002",
    "query": "分析碳酸锂的供需趋势和投资价值"
  }'
```

## 注意事项

1. **服务启动顺序**
   - 先启动 Neo4j (docker-compose up -d neo4j)
   - 再启动 Python genie-tool (python server.py)
   - 最后启动 Java genie-backend (./start.sh)

2. **端口配置**
   - Neo4j: 7474 (HTTP), 7687 (Bolt)
   - Python: 1601
   - Java: 8080

3. **超时设置**
   - Java SSE超时: 1小时
   - Python连接超时: 60秒
   - Python读取超时: 300秒

4. **日志监控**
   - Java: 查看 `{requestId}` 相关日志
   - Python: 查看 `genie_tool/logs/` 目录

5. **错误处理**
   - 连接失败: 检查Python服务是否启动
   - 实体未找到: 检查Neo4j数据是否导入
   - 超时: 增加timeout配置

## 与现有工具的对比

### DeepSearchTool (参考实现)
- 请求格式: `DeepSearchRequest` (包含 request_id, query, stream等)
- 响应格式: SSE (`data: {...}`)
- 心跳: 每15秒
- 结束标记: `[DONE]`

### KGDeepSearchHandler (新实现)
- 请求格式: `KGDeepSearchRequest` (包含 request_id, query, search_engines, stream)
- 响应格式: SSE (`data: {...}`)
- 心跳: 每15秒
- 结束标记: `[DONE]`
- **完全对齐现有实现**

## 下一步

完成第四阶段：前端开发
- 创建关系图组件 (ECharts Graph)
- 创建研究结果展示组件 (Tabs布局)
- 集成到ChatView
- API服务封装
