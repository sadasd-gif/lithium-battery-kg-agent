# 知识图谱 Java 后端实现说明

## 概述

第三阶段完成了Java后端的知识图谱集成，包括工具类、流式响应处理器、Controller端点和配置。

## 新增文件

### 1. KnowledgeGraphTool.java
**路径**: `src/main/java/com/jd/genie/agent/tool/kg/KnowledgeGraphTool.java`

**功能**:
- 实现 `BaseTool` 接口
- 提供知识图谱查询能力
- 支持5种查询类型：
  - `supply_chain` - 供应链查询
  - `producers` - 生产商查询
  - `consumers` - 消费商查询
  - `supply_demand` - 供需分析
  - `graph` - 关系图数据

**参数**:
- `query_type` (必填): 查询类型
- `chemical_name` (必填): 化学品名称
- `year` (可选): 年份

**调用示例**:
```json
{
  "query_type": "supply_chain",
  "chemical_name": "碳酸锂",
  "year": 2024
}
```

### 2. KGDeepSearchHandler.java
**路径**: `src/main/java/com/jd/genie/handler/KGDeepSearchHandler.java`

**功能**:
- 继承 `BaseAgentResponseHandler`
- 处理知识图谱深度研究的流式响应
- 支持多种消息类型：
  - `status` - 状态更新
  - `entities` - 实体识别结果
  - `kg_data` - 知识图谱数据
  - `graph` - 关系图数据
  - `web_results` - 搜索结果
  - `report` - 报告内容（流式）
  - `error` - 错误信息
  - `complete` - 完成标记

**特点**:
- 异步处理
- SSE流式推送
- 自动错误处理
- 超时控制（300秒）
- **方案3实现**：并行执行 + 明确的类型标签
  - KG查询和Web搜索并行执行
  - 谁先完成就先推送
  - 每条消息都有明确的 `messageType` 标签
  - 前端根据类型渲染到对应区域，顺序无关

## 修改文件

### 1. GenieController.java
**新增端点**: `POST /api/kg/research`

**功能**: 知识图谱深度研究接口

**请求示例**:
```json
{
  "requestId": "req-001",
  "query": "分析碳酸锂的供需趋势和投资价值"
}
```

**响应**: SSE流式响应

**修改内容**:
- 注入 `KGDeepSearchHandler`
- 添加 `/api/kg/research` 端点
- 注册 `KnowledgeGraphTool` 到工具列表

### 2. GenieConfig.java
**新增配置**:
- `kgServiceUrl` - 知识图谱服务URL（默认: http://127.0.0.1:1601）
- `kgServiceTimeout` - 服务超时时间（默认: 30000ms）

### 3. application.yml
**新增配置**:
```yaml
autobots:
  autoagent:
    kg_service_url: "http://127.0.0.1:1601"
    kg_service_timeout: 30000
```

## 工具注册

在 `buildToolCollection` 方法中，知识图谱工具通过配置启用：

```yaml
autobots:
  autoagent:
    tool_list: 
      default: "search,code,report,knowledge_graph"
```

## 测试

### 1. 测试Python端点（推荐先测试）

**方式1：使用测试脚本（推荐）**
```bash
cd ../genie-tool
python test_kg_deepsearch.py
```

**测试脚本输出示例**：
```
[状态] 正在识别查询中的化学品实体...
[实体] 识别到: 碳酸锂
[状态] 正在并行查询知识图谱和公网搜索...
[KG数据] 查询完成，包含 1 个实体的数据
  - 碳酸锂: 供应链、生产商、供需数据已获取
[关系图] 碳酸锂 - 15 个节点, 20 条边
[Web搜索] 获取 10 条结果
  1. 碳酸锂价格走势分析...
[状态] 正在生成分析报告...
[报告块] # 碳酸锂产业链分析报告...
[报告] 完整报告已生成（共 5000 字符）
[完成] 研究流程结束

并行执行验证：
  ✓ KG和Web消息位置接近，说明是并行执行
  ✓ KG先完成，Web后完成
```

**方式2：使用curl**
```bash
curl -X POST "http://localhost:1601/v1/kg_deepsearch" \
  -H "Content-Type: application/json" \
  -d '{
    "request_id": "test-001",
    "query": "分析碳酸锂的供需趋势和投资价值",
    "search_engines": ["bing"],
    "stream": true
  }'
```

### 2. 测试Java端点

**启动服务**:
```bash
cd genie-backend
./start.sh
```

