#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
增强版深度搜索：知识图谱 + 公网搜索
融合结构化知识图谱数据和实时网络信息，生成深度分析报告
"""

import asyncio
import json
import os
from typing import List, Dict, Any, AsyncGenerator

# 加载环境变量
from dotenv import load_dotenv
load_dotenv()

from genie_tool.tool.kg_tool import KGTool, KGEntityNotFoundError
from genie_tool.tool.search_component.search_engine import MixSearch
from genie_tool.util.llm_util import ask_llm
from genie_tool.util.log_util import logger
from genie_tool.model.document import Doc


class KGDeepSearch:
    """知识图谱 + 公网搜索的增强深度研究"""
    
    # 锂电池产业链关键词（用于实体识别）
    CHEMICAL_KEYWORDS = [
        "碳酸锂", "氢氧化锂", "磷酸铁锂", "三元材料", "六氟磷酸锂",
        "锂辉石", "盐湖卤水", "石墨", "硅碳", "电解液", "隔膜",
        "NCM", "LFP", "LCO", "钴酸锂", "锰酸锂", "动力电池", "储能电池"
    ]
    
    def __init__(self, engines: List[str] = None):
        """
        初始化增强版深度搜索
        
        Args:
            engines: 搜索引擎列表，如 ["bing", "serp"]
        """
        self.kg_tool = KGTool()
        
        # 搜索引擎配置
        if not engines:
            engines = os.getenv("USE_SEARCH_ENGINE", "bing").split(",")
        self.web_search = MixSearch()
        self.use_bing = "bing" in engines
        self.use_serp = "serp" in engines
    
    async def run(
        self,
        query: str,
        request_id: str = None,
        stream: bool = True,
        **kwargs
    ) -> AsyncGenerator[str, None]:
        """
        执行知识图谱 + 公网搜索的深度研究
        
        方案3：并行执行 + 明确的类型标签
        1. 实体识别（快速，~1秒）
        2. 并行执行：KG查询 + Web搜索（谁先完成先推送）
        3. 流式生成报告
        
        消息类型标签：
        - status: 状态更新
        - entities: 实体识别结果
        - kg_data: 知识图谱数据
        - graph: 关系图数据
        - web_results: 公网搜索结果
        - report: 报告内容（流式）
        - error: 错误信息
        
        Args:
            query: 用户查询
            request_id: 请求ID
            stream: 是否流式输出
            
        Yields:
            JSON 格式的流式响应，每条消息都有明确的 messageType
        """
        try:
            # ========== Step 1: 实体识别（快速） ==========
            yield self._build_response(request_id, "status", {
                "step": "entity_extraction",
                "message": "正在识别查询中的化学品实体..."
            })
            
            entities = await self.extract_entities(query)
            
            if not entities:
                yield self._build_response(request_id, "error", {
                    "message": "未能识别出相关化学品，请尝试更具体的查询，如：碳酸锂、磷酸铁锂等"
                }, is_final=True)
                return
            
            yield self._build_response(request_id, "entities", {
                "entities": entities,
                "message": f"识别到化学品: {', '.join(entities)}"
            })
            
            # ========== Step 2: 先查知识图谱（获取上下游和公司信息） ==========
            yield self._build_response(request_id, "status", {
                "step": "kg_query",
                "message": "正在查询知识图谱..."
            })
            
            kg_data = await self._query_kg_data(entities, request_id)
            
            # 推送 kg_data 类型消息
            yield self._build_response(request_id, "kg_data", {
                "data": kg_data,
                "message": "知识图谱查询完成"
            })
            
            # 推送 graph 类型消息（每个实体一条）
            for entity, data in kg_data.items():
                if "graph_data" in data and "error" not in data:
                    yield self._build_response(request_id, "graph", {
                        "entity": entity,
                        "graph": data["graph_data"]
                    })
            
            # ========== Step 3: 利用知识图谱扩展联网搜索 ==========
            yield self._build_response(request_id, "status", {
                "step": "web_search",
                "message": "正在联网搜索（已利用知识图谱扩展搜索范围）..."
            })
            
            # 关键改进：把知识图谱数据传给联网搜索，用于扩展搜索查询
            web_results = await self._query_web_data(query, entities, request_id, kg_data)
            
            # 推送 web_results 类型消息
            yield self._build_response(request_id, "web_results", {
                "results": [{"title": doc.title, "url": doc.link, "snippet": doc.content[:200] if doc.content else ""} 
                           for doc in web_results[:10]],
                "count": len(web_results),
                "message": "公网搜索完成"
            })
            
            # ========== Step 4: 从联网搜索结果提取图表数据 ==========
            yield self._build_response(request_id, "status", {
                "step": "extract_chart_data",
                "message": "正在从搜索结果中提取图表数据..."
            })
            
            chart_data = await self.extract_chart_data(entities, web_results, kg_data)
            
            # 推送 chart_data 类型消息（用于前端渲染图表）
            yield self._build_response(request_id, "chart_data", {
                "data": chart_data,
                "message": "图表数据提取完成"
            })
            
            # ========== Step 5: 流式生成报告 ==========
            yield self._build_response(request_id, "status", {
                "step": "report_generation",
                "message": "正在生成分析报告..."
            })
            
            # 流式生成报告（推送 report 类型消息）
            report_content = ""
            async for chunk in self.generate_report(query, kg_data, web_results, chart_data):
                report_content += chunk
                # 每个chunk都是一条 report 类型消息
                yield self._build_response(request_id, "report", {
                    "content": chunk,
                    "is_chunk": True
                })
            
            # 发送完整报告（最后一条 report 消息）
            yield self._build_response(request_id, "report", {
                "content": report_content,
                "is_chunk": False,
                "is_complete": True
            }, is_final=True)
            
        except Exception as e:
            logger.error(f"KG 深度研究失败: {e}", exc_info=True)
            yield self._build_response(request_id, "error", {
                "message": f"研究过程出错: {str(e)}"
            }, is_final=True)
        
        finally:
            self.kg_tool.close()
    
    async def extract_chart_data(self, entities: List[str], web_results: List[Doc], kg_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        从联网搜索结果中提取图表数据
        
        返回结构化数据用于前端渲染图表：
        - price_data: 价格数据
        - capacity_data: 产能数据
        - supply_demand_data: 供需数据
        """
        # 构建搜索结果摘要
        web_content = "\n".join([
            f"- {doc.title}: {doc.content[:400] if doc.content else ''}"
            for doc in web_results[:8]
        ])
        
        # 从知识图谱获取公司列表
        companies = []
        for entity, data in kg_data.items():
            if "producers" in data:
                companies.extend([p["company"] for p in data["producers"][:5]])
        companies = list(set(companies))[:6]
        
        prompt = f"""从以下搜索结果中提取锂电池产业链的市场数据，用于生成图表。

搜索结果：
{web_content}

需要提取的化学品：{', '.join(entities)}
需要提取的公司：{', '.join(companies)}

请返回JSON格式，包含以下结构（如果找不到数据则填null，数字不要带单位）：
{{
  "price_data": {{
    "碳酸锂": {{"current": 数字, "unit": "万元/吨", "trend": "上涨/下跌/持平"}},
    ...
  }},
  "capacity_data": [
    {{"company": "公司名", "capacity": 数字, "unit": "万吨/年"}},
    ...
  ],
  "supply_demand": {{
    "碳酸锂": {{"supply": 数字, "demand": 数字, "unit": "万吨", "balance": "供过于求/供不应求/平衡"}}
  }},
  "market_share": [
    {{"company": "公司名", "share": 数字}},
    ...
  ]
}}

只返回JSON，不要其他内容："""
        
        try:
            model = os.getenv("DATA_EXTRACT_MODEL", "deepseek/deepseek-chat")
            response = ""
            async for chunk in ask_llm(prompt, model=model, stream=False, only_content=True):
                response = chunk
            
            # 解析JSON
            import re
            json_match = re.search(r'\{[\s\S]*\}', response)
            if json_match:
                chart_data = json.loads(json_match.group())
                chart_data["source"] = "web_search"
                chart_data["extracted_at"] = __import__('datetime').datetime.now().isoformat()
                logger.info(f"提取图表数据成功: {list(chart_data.keys())}")
                return chart_data
        except Exception as e:
            logger.error(f"提取图表数据失败: {e}")
        
        # 返回空数据结构
        return {
            "price_data": {},
            "capacity_data": [],
            "supply_demand": {},
            "market_share": [],
            "source": "extraction_failed"
        }
    
    async def _query_kg_data(self, entities: List[str], request_id: str) -> Dict[str, Any]:
        """异步查询知识图谱数据"""
        kg_data = {}
        for entity in entities:
            try:
                kg_data[entity] = {
                    "supply_chain": self.kg_tool.query_supply_chain(entity),
                    "producers": self.kg_tool.query_producers(entity),
                    "consumers": self.kg_tool.query_consumers(entity),
                    "supply_demand": self.kg_tool.analyze_supply_demand(entity),
                    "graph_data": self.kg_tool.get_graph_data(entity)
                }
            except KGEntityNotFoundError as e:
                logger.warning(f"实体 {entity} 未在知识图谱中找到: {e}")
                kg_data[entity] = {"error": str(e)}
            except Exception as e:
                logger.error(f"查询实体 {entity} 失败: {e}")
                kg_data[entity] = {"error": f"查询失败: {str(e)}"}
        
        return kg_data
    
    async def _query_web_data(self, query: str, entities: List[str], request_id: str, kg_data: Dict[str, Any] = None) -> List[Doc]:
        """异步查询公网数据 - 利用知识图谱扩展搜索范围"""
        # 生成搜索查询（传入知识图谱数据以扩展搜索）
        search_queries = await self.generate_search_queries(query, entities, kg_data)
        
        # 执行搜索
        web_results = await self._search_web(search_queries, request_id)
        
        return web_results
    
    def _build_response(self, request_id: str, msg_type: str, data: dict, is_final: bool = False) -> str:
        """构建响应 JSON（不带换行符，由SSE层添加）"""
        return json.dumps({
            "requestId": request_id,
            "messageType": msg_type,
            "data": data,
            "isFinal": is_final
        }, ensure_ascii=False)
    
    async def extract_entities(self, query: str) -> List[str]:
        """
        从查询中提取化学品实体
        
        优先使用关键词匹配，如果没有匹配则使用 LLM
        """
        # 1. 关键词匹配
        matched = [kw for kw in self.CHEMICAL_KEYWORDS if kw in query]
        if matched:
            logger.info(f"通过关键词匹配识别到实体: {matched}")
            return matched
        
        # 2. LLM 提取
        prompt = f"""从以下用户查询中提取锂电池产业链相关的化学品名称。
只返回化学品名称列表，用逗号分隔。如果没有找到，返回"无"。

常见化学品包括：碳酸锂、氢氧化锂、磷酸铁锂、三元材料NCM、六氟磷酸锂、石墨、锂辉石、动力电池等。

用户查询：{query}

化学品名称："""
        
        try:
            model = os.getenv("ENTITY_EXTRACT_MODEL", "deepseek/deepseek-chat")
            response = ""
            async for chunk in ask_llm(prompt, model=model, stream=False, only_content=True):
                response = chunk
            
            if response.strip() == "无":
                logger.info("LLM 未识别到实体")
                return []
            
            entities = [e.strip() for e in response.split(",") if e.strip()]
            logger.info(f"通过 LLM 识别到实体: {entities}")
            return entities
        except Exception as e:
            logger.error(f"LLM 实体提取失败: {e}")
            return []

    async def generate_search_queries(self, query: str, entities: List[str], kg_data: Dict[str, Any] = None) -> List[str]:
        """
        生成公网搜索查询 - 利用知识图谱扩展搜索范围
        
        核心改进：不只搜用户问题，还搜知识图谱中的上下游产品和相关公司
        """
        queries = []
        
        # 1. 从知识图谱提取相关实体（上下游、公司）
        related_entities = []
        related_companies = []
        
        if kg_data:
            for entity, data in kg_data.items():
                if "error" in data:
                    continue
                
                # 提取上下游产品
                if "supply_chain" in data:
                    sc = data["supply_chain"]
                    for u in sc.get("upstream", []):
                        if u.get("name"):
                            related_entities.append(u["name"])
                    for d in sc.get("downstream", []):
                        if d.get("name"):
                            related_entities.append(d["name"])
                
                # 提取生产商和消费商
                if "producers" in data:
                    for p in data["producers"][:3]:  # 取前3个主要生产商
                        related_companies.append(p["company"])
                if "consumers" in data:
                    for c in data["consumers"][:2]:  # 取前2个主要消费商
                        related_companies.append(c["company"])
        
        # 去重
        related_entities = list(set(related_entities))[:5]
        related_companies = list(set(related_companies))[:5]
        
        logger.info(f"知识图谱扩展 - 相关产品: {related_entities}, 相关公司: {related_companies}")
        
        # 2. 生成搜索查询
        for entity in entities:
            # 主实体的价格和供需
            queries.append(f"{entity} 2024 最新价格")
            queries.append(f"{entity} 供需分析 市场")
        
        # 搜索主要生产商的动态（这是知识图谱的价值！）
        for company in related_companies[:3]:
            queries.append(f"{company} 产能 2024 扩张")
        
        # 搜索下游需求（知识图谱告诉我们下游是什么）
        for downstream in related_entities[:2]:
            if downstream in ["动力电池", "储能电池", "磷酸铁锂", "三元材料"]:
                queries.append(f"{downstream} 需求增长 2024")
        
        # 限制总数
        queries = queries[:8]
        logger.info(f"生成搜索查询（含知识图谱扩展）: {queries}")
        
        return queries
    
    async def _search_web(self, queries: List[str], request_id: str) -> List[Doc]:
        """执行公网搜索"""
        all_docs = []
        
        # 只使用配置的搜索引擎，避免使用未配置的引擎
        for query in queries:
            try:
                docs = await self.web_search.search_and_dedup(
                    query, 
                    request_id,
                    use_bing=self.use_bing and bool(os.getenv("BING_SEARCH_URL")),
                    use_jina=False,  # 禁用 Jina
                    use_sogou=False,  # 禁用 Sogou
                    use_serp=self.use_serp and bool(os.getenv("SERPER_SEARCH_URL"))
                )
                all_docs.extend(docs)
                logger.info(f"搜索 '{query}' 返回 {len(docs)} 条结果")
            except Exception as e:
                logger.warning(f"搜索 '{query}' 失败: {e}")
        
        # 去重
        seen_urls = set()
        deduped = []
        for doc in all_docs:
            if doc.link not in seen_urls:
                deduped.append(doc)
                seen_urls.add(doc.link)
        
        logger.info(f"公网搜索共获取 {len(deduped)} 条去重结果")
        return deduped
    
    async def generate_report(
        self, 
        query: str, 
        kg_data: Dict[str, Any], 
        web_data: List[Doc],
        chart_data: Dict[str, Any] = None
    ) -> AsyncGenerator[str, None]:
        """使用 LLM 融合 KG 数据和 Web 数据生成报告"""
        
        # 构建 KG 数据摘要
        kg_summary = self._format_kg_data(kg_data)
        
        # 构建 Web 数据摘要（减少长度以避免超时）
        web_summary = "\n".join([
            f"- {doc.title}: {doc.content[:200] if doc.content else ''}" 
            for doc in (web_data[:6] if web_data else [])
        ])
        
        # 构建图表数据摘要
        chart_summary = ""
        if chart_data and chart_data.get("source") != "extraction_failed":
            if chart_data.get("price_data"):
                chart_summary += "**价格数据**:\n"
                for chem, data in chart_data["price_data"].items():
                    if data and data.get("current"):
                        chart_summary += f"- {chem}: {data['current']} {data.get('unit', '万元/吨')}, 趋势: {data.get('trend', '未知')}\n"
            
            if chart_data.get("supply_demand"):
                chart_summary += "\n**供需数据**:\n"
                for chem, data in chart_data["supply_demand"].items():
                    if data:
                        chart_summary += f"- {chem}: 供给 {data.get('supply', 'N/A')} 万吨, 需求 {data.get('demand', 'N/A')} 万吨, {data.get('balance', '')}\n"
        
        prompt = f"""你是一位专业的锂电池产业分析师。请基于以下数据生成一份简洁的分析报告。

## 用户问题
{query}

## 产业链结构（知识图谱）
{kg_summary}

## 市场数据（联网搜索提取）
{chart_summary if chart_summary else "暂无数据"}

## 最新新闻
{web_summary}

## 报告要求
请生成简洁的分析报告（500字以内），包含：
1. 产业链定位（上下游关系）
2. 当前价格和供需状态
3. 主要生产商
4. 投资建议

使用 Markdown 格式。"""
        
        # 流式生成
        try:
            model = os.getenv("REPORT_MODEL", "deepseek/deepseek-chat")
            async for chunk in ask_llm(prompt, model=model, stream=True, only_content=True):
                yield chunk
        except Exception as e:
            logger.error(f"生成报告失败: {e}")
            yield f"\n\n**报告生成失败**: {str(e)}\n"
    
    def _format_kg_data(self, kg_data: Dict[str, Any]) -> str:
        """格式化 KG 数据为文本"""
        lines = []
        
        for entity, data in kg_data.items():
            if "error" in data:
                lines.append(f"### {entity}\n数据缺失: {data['error']}\n")
                continue
            
            lines.append(f"### {entity}")
            
            # 供应链
            if "supply_chain" in data:
                sc = data["supply_chain"]
                upstream = [u["name"] for u in sc.get("upstream", []) if u.get("name")]
                downstream = [d["name"] for d in sc.get("downstream", []) if d.get("name")]
                lines.append(f"- **上游原料**: {', '.join(upstream) if upstream else '无数据'}")
                lines.append(f"- **下游产品**: {', '.join(downstream) if downstream else '无数据'}")
            
            # 生产商
            if "producers" in data and data["producers"]:
                lines.append("- **主要生产商**:")
                for p in data["producers"][:5]:
                    capacity = p.get("capacity", "N/A")
                    share = p.get("market_share", 0)
                    share_pct = f"{share*100:.1f}%" if share else "N/A"
                    lines.append(f"  - {p['company']}: 产能 {capacity} 万吨/年, 市场份额 {share_pct}")
            
            # 供需
            if "supply_demand" in data:
                sd = data["supply_demand"]
                lines.append(f"- **供需数据 ({sd.get('year', 2024)}年)**:")
                lines.append(f"  - 总供给: {sd.get('total_supply', 'N/A')} 万吨")
                lines.append(f"  - 总需求: {sd.get('total_demand', 'N/A')} 万吨")
                lines.append(f"  - 供需比: {sd.get('supply_demand_ratio', 'N/A')}")
                lines.append(f"  - 状态: {sd.get('status', 'N/A')} - {sd.get('status_description', '')}")
            
            lines.append("")
        
        return "\n".join(lines)
