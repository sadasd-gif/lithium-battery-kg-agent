package com.jd.genie.agent.tool.kg;

import com.alibaba.fastjson.JSON;
import com.alibaba.fastjson.JSONObject;
import com.jd.genie.agent.agent.AgentContext;
import com.jd.genie.agent.tool.BaseTool;
import com.jd.genie.agent.util.SpringContextHolder;
import com.jd.genie.config.GenieConfig;
import lombok.Data;
import lombok.extern.slf4j.Slf4j;
import okhttp3.*;

import java.io.IOException;
import java.util.*;
import java.util.concurrent.TimeUnit;

/**
 * 知识图谱查询工具
 * 用于查询Neo4j知识图谱中的锂电池产业链数据
 */
@Slf4j
@Data
public class KnowledgeGraphTool implements BaseTool {

    private AgentContext agentContext;

    @Override
    public String getName() {
        return "knowledge_graph_query";
    }

    @Override
    public String getDescription() {
        return "这是一个知识图谱查询工具，可以查询锂电池产业链的供应链关系、生产商、消费商、供需数据等信息。" +
                "适用于分析化学品的上下游关系、产能分布、市场供需等场景。";
    }

    @Override
    public Map<String, Object> toParams() {
        Map<String, Object> parameters = new HashMap<>();
        parameters.put("type", "object");
        
        Map<String, Object> properties = new HashMap<>();
        
        // query_type 参数
        Map<String, Object> queryType = new HashMap<>();
        queryType.put("type", "string");
        queryType.put("description", "查询类型，可选值：supply_chain(供应链查询)、producers(生产商查询)、consumers(消费商查询)、supply_demand(供需分析)、graph(关系图数据)");
        queryType.put("enum", Arrays.asList("supply_chain", "producers", "consumers", "supply_demand", "graph"));
        properties.put("query_type", queryType);
        
        // chemical_name 参数
        Map<String, Object> chemicalName = new HashMap<>();
        chemicalName.put("type", "string");
        chemicalName.put("description", "化学品名称，如：碳酸锂、磷酸铁锂、锂辉石等");
        properties.put("chemical_name", chemicalName);
        
        // year 参数（可选）
        Map<String, Object> year = new HashMap<>();
        year.put("type", "integer");
        year.put("description", "年份，用于筛选特定年份的数据（可选）");
        properties.put("year", year);
        
        parameters.put("properties", properties);
        parameters.put("required", Arrays.asList("query_type", "chemical_name"));
        
        return parameters;
    }

    @Override
    public Object execute(Object input) {
        long startTime = System.currentTimeMillis();
        
        try {
            // 解析输入参数
            Map<String, Object> params;
            if (input instanceof Map) {
                params = (Map<String, Object>) input;
            } else if (input instanceof String) {
                params = JSON.parseObject((String) input, Map.class);
            } else {
                log.error("{} knowledge_graph_query invalid input type: {}", 
                    agentContext.getRequestId(), input.getClass().getName());
                return "参数格式错误，请提供正确的JSON格式参数";
            }
            
            // 参数验证
            String queryType = (String) params.get("query_type");
            String chemicalName = (String) params.get("chemical_name");
            
            if (queryType == null || queryType.isEmpty()) {
                return "缺少必填参数：query_type";
            }
            if (chemicalName == null || chemicalName.isEmpty()) {
                return "缺少必填参数：chemical_name";
            }
            
            // 验证 query_type 枚举值
            List<String> validTypes = Arrays.asList("supply_chain", "producers", "consumers", "supply_demand", "graph");
            if (!validTypes.contains(queryType)) {
                return "query_type 参数值无效，可选值：" + String.join(", ", validTypes);
            }
            
            // 调用 Python 后端
            String result = callKGService(params);
            
            long duration = System.currentTimeMillis() - startTime;
            log.info("{} knowledge_graph_query completed in {}ms", agentContext.getRequestId(), duration);
            
            return result;
            
        } catch (Exception e) {
            log.error("{} knowledge_graph_query error", agentContext.getRequestId(), e);
            return "知识图谱查询失败：" + e.getMessage();
        }
    }

    /**
     * 调用 Python 知识图谱服务
     */
    private String callKGService(Map<String, Object> params) throws IOException {
        GenieConfig genieConfig = SpringContextHolder.getApplicationContext().getBean(GenieConfig.class);
        String kgServiceUrl = genieConfig.getKgServiceUrl();
        
        if (kgServiceUrl == null || kgServiceUrl.isEmpty()) {
            kgServiceUrl = "http://127.0.0.1:1601"; // 默认值
        }
        
        String url = kgServiceUrl + "/v1/kg/query";
        
        OkHttpClient client = new OkHttpClient.Builder()
                .connectTimeout(30, TimeUnit.SECONDS)
                .readTimeout(30, TimeUnit.SECONDS)
                .writeTimeout(30, TimeUnit.SECONDS)
                .build();
        
        RequestBody body = RequestBody.create(
                MediaType.parse("application/json"),
                JSONObject.toJSONString(params)
        );
        
        Request request = new Request.Builder()
                .url(url)
                .post(body)
                .build();
        
        log.info("{} calling KG service: {} with params: {}", 
            agentContext.getRequestId(), url, JSONObject.toJSONString(params));
        
        try (Response response = client.newCall(request).execute()) {
            if (!response.isSuccessful()) {
                log.error("{} KG service error: {}", agentContext.getRequestId(), response.code());
                return "知识图谱服务调用失败，状态码：" + response.code();
            }
            
            ResponseBody responseBody = response.body();
            if (responseBody == null) {
                return "知识图谱服务返回空响应";
            }
            
            String responseStr = responseBody.string();
            log.info("{} KG service response: {}", agentContext.getRequestId(), 
                responseStr.length() > 500 ? responseStr.substring(0, 500) + "..." : responseStr);
            
            // 解析响应
            JSONObject jsonResponse = JSON.parseObject(responseStr);
            if (jsonResponse.getIntValue("code") != 200) {
                return "知识图谱查询失败：" + jsonResponse.getString("message");
            }
            
            // 返回格式化的结果
            Object data = jsonResponse.get("data");
            if (data == null) {
                return "未查询到相关数据";
            }
            
            return formatKGResult(params.get("query_type").toString(), data);
        }
    }

    /**
     * 格式化知识图谱查询结果
     */
    private String formatKGResult(String queryType, Object data) {
        StringBuilder result = new StringBuilder();
        
        try {
            JSONObject dataObj = (JSONObject) data;
            
            switch (queryType) {
                case "supply_chain":
                    result.append("供应链查询结果：\n");
                    result.append(JSON.toJSONString(dataObj, true));
                    break;
                    
                case "producers":
                    result.append("生产商查询结果：\n");
                    result.append(JSON.toJSONString(dataObj, true));
                    break;
                    
                case "consumers":
                    result.append("消费商查询结果：\n");
                    result.append(JSON.toJSONString(dataObj, true));
                    break;
                    
                case "supply_demand":
                    result.append("供需分析结果：\n");
                    result.append(JSON.toJSONString(dataObj, true));
                    break;
                    
                case "graph":
                    result.append("关系图数据：\n");
                    result.append(JSON.toJSONString(dataObj, true));
                    break;
                    
                default:
                    result.append(JSON.toJSONString(dataObj, true));
            }
            
        } catch (Exception e) {
            log.error("{} format KG result error", agentContext.getRequestId(), e);
            result.append(JSON.toJSONString(data, true));
        }
        
        return result.toString();
    }
}