**测试脚本**:

Linux/Mac:
```bash
./test_kg_backend.sh
```

Windows:
```cmd
test_kg_backend.bat
```

**手动测试**:
```bash
curl -X POST "http://localhost:8080/api/kg/research" \
  -H "Content-Type: application/json" \
  -d '{
    "requestId": "test-002",
    "query": "分析碳酸锂的供需趋势和投资价值"
  }'
```

### 3. 验证点

- [ ] Python服务正常启动（端口1601）
- [ ] Neo4j数据已导入（65条记录）
- [ ] 实体识别正常（识别到"碳酸锂"）
- [ ] KG查询正常（返回供应链、生产商等数据）
- [ ] Web搜索正常（返回搜索结果）
- [ ] **并行执行正常**（KG和Web消息位置接近，谁先完成先推送）
- [ ] 报告生成正常（流式输出）
- [ ] Java端点正常（SSE流式响应）
- [ ] **消息类型标签正确**（status/entities/kg_data/graph/web_results/report）
- [ ] **前端可以根据messageType渲染到对应区域**

## 工作流程

1. **用户请求** → Controller接收请求
2. **异步处理** → 创建SseEmitter，启动异步任务
3. **调用Python** → KGDeepSearchHandler调用Python `/v1/kg_deepsearch` 接口
4. **流式解析** → 解析Python返回的SSE流
5. **消息转换** → 将Python消息转换为前端格式
6. **推送前端** → 通过SseEmitter推送到前端

## 消息格式（方案3：明确的类型标签）

### Python → Java
```json
{
  "requestId": "req-001",
  "messageType": "status|entities|kg_data|graph|web_results|report|error",
  "data": {
    // 具体数据，根据messageType不同而不同
  },
  "isFinal": false
}
```

**消息类型说明**：

| messageType | data字段内容 | 前端渲染位置 |
|------------|------------|------------|
| `status` | `{"step": "...", "message": "..."}` | 状态栏 |
| `entities` | `{"entities": [...], "message": "..."}` | 实体标签区 |
| `kg_data` | `{"data": {...}, "message": "..."}` | KG数据表格区 |
| `graph` | `{"entity": "...", "graph": {...}}` | 关系图可视化区 |
| `web_results` | `{"results": [...], "count": 10, "message": "..."}` | 搜索结果列表区 |
| `report` | `{"content": "...", "is_chunk": true/false, "is_complete": true/false}` | 报告展示区 |
| `error` | `{"message": "..."}` | 错误提示区 |

### Java → 前端
```json
{
  "reqId": "request-id",
  "responseType": "text",
  "status": "running|success",
  "finished": false,
  "response": "...",
  "resultMap": {
    "messageType": "status|entities|kg_data|graph|web_results|report|error",
    // 根据messageType包含不同的字段
    "step": "...",           // status类型
    "entities": [...],       // entities类型
    "kg_data": {...},        // kg_data类型
    "entity": "...",         // graph类型
    "graph_data": {...},     // graph类型
    "web_results": [...],    // web_results类型
    "content": "...",        // report类型
    "is_chunk": true,        // report类型
    "error": "..."           // error类型
  }
}
```

**关键点**：
- 每条消息都有明确的 `messageType` 标签
- 前端根据 `messageType` 渲染到对应区域
- 即使消息顺序颠倒（KG和Web），前端也不会混乱
- 支持流式报告（多条 `report` 消息）

## 错误处理

1. **连接失败** - 返回友好错误信息
2. **超时** - 自动超时（300秒）
3. **解析错误** - 记录日志，跳过错误消息
4. **服务异常** - 发送error消息到前端

## 配置说明

### 必需配置
- `kg_service_url` - Python服务地址

### 可选配置
- `kg_service_timeout` - 超时时间
- `tool_list` - 启用的工具列表

## 依赖关系

```
GenieController
    ↓
KGDeepSearchHandler
    ↓
Python genie-tool (/v1/kg_deepsearch)
    ↓
Neo4j + Web Search
```

## 注意事项

1. **Python服务必须先启动** - 确保 genie-tool 服务运行在 1601 端口
2. **Neo4j必须可用** - 确保知识图谱数据已导入
3. **超时设置** - 深度研究可能需要较长时间，已设置300秒超时
4. **日志监控** - 关注日志中的错误信息

## 下一步

完成第四阶段：前端开发
- 创建关系图组件
- 创建研究结果展示组件
- 集成到ChatView
- API服务封装
