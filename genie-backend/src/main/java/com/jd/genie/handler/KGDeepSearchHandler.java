package com.jd.genie.handler;

import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.JSONObject;
import com.jd.genie.agent.enums.ResponseTypeEnum;
import com.jd.genie.model.req.AgentRequest;
import com.jd.genie.model.response.GptProcessResult;
import lombok.extern.slf4j.Slf4j;
import okhttp3.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.TimeUnit;

import static com.jd.genie.model.constant.Constants.RUNNING;
import static com.jd.genie.model.constant.Constants.SUCCESS;

/**
 * 知识图谱深度研究处理器
 * 处理 KG + Web 融合搜索的流式响应
 */
@Slf4j
@Component
public class KGDeepSearchHandler extends BaseAgentResponseHandler {

    @Value("${autobots.autoagent.kg_service_url:http://127.0.0.1:1601}")
    private String kgServiceUrl;

    /**
     * 执行知识图谱深度研究
     * 
     * @param emitter SSE发射器
     * @param request 请求参数
     * @param query 查询内容
     */
    public void handleKGDeepSearch(SseEmitter emitter, AgentRequest request, String query) {
        try {
            String url = kgServiceUrl + "/v1/tool/kg_deepsearch";
            
            // 构建请求参数（匹配Python端的KGDeepSearchRequest）
            Map<String, Object> params = new HashMap<>();
            params.put("query", query);
            params.put("request_id", request.getRequestId());
            params.put("search_engines", Arrays.asList("serp")); // 使用serper搜索
            params.put("stream", true);
            
            log.info("{} calling KG deep search: {} with query: {}", 
                request.getRequestId(), url, query);
            
            // 调用流式API
            callKGDeepSearchStream(emitter, request, url, params);
            
        } catch (Exception e) {
            log.error("{} KG deep search error", request.getRequestId(), e);
            sendErrorMessage(emitter, request, "知识图谱深度研究失败：" + e.getMessage());
        }
    }

    /**
     * 调用流式API
     */
    private void callKGDeepSearchStream(SseEmitter emitter, AgentRequest request, 
                                        String url, Map<String, Object> params) {
        OkHttpClient client = new OkHttpClient.Builder()
                .connectTimeout(60, TimeUnit.SECONDS)
                .readTimeout(300, TimeUnit.SECONDS)
                .writeTimeout(300, TimeUnit.SECONDS)
                .callTimeout(300, TimeUnit.SECONDS)
                .build();
        
        RequestBody body = RequestBody.create(
                MediaType.parse("application/json"),
                JSONObject.toJSONString(params)
        );
        
        Request httpRequest = new Request.Builder()
                .url(url)
                .post(body)
                .build();
        
        client.newCall(httpRequest).enqueue(new Callback() {
            @Override
            public void onFailure(Call call, IOException e) {
                log.error("{} KG deep search on failure", request.getRequestId(), e);
                sendErrorMessage(emitter, request, "连接知识图谱服务失败");
                emitter.completeWithError(e);
            }

            @Override
            public void onResponse(Call call, Response response) {
                log.info("{} KG deep search response code: {}", request.getRequestId(), response.code());
                
                try (ResponseBody responseBody = response.body()) {
                    if (!response.isSuccessful() || responseBody == null) {
                        log.error("{} KG deep search request error: {}", request.getRequestId(), response.code());
                        sendErrorMessage(emitter, request, "知识图谱服务返回错误：" + response.code());
                        emitter.complete();
                        return;
                    }

                    BufferedReader reader = new BufferedReader(new InputStreamReader(responseBody.byteStream()));
                    String line;
                    int lineCount = 0;
                    
                    while ((line = reader.readLine()) != null) {
                        lineCount++;
                        
                        if (line.startsWith("data: ")) {
                            String data = line.substring(6);
                            
                            // 跳过特殊标记
                            if (data.equals("[DONE]")) {
                                log.info("{} KG deep search completed", request.getRequestId());
                                break;
                            }
                            
                            if (data.startsWith("heartbeat")) {
                                continue;
                            }
                            
                            // 定期打印日志
                            if (lineCount == 1 || lineCount % 50 == 0) {
                                log.info("{} KG deep search recv data line {}: {}", 
                                    request.getRequestId(), lineCount, 
                                    data.length() > 200 ? data.substring(0, 200) + "..." : data);
                            }
                            
                            // 解析并处理消息
                            try {
                                JSONObject message = JSON.parseObject(data);
                                processKGMessage(emitter, request, message);
                            } catch (Exception e) {
                                log.error("{} parse KG message error: {}", request.getRequestId(), data, e);
                            }
                        }
                    }
                    
                    // 发送完成消息
                    sendCompleteMessage(emitter, request);
                    emitter.complete();
                    
                } catch (Exception e) {
                    log.error("{} KG deep search process error", request.getRequestId(), e);
                    sendErrorMessage(emitter, request, "处理响应失败");
                    emitter.completeWithError(e);
                }
            }
        });
    }

