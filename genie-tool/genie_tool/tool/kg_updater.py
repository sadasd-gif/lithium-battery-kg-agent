#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
知识图谱数据更新服务
从联网搜索获取动态数据（价格、产能、供需）并更新到Neo4j
"""

import asyncio
import json
import os
import re
from datetime import datetime
from typing import Dict, Any, List, Optional

from dotenv import load_dotenv
load_dotenv()

from genie_tool.tool.search_component.search_engine import MixSearch
from genie_tool.util.llm_util import ask_llm
from genie_tool.util.log_util import logger
from neo4j import GraphDatabase


class KGUpdater:
    """知识图谱动态数据更新器"""
    
    # 需要更新的化学品列表
    CHEMICALS_TO_UPDATE = ["碳酸锂", "氢氧化锂", "磷酸铁锂", "三元材料", "六氟磷酸锂"]
    
    # 需要更新的公司列表
    COMPANIES_TO_UPDATE = [
        "赣锋锂业", "天齐锂业", "盐湖股份", "德方纳米", "湖南裕能",
        "当升科技", "容百科技", "宁德时代", "比亚迪"
    ]
    
    def __init__(self):
        self.neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.neo4j_user = os.getenv("NEO4J_USER", "neo4j")
        self.neo4j_password = os.getenv("NEO4J_PASSWORD", "lithium_battery_kg_2024")
        self.driver = None
        self.web_search = MixSearch()
    
    def connect(self):
        """连接Neo4j"""
        if not self.driver:
            self.driver = GraphDatabase.driver(
                self.neo4j_uri,
                auth=(self.neo4j_user, self.neo4j_password)
            )
    
    def close(self):
        """关闭连接"""
        if self.driver:
            self.driver.close()
            self.driver = None
    
    async def update_all(self) -> Dict[str, Any]:
        """更新所有动态数据"""
        self.connect()
        results = {
            "chemicals": {},
            "companies": {},
            "updated_at": datetime.now().isoformat(),
            "errors": []
        }
        
        try:
            # 1. 更新化学品价格和供需数据
            for chemical in self.CHEMICALS_TO_UPDATE:
                try:
                    data = await self.fetch_chemical_data(chemical)
                    if data:
                        self.update_chemical_in_neo4j(chemical, data)
                        results["chemicals"][chemical] = data
                        logger.info(f"更新 {chemical} 数据成功: {data}")
                except Exception as e:
                    error_msg = f"更新 {chemical} 失败: {str(e)}"
                    results["errors"].append(error_msg)
                    logger.error(error_msg)
            
            # 2. 更新公司产能数据
            for company in self.COMPANIES_TO_UPDATE:
                try:
                    data = await self.fetch_company_data(company)
                    if data:
                        self.update_company_in_neo4j(company, data)
                        results["companies"][company] = data
                        logger.info(f"更新 {company} 数据成功: {data}")
                except Exception as e:
                    error_msg = f"更新 {company} 失败: {str(e)}"
                    results["errors"].append(error_msg)
                    logger.error(error_msg)
            
        finally:
            self.close()
        
        return results
    
    async def fetch_chemical_data(self, chemical: str) -> Optional[Dict[str, Any]]:
        """从联网搜索获取化学品价格和供需数据"""
        # 搜索价格信息
        query = f"{chemical} 最新价格 2024 万元/吨"
        docs = await self.web_search.search_and_dedup(
            query, 
            request_id=f"update_{chemical}",
            use_serp=True,
            use_bing=False,
            use_jina=False,
            use_sogou=False
        )
        
        if not docs:
            return None
        
        # 用LLM从搜索结果中提取结构化数据
        search_content = "\n".join([
            f"- {doc.title}: {doc.content[:500] if doc.content else ''}"
            for doc in docs[:5]
        ])
        
        prompt = f"""从以下搜索结果中提取 {chemical} 的最新市场数据。
