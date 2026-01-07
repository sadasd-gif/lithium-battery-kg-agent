#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
知识图谱查询工具
用于查询锂电池产业链的供应链关系、生产商、消费商等信息
"""

from typing import Dict, List, Any, Optional
from neo4j import GraphDatabase
from neo4j.exceptions import ServiceUnavailable, AuthError
import os
import time
import logging

logger = logging.getLogger(__name__)


# ========== 异常定义 ==========

class KGToolException(Exception):
    """知识图谱工具异常基类"""
    pass


class KGConnectionError(KGToolException):
    """连接错误"""
    pass


class KGQueryError(KGToolException):
    """查询错误"""
    pass


class KGEntityNotFoundError(KGToolException):
    """实体未找到"""
    pass


# ========== 知识图谱工具类 ==========

class KGTool:
    """知识图谱查询工具"""
    
    def __init__(self):
        """初始化工具，建立数据库连接"""
        self.driver = None
        self._connect()
    
    def _connect(self):
        """建立连接，带重试机制"""
        uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        user = os.getenv("NEO4J_USER", "neo4j")
        password = os.getenv("NEO4J_PASSWORD", "lithium_battery_kg_2024")
        
        max_retries = 3
        for attempt in range(max_retries):
            try:
                self.driver = GraphDatabase.driver(uri, auth=(user, password))
                # 验证连接
                self.driver.verify_connectivity()
                logger.info(f"✅ Neo4j 连接成功: {uri}")
                return
            except AuthError as e:
                logger.error(f"❌ Neo4j 认证失败: {e}")
                raise KGConnectionError(f"认证失败: {e}")
            except ServiceUnavailable as e:
                logger.warning(f"⚠️ Neo4j 连接失败 (尝试 {attempt + 1}/{max_retries}): {e}")
                if attempt == max_retries - 1:
                    raise KGConnectionError(f"无法连接到 Neo4j: {e}")
                time.sleep(2 ** attempt)  # 指数退避：2s, 4s, 8s
            except Exception as e:
                logger.error(f"❌ 未知连接错误: {e}")
                raise KGConnectionError(f"连接错误: {e}")
    
    def close(self):
        """关闭连接"""
        if self.driver:
            self.driver.close()
            logger.info("已关闭 Neo4j 连接")
    
    def _check_entity_exists(self, name: str, label: str = "Chemical") -> bool:
        """检查实体是否存在"""
        try:
            with self.driver.session() as session:
                result = session.run(
                    f"MATCH (n:{label} {{name: $name}}) RETURN count(n) > 0 as exists",
                    name=name
                )
                return result.single()["exists"]
        except Exception as e:
            logger.error(f"检查实体存在性失败: {e}")
            return False

    # ========== 查询方法 ==========
    
    def query_supply_chain(self, chemical_name: str, depth: int = 2) -> Dict[str, Any]:
        """
        查询化学品的供应链关系
        
        Args:
            chemical_name: 化学品名称
            depth: 查询深度，默认2层
            
        Returns:
            供应链数据，包含上游和下游
            
        Raises:
            KGEntityNotFoundError: 实体不存在
            KGQueryError: 查询错误
        """
        if not self._check_entity_exists(chemical_name):
            raise KGEntityNotFoundError(f"化学品 '{chemical_name}' 不存在于知识图谱中")
        
        try:
            with self.driver.session() as session:
                # 使用 "原料" 关系：(上游)-[:原料]->(下游)
                # 上游：谁是我的原料
                # 下游：我是谁的原料
                query = f"""
                    MATCH (c:Chemical {{name: $name}})
                    OPTIONAL MATCH (upstream:Chemical)-[:原料*1..{depth}]->(c)
                    OPTIONAL MATCH (c)-[:原料*1..{depth}]->(downstream:Chemical)
                    WITH c, 
                         collect(DISTINCT {{
                             name: upstream.name,
                             category: upstream.category,
                             formula: upstream.formula
                         }}) as upstream_list,
                         collect(DISTINCT {{
                             name: downstream.name,
                             category: downstream.category,
                             formula: downstream.formula
                         }}) as downstream_list
                    RETURN c.name as chemical,
                           c.category as category,
                           c.formula as formula,
                           c.description as description,
                           c.price as price,
                           c.price_trend as price_trend,
                           c.market_status as market_status,
                           c.last_updated as last_updated,
                           upstream_list,
                           downstream_list
                """
                result = session.run(query, name=chemical_name)
                
                record = result.single()
                if not record:
                    raise KGQueryError(f"查询 '{chemical_name}' 失败")
                
                return {
                    "chemical": record["chemical"],
                    "category": record["category"],
                    "formula": record["formula"],
                    "description": record["description"],
                    "price": record["price"],
                    "price_trend": record["price_trend"],
                    "market_status": record["market_status"],
                    "last_updated": record["last_updated"],
                    "upstream": [u for u in record["upstream_list"] if u["name"]],
                    "downstream": [d for d in record["downstream_list"] if d["name"]]
                }
        except KGEntityNotFoundError:
            raise
        except Exception as e:
            logger.error(f"查询供应链失败: {e}")
            raise KGQueryError(f"查询供应链失败: {e}")
    
    def query_producers(self, chemical_name: str, region: Optional[str] = None, year: int = 2024) -> List[Dict]:
        """
        查询化学品生产商
        
        Args:
            chemical_name: 化学品名称
            region: 地区筛选（可选）
            year: 数据年份
            
        Returns:
            生产商列表
            
        Raises:
            KGEntityNotFoundError: 实体不存在
            KGQueryError: 查询错误
        """
        if not self._check_entity_exists(chemical_name):
            raise KGEntityNotFoundError(f"化学品 '{chemical_name}' 不存在于知识图谱中")
        
        try:
            with self.driver.session() as session:
                # 使用 "生产" 关系
                if region:
                    query = """
                        MATCH (company:Company)-[:生产]->(c:Chemical {name: $name})
                        WHERE company.location CONTAINS $region
                        RETURN company.name as company,
                               company.stock_code as stock_code,
                               company.location as location,
                               company.type as type,
                               company.capacity as capacity,
                               company.market_share as market_share,
                               company.latest_news as latest_news,
                               company.last_updated as last_updated
                        ORDER BY company.capacity DESC
                    """
                    result = session.run(query, name=chemical_name, region=region)
                else:
                    query = """
                        MATCH (company:Company)-[:生产]->(c:Chemical {name: $name})
                        RETURN company.name as company,
                               company.stock_code as stock_code,
                               company.location as location,
                               company.type as type,
                               company.capacity as capacity,
                               company.market_share as market_share,
                               company.latest_news as latest_news,
                               company.last_updated as last_updated
                        ORDER BY company.capacity DESC
                    """
                    result = session.run(query, name=chemical_name)
                
                return [dict(record) for record in result]
        except KGEntityNotFoundError:
            raise
        except Exception as e:
            logger.error(f"查询生产商失败: {e}")
            raise KGQueryError(f"查询生产商失败: {e}")
    
    def query_consumers(self, chemical_name: str, year: int = 2024) -> List[Dict]:
        """
        查询化学品消费商
        
        Args:
            chemical_name: 化学品名称
            year: 数据年份
            
        Returns:
            消费商列表
            
        Raises:
            KGEntityNotFoundError: 实体不存在
            KGQueryError: 查询错误
        """
        if not self._check_entity_exists(chemical_name):
            raise KGEntityNotFoundError(f"化学品 '{chemical_name}' 不存在于知识图谱中")
        
        try:
            with self.driver.session() as session:
                # 使用 "消费" 关系
                result = session.run("""
                    MATCH (company:Company)-[:消费]->(c:Chemical {name: $name})
                    RETURN company.name as company,
                           company.stock_code as stock_code,
                           company.type as type,
                           company.location as location,
                           company.capacity as capacity,
                           company.latest_news as latest_news
                    ORDER BY company.capacity DESC
                """, name=chemical_name)
                
                return [dict(record) for record in result]
        except KGEntityNotFoundError:
            raise
        except Exception as e:
            logger.error(f"查询消费商失败: {e}")
            raise KGQueryError(f"查询消费商失败: {e}")

    def analyze_supply_demand(self, chemical_name: str, year: int = 2024) -> Dict[str, Any]:
        """
        分析供需平衡 - 从化学品节点的动态属性获取
        
        Args:
            chemical_name: 化学品名称
            year: 年份
            
        Returns:
            供需分析结果
            
        Raises:
            KGEntityNotFoundError: 实体不存在
            KGQueryError: 查询错误
        """
        if not self._check_entity_exists(chemical_name):
            raise KGEntityNotFoundError(f"化学品 '{chemical_name}' 不存在于知识图谱中")
        
        try:
            with self.driver.session() as session:
                # 从化学品节点获取动态数据
                result = session.run("""
                    MATCH (c:Chemical {name: $name})
                    OPTIONAL MATCH (producer:Company)-[:生产]->(c)
                    OPTIONAL MATCH (consumer:Company)-[:消费]->(c)
                    RETURN c.name as chemical,
                           c.global_supply as global_supply,
                           c.global_demand as global_demand,
                           c.price as price,
                           c.price_trend as price_trend,
                           c.market_status as market_status,
                           c.last_updated as last_updated,
                           count(DISTINCT producer) as producer_count,
                           count(DISTINCT consumer) as consumer_count
                """, name=chemical_name)
                
                record = result.single()
                if not record:
                    raise KGQueryError(f"查询 '{chemical_name}' 供需数据失败")
                
                total_supply = record["global_supply"] or 0
                total_demand = record["global_demand"] or 0
                
                # 计算供需比
                supply_demand_ratio = round(total_supply / total_demand, 2) if total_demand > 0 else 0
                
                # 判断状态
                if supply_demand_ratio > 1.1:
                    status = "供过于求"
                    status_desc = "市场供给充足，价格可能承压"
                elif supply_demand_ratio >= 0.9:
                    status = "供需平衡"
                    status_desc = "市场供需基本平衡"
                else:
                    status = "供不应求"
                    status_desc = "市场供给紧张，价格可能上涨"
                
                return {
                    "chemical": chemical_name,
                    "year": year,
                    "total_supply": total_supply,
                    "total_demand": total_demand,
                    "supply_demand_ratio": supply_demand_ratio,
                    "price": record["price"],
                    "price_trend": record["price_trend"],
                    "market_status": record["market_status"],
                    "producer_count": record["producer_count"],
                    "consumer_count": record["consumer_count"],
                    "status": status,
                    "status_description": status_desc,
                    "last_updated": record["last_updated"],
                    "data_source": "知识图谱 + 联网搜索"
                }
        except KGEntityNotFoundError:
            raise
        except Exception as e:
            logger.error(f"供需分析失败: {e}")
            raise KGQueryError(f"供需分析失败: {e}")

    def get_graph_data(self, chemical_name: str, depth: int = 2) -> Dict[str, Any]:
        """
        获取关系图可视化数据（ECharts/G6 格式）
        
        Args:
            chemical_name: 化学品名称
            depth: 查询深度
            
        Returns:
            图数据，包含 nodes 和 edges
            
        Raises:
            KGEntityNotFoundError: 实体不存在
            KGQueryError: 查询错误
        """
        if not self._check_entity_exists(chemical_name):
            raise KGEntityNotFoundError(f"化学品 '{chemical_name}' 不存在于知识图谱中")
        
        try:
            nodes = []
            edges = []
            node_ids = set()
            
            with self.driver.session() as session:
                # 查询化学品节点和供应链关系
                query = f"""
                    MATCH (c:Chemical {{name: $name}})
                    OPTIONAL MATCH (upstream:Chemical)-[:原料*1..{depth}]->(c)
                    OPTIONAL MATCH (c)-[:原料*1..{depth}]->(downstream:Chemical)
                    OPTIONAL MATCH (producer:Company)-[:生产]->(c)
                    OPTIONAL MATCH (consumer:Company)-[:消费]->(c)
                    RETURN c,
                           collect(DISTINCT upstream) as upstream_list,
                           collect(DISTINCT downstream) as downstream_list,
                           collect(DISTINCT producer) as producers,
                           collect(DISTINCT consumer) as consumers
                """
                result = session.run(query, name=chemical_name)
                
                record = result.single()
                if not record:
                    raise KGQueryError(f"查询 '{chemical_name}' 图数据失败")
                
                # 添加中心节点
                center = record["c"]
                nodes.append({
                    "id": center["name"],
                    "name": center["name"],
                    "category": center["category"],
                    "symbolSize": 60,
                    "itemStyle": {"color": "#5470c6"}
                })
                node_ids.add(center["name"])
                
                # 添加上游化学品节点
                for chem in record["upstream_list"]:
                    if chem and chem["name"] not in node_ids:
                        nodes.append({
                            "id": chem["name"],
                            "name": chem["name"],
                            "category": chem["category"],
                            "symbolSize": 40,
                            "itemStyle": {"color": "#91cc75"}
                        })
                        node_ids.add(chem["name"])
                        edges.append({
                            "source": chem["name"],
                            "target": center["name"],
                            "label": "原料"
                        })
                
                # 添加下游化学品节点
                for chem in record["downstream_list"]:
                    if chem and chem["name"] not in node_ids:
                        nodes.append({
                            "id": chem["name"],
                            "name": chem["name"],
                            "category": chem["category"],
                            "symbolSize": 40,
                            "itemStyle": {"color": "#73c0de"}
                        })
                        node_ids.add(chem["name"])
                        edges.append({
                            "source": center["name"],
                            "target": chem["name"],
                            "label": "原料"
                        })
                
                # 添加生产商节点
                for company in record["producers"]:
                    if company and company["name"] not in node_ids:
                        nodes.append({
                            "id": company["name"],
                            "name": company["name"],
                            "category": "生产商",
                            "symbolSize": 35,
                            "itemStyle": {"color": "#fac858"}
                        })
                        node_ids.add(company["name"])
                        edges.append({
                            "source": company["name"],
                            "target": center["name"],
                            "label": "生产"
                        })
                
                # 添加消费商节点
                for company in record["consumers"]:
                    if company and company["name"] not in node_ids:
                        nodes.append({
                            "id": company["name"],
                            "name": company["name"],
                            "category": "消费商",
                            "symbolSize": 35,
                            "itemStyle": {"color": "#ee6666"}
                        })
                        node_ids.add(company["name"])
                        edges.append({
                            "source": company["name"],
                            "target": center["name"],
                            "label": "消费"
                        })
            
            return {
                "nodes": nodes,
                "edges": edges
            }
        except KGEntityNotFoundError:
            raise
        except Exception as e:
            logger.error(f"获取图数据失败: {e}")
            raise KGQueryError(f"获取图数据失败: {e}")


# ========== 便捷函数 ==========

def query_knowledge_graph(query_type: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """
    知识图谱查询入口函数（用于 API 调用）
    
    Args:
        query_type: 查询类型
        params: 查询参数
        
    Returns:
        查询结果
    """
    kg_tool = KGTool()
    
    try:
        if query_type == "supply_chain":
            result = kg_tool.query_supply_chain(
                params.get("chemical_name"),
                params.get("depth", 2)
            )
        elif query_type == "producers":
            result = kg_tool.query_producers(
                params.get("chemical_name"),
                params.get("region"),
                params.get("year", 2024)
            )
        elif query_type == "consumers":
            result = kg_tool.query_consumers(
                params.get("chemical_name"),
                params.get("year", 2024)
            )
        elif query_type == "supply_demand":
            result = kg_tool.analyze_supply_demand(
                params.get("chemical_name"),
                params.get("year", 2024)
            )
        elif query_type == "graph_data":
            result = kg_tool.get_graph_data(
                params.get("chemical_name"),
                params.get("depth", 2)
            )
        else:
            return {"success": False, "error": f"未知的查询类型: {query_type}"}
        
        return {"success": True, "data": result}
    
    except KGEntityNotFoundError as e:
        return {"success": False, "error": "entity_not_found", "message": str(e)}
    except KGQueryError as e:
        return {"success": False, "error": "query_error", "message": str(e)}
    except Exception as e:
        logger.error(f"查询失败: {e}")
        return {"success": False, "error": "unknown_error", "message": str(e)}
    
    finally:
        kg_tool.close()