    /**
     * 处理知识图谱消息（方案3：明确的类型标签）
     * 
     * 消息类型：
     * - status: 状态更新
     * - entities: 实体识别结果
     * - kg_data: 知识图谱数据
     * - graph: 关系图数据
     * - web_results: 公网搜索结果
     * - report: 报告内容（流式）
     * - error: 错误信息
     */
    private void processKGMessage(SseEmitter emitter, AgentRequest request, JSONObject message) {
        try {
            String messageType = message.getString("messageType");
            
            if (messageType == null) {
                log.warn("{} KG message missing messageType: {}", request.getRequestId(), message);
                return;
            }
            
            // 提取 data 字段
            JSONObject data = message.getJSONObject("data");
            if (data == null) {
                log.warn("{} KG message missing data field: {}", request.getRequestId(), message);
                return;
            }
            
            GptProcessResult result = new GptProcessResult();
            result.setReqId(request.getRequestId());
            result.setResponseType(ResponseTypeEnum.text.name());
            result.setStatus(RUNNING);
            result.setFinished(false);
            
            Map<String, Object> resultMap = new HashMap<>();
            resultMap.put("messageType", messageType);
            
            switch (messageType) {
                case "status":
                    // 状态更新
                    String statusMsg = data.getString("message");
                    result.setResponse(statusMsg);
                    resultMap.put("step", data.getString("step"));
                    resultMap.put("message", statusMsg);
                    break;
                    
                case "entities":
                    // 实体识别结果
                    String entitiesMsg = data.getString("message");
                    result.setResponse(entitiesMsg);
                    resultMap.put("entities", data.get("entities"));
                    resultMap.put("message", entitiesMsg);
                    break;
                    
                case "kg_data":
                    // 知识图谱数据（前端渲染到KG数据区域）
                    result.setResponse("知识图谱查询完成");
                    resultMap.put("kg_data", data.get("data"));
                    resultMap.put("message", data.getString("message"));
                    break;
                    
                case "graph":
                    // 关系图数据（前端渲染到关系图区域）
                    result.setResponse("关系图数据已生成");
                    resultMap.put("entity", data.getString("entity"));
                    resultMap.put("graph_data", data.get("graph"));
                    break;
                    
                case "web_results":
                    // 公网搜索结果（前端渲染到搜索结果区域）
                    result.setResponse("公网搜索完成");
                    resultMap.put("web_results", data.get("results"));
                    resultMap.put("count", data.getInteger("count"));
                    resultMap.put("message", data.getString("message"));
                    break;
                    
                case "chart_data":
                    // 图表数据（前端渲染到图表区域）
                    result.setResponse("图表数据提取完成");
                    resultMap.put("chart_data", data.get("data"));
                    resultMap.put("message", data.getString("message"));
                    break;
                    
                case "report":
                    // 报告内容（前端渲染到报告区域，流式追加）
                    String content = data.getString("content");
                    Boolean isChunk = data.getBoolean("is_chunk");
                    Boolean isComplete = data.getBoolean("is_complete");
                    
                    result.setResponse(content);
                    result.setResponseAll(content);
                    resultMap.put("content", content);
                    resultMap.put("is_chunk", isChunk);
                    resultMap.put("is_complete", isComplete);
                    
                    // 如果是最后一条报告消息，标记为完成
                    if (Boolean.TRUE.equals(isComplete)) {
                        result.setStatus(SUCCESS);
                        result.setFinished(true);
                    }
                    break;
                    
                case "error":
                    // 错误信息
                    String errorMsg = data.getString("message");
                    result.setResponse("错误：" + errorMsg);
                    result.setStatus(SUCCESS);
                    result.setFinished(true);
                    resultMap.put("error", errorMsg);
                    break;
                    
                default:
                    log.warn("{} unknown messageType: {}", request.getRequestId(), messageType);
                    result.setResponse(message.toJSONString());
                    resultMap.put("raw_data", data);
            }
            
            result.setResultMap(resultMap);
            
            // 发送到前端
            emitter.send(JSON.toJSONString(result));
            
        } catch (Exception e) {
            log.error("{} process KG message error", request.getRequestId(), e);
        }
    }

    /**
     * 发送错误消息
     */
    private void sendErrorMessage(SseEmitter emitter, AgentRequest request, String errorMsg) {
        try {
            GptProcessResult result = new GptProcessResult();
            result.setReqId(request.getRequestId());
            result.setResponseType(ResponseTypeEnum.text.name());
            result.setStatus(SUCCESS);
            result.setFinished(true);
            result.setResponse(errorMsg);
            
            Map<String, Object> resultMap = new HashMap<>();
            resultMap.put("messageType", "error");
            resultMap.put("message", errorMsg);
            result.setResultMap(resultMap);
            
            emitter.send(JSON.toJSONString(result));
        } catch (Exception e) {
            log.error("{} send error message failed", request.getRequestId(), e);
        }
    }

    /**
     * 发送完成消息
     */
    private void sendCompleteMessage(SseEmitter emitter, AgentRequest request) {
        try {
            GptProcessResult result = new GptProcessResult();
            result.setReqId(request.getRequestId());
            result.setResponseType(ResponseTypeEnum.text.name());
            result.setStatus(SUCCESS);
            result.setFinished(true);
            result.setResponse("知识图谱深度研究完成");
            
            Map<String, Object> resultMap = new HashMap<>();
            resultMap.put("messageType", "complete");
            result.setResultMap(resultMap);
            
            emitter.send(JSON.toJSONString(result));
        } catch (Exception e) {
            log.error("{} send complete message failed", request.getRequestId(), e);
        }
    }
}