请返回JSON格式，包含以下字段（如果找不到数据则填null）：
- price: 当前价格（数字，单位：万元/吨）
- price_trend: 价格趋势（"上涨"/"下跌"/"持平"）
- supply: 全球供给量（数字，单位：万吨）
- demand: 全球需求量（数字，单位：万吨）
- market_status: 市场状态描述（一句话）

搜索结果：
{search_content}

请只返回JSON，不要其他内容："""
        
        try:
            model = os.getenv("DATA_EXTRACT_MODEL", "deepseek/deepseek-chat")
            response = ""
            async for chunk in ask_llm(prompt, model=model, stream=False, only_content=True):
                response = chunk
            
            # 解析JSON
            json_match = re.search(r'\{[^{}]*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                data["source"] = "web_search"
                data["updated_at"] = datetime.now().isoformat()
                return data
        except Exception as e:
            logger.error(f"解析 {chemical} 数据失败: {e}")
        
        return None
    
    async def fetch_company_data(self, company: str) -> Optional[Dict[str, Any]]:
        """从联网搜索获取公司产能数据"""
        query = f"{company} 产能 2024 万吨"
        docs = await self.web_search.search_and_dedup(
            query,
            request_id=f"update_{company}",
            use_serp=True,
            use_bing=False,
            use_jina=False,
            use_sogou=False
        )
        
        if not docs:
            return None
        
        search_content = "\n".join([
            f"- {doc.title}: {doc.content[:500] if doc.content else ''}"
            for doc in docs[:5]
        ])
        
        prompt = f"""从以下搜索结果中提取 {company} 的最新产能数据。
请返回JSON格式，包含以下字段（如果找不到数据则填null）：
- capacity: 总产能（数字，单位：万吨/年）
- market_share: 市场份额（数字，0-1之间的小数）
- main_products: 主要产品列表
- latest_news: 最新动态（一句话）

搜索结果：
{search_content}

请只返回JSON，不要其他内容："""
        
        try:
            model = os.getenv("DATA_EXTRACT_MODEL", "deepseek/deepseek-chat")
            response = ""
            async for chunk in ask_llm(prompt, model=model, stream=False, only_content=True):
                response = chunk
            
            json_match = re.search(r'\{[^{}]*\}', response, re.DOTALL)
            if json_match:
                data = json.loads(json_match.group())
                data["source"] = "web_search"
                data["updated_at"] = datetime.now().isoformat()
                return data
        except Exception as e:
            logger.error(f"解析 {company} 数据失败: {e}")
        
        return None
    
    def update_chemical_in_neo4j(self, chemical: str, data: Dict[str, Any]):
        """更新Neo4j中的化学品数据"""
        with self.driver.session() as session:
            query = """
            MATCH (c:Chemical {name: $name})
            SET c.price = $price,
                c.price_trend = $price_trend,
                c.global_supply = $supply,
                c.global_demand = $demand,
                c.market_status = $market_status,
                c.data_source = $source,
                c.last_updated = $updated_at
            RETURN c.name as name
            """
            result = session.run(query, name=chemical, **data)
            return result.single()
    
    def update_company_in_neo4j(self, company: str, data: Dict[str, Any]):
        """更新Neo4j中的公司数据"""
        with self.driver.session() as session:
            query = """
            MATCH (c:Company {name: $name})
            SET c.capacity = $capacity,
                c.market_share = $market_share,
                c.latest_news = $latest_news,
                c.data_source = $source,
                c.last_updated = $updated_at
            RETURN c.name as name
            """
            # 处理可能缺失的字段
            params = {
                "name": company,
                "capacity": data.get("capacity"),
                "market_share": data.get("market_share"),
                "latest_news": data.get("latest_news"),
                "source": data.get("source"),
                "updated_at": data.get("updated_at")
            }
            result = session.run(query, **params)
            return result.single()


async def run_update():
    """运行更新任务"""
    updater = KGUpdater()
    results = await updater.update_all()
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return results


if __name__ == "__main__":
    asyncio.run(run_update())
