import { useEffect, useState, useRef } from "react";
import { getUniqId, scrollToTop } from "@/utils";
import GeneralInput from "@/components/GeneralInput";
import Logo from "../Logo";
import LoadingDot from "@/components/LoadingDot";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import * as echarts from "echarts";
import { Table } from "antd";

type Props = {
  inputInfo: CHAT.TInputInfo;
  product?: CHAT.Product;
};

// 聊天项
interface KGChatItem {
  query: string;
  loading: boolean;
  status: string;
  entities: string[];
  kgData: Record<string, any>;
  graphData: Record<string, any>;
  webResults: any[];
  chartData: Record<string, any>;  // 新增：从联网搜索提取的图表数据
  report: string;
  error: string;
}

const KGResearch: GenieType.FC<Props> = (props) => {
  const { inputInfo: inputInfoProp, product } = props;
  
  const [chatTitle, setChatTitle] = useState("");
  const [chatList, setChatList] = useState<KGChatItem[]>([]);
  const [loading, setLoading] = useState(false);
  const chatRef = useRef<HTMLDivElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  // 发送知识图谱研究请求
  const sendKGMessage = async (inputInfo: CHAT.TInputInfo) => {
    const requestId = getUniqId();
    const currentChat: KGChatItem = {
      query: inputInfo.message,
      loading: true,
      status: "正在初始化...",
      entities: [],
      kgData: {},
      graphData: {},
      webResults: [],
      chartData: {},  // 新增
      report: "",
      error: "",
    };
    
    setChatList(prev => [...prev, currentChat]);
    setChatTitle(inputInfo.message);
    setLoading(true);
    
    // 创建 AbortController
    abortControllerRef.current = new AbortController();
    
    try {
      const response = await fetch(`${SERVICE_BASE_URL}/api/kg/research`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Accept": "text/event-stream",
        },
        body: JSON.stringify({
          requestId,
          query: inputInfo.message,
          deepThink: inputInfo.deepThink ? 1 : 0,
        }),
        signal: abortControllerRef.current.signal,
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const reader = response.body?.getReader();
      const decoder = new TextDecoder();
      
      if (!reader) {
        throw new Error("No reader available");
      }

      let buffer = "";
      
      while (true) {
        const { done, value } = await reader.read();
        
        if (done) break;
        
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split("\n");
        buffer = lines.pop() || "";
        
        for (const line of lines) {
          if (line.startsWith("data:")) {
            const dataStr = line.slice(5).trim();
            
            if (dataStr === "[DONE]" || dataStr === "heartbeat") continue;
            
            try {
              const data = JSON.parse(dataStr);
              updateChatFromMessage(data);
            } catch (e) {
              console.warn("Parse error:", e);
            }
          }
        }
        
        scrollToTop(chatRef.current!);
      }
      
    } catch (error: any) {
      if (error.name !== "AbortError") {
        console.error("KG Research error:", error);
        setChatList(prev => {
          const newList = [...prev];
          const lastChat = newList[newList.length - 1];
          if (lastChat) {
            lastChat.error = error.message || "请求失败";
            lastChat.loading = false;
          }
          return newList;
        });
      }
    } finally {
      setLoading(false);
      setChatList(prev => {
        const newList = [...prev];
        const lastChat = newList[newList.length - 1];
        if (lastChat) {
          lastChat.loading = false;
        }
        return newList;
      });
    }
  };

  // 根据消息更新聊天状态
  const updateChatFromMessage = (data: any) => {
    const { resultMap, finished } = data;
    const messageType = resultMap?.messageType;
    
    setChatList(prev => {
      const newList = [...prev];
      const lastChat = newList[newList.length - 1];
      
      if (!lastChat) return newList;
      
      switch (messageType) {
        case "status":
          lastChat.status = resultMap?.message || "";
          break;
        case "entities":
          lastChat.entities = resultMap?.entities || [];
          lastChat.status = resultMap?.message || "";
          break;
        case "kg_data":
          lastChat.kgData = resultMap?.kg_data || {};
          break;
        case "graph":
          lastChat.graphData[resultMap?.entity] = resultMap?.graph_data;
          break;
        case "web_results":
          lastChat.webResults = resultMap?.web_results || [];
          break;
        case "chart_data":
          // 新增：处理从联网搜索提取的图表数据
          lastChat.chartData = resultMap?.chart_data || {};
          break;
        case "report":
          if (resultMap?.is_chunk) {
            lastChat.report += resultMap?.content || "";
          } else if (resultMap?.is_complete) {
            lastChat.report = resultMap?.content || lastChat.report;
          }
          break;
        case "error":
          lastChat.error = resultMap?.error || resultMap?.message || "未知错误";
          break;
        case "complete":
          lastChat.loading = false;
          break;
      }
      
      if (finished) {
        lastChat.loading = false;
      }
      
      return newList;
    });
  };

  useEffect(() => {
    if (inputInfoProp.message?.length !== 0) {
      sendKGMessage(inputInfoProp);
    }
  }, [inputInfoProp]);

  // 渲染实体标签
  const renderEntities = (entities: string[]) => {
    if (!entities.length) return null;
    return (
      <div className="flex flex-wrap gap-2 mb-4">
        {entities.map((entity, i) => (
          <span
            key={i}
            className="px-3 py-1 bg-purple-100 text-purple-700 rounded-full text-sm font-medium"
          >
            {entity}
          </span>
        ))}
      </div>
    );
  };

  // 渲染生产商表格
  const renderProducersTable = (producers: any[], entity: string) => {
    if (!producers?.length) return null;
    
    const columns = [
      { title: '企业名称', dataIndex: 'company', key: 'company' },
      { title: '产能(万吨/年)', dataIndex: 'capacity', key: 'capacity',
        render: (val: number) => val?.toFixed(1) || '-' },
      { title: '市场份额', dataIndex: 'market_share', key: 'market_share',
        render: (val: number) => val ? `${(val * 100).toFixed(1)}%` : '-' },
    ];
    
    const dataSource = producers.map((p, i) => ({ ...p, key: i }));
    
    return (
      <div className="mt-4">
        <div className="text-sm text-gray-600 mb-2 font-medium">📊 {entity} 主要生产商</div>
        <Table 
          dataSource={dataSource} 
          columns={columns} 
          size="small" 
          pagination={false}
          className="kg-table"
        />
      </div>
    );
  };

  // 渲染供需饼图
  const SupplyDemandChart = ({ supplyDemand, entity }: { supplyDemand: any, entity: string }) => {
    const chartRef = useRef<HTMLDivElement>(null);
    
    useEffect(() => {
      if (!chartRef.current || !supplyDemand) return;
      
      const chart = echarts.init(chartRef.current);
      const supply = supplyDemand.total_supply || 0;
      const demand = supplyDemand.total_demand || 0;
      
      const option = {
        title: {
          text: `${entity} 供需对比`,
          left: 'center',
          textStyle: { fontSize: 14, color: '#6b21a8' }
        },
        tooltip: { trigger: 'item', formatter: '{b}: {c}万吨 ({d}%)' },
        legend: { bottom: 0, left: 'center' },
        series: [{
          type: 'pie',
          radius: ['40%', '70%'],
          avoidLabelOverlap: false,
          itemStyle: { borderRadius: 10, borderColor: '#fff', borderWidth: 2 },
          label: { show: true, formatter: '{b}\n{c}万吨' },
          data: [
            { value: supply, name: '供给', itemStyle: { color: '#8b5cf6' } },
            { value: demand, name: '需求', itemStyle: { color: '#3b82f6' } }
          ]
        }]
      };
      
      chart.setOption(option);
      
      const handleResize = () => chart.resize();
      window.addEventListener('resize', handleResize);
      
      return () => {
        window.removeEventListener('resize', handleResize);
        chart.dispose();
      };
    }, [supplyDemand, entity]);
    
    return <div ref={chartRef} className="h-[250px] w-full" />;
  };

  // 渲染市场份额柱状图
  const MarketShareChart = ({ producers, entity }: { producers: any[], entity: string }) => {
    const chartRef = useRef<HTMLDivElement>(null);
    
    useEffect(() => {
      if (!chartRef.current || !producers?.length) return;
      
      const chart = echarts.init(chartRef.current);
      const top5 = producers.slice(0, 5);
      
      const option = {
        title: {
          text: `${entity} 产能分布 TOP5`,
          left: 'center',
          textStyle: { fontSize: 14, color: '#6b21a8' }
        },
        tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
        grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
        xAxis: {
          type: 'category',
          data: top5.map(p => p.company?.substring(0, 6) || '未知'),
          axisLabel: { rotate: 15, fontSize: 10 }
        },
        yAxis: { type: 'value', name: '产能(万吨)' },
        series: [{
          type: 'bar',
          data: top5.map(p => p.capacity || 0),
          itemStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: '#8b5cf6' },
              { offset: 1, color: '#6366f1' }
            ]),
            borderRadius: [4, 4, 0, 0]
          },
          label: { show: true, position: 'top', formatter: '{c}' }
        }]
      };
      
      chart.setOption(option);
      
      const handleResize = () => chart.resize();
      window.addEventListener('resize', handleResize);
      
      return () => {
        window.removeEventListener('resize', handleResize);
        chart.dispose();
      };
    }, [producers, entity]);
    
    return <div ref={chartRef} className="h-[280px] w-full" />;
  };

  // 渲染知识图谱数据卡片（增强版：含表格和图表）
  const renderKGData = (kgData: Record<string, any>) => {
    if (!Object.keys(kgData).length) return null;
    
    return (
      <div className="mb-6">
        <div className="flex items-center gap-2 mb-3">
          <span className="px-2 py-1 bg-purple-600 text-white text-xs rounded font-medium">
            知识图谱
          </span>
          <span className="text-gray-600 text-sm">结构化产业链数据</span>
        </div>
        <div className="grid grid-cols-1 gap-4">
          {Object.entries(kgData).map(([entity, data]: [string, any]) => (
            <div key={entity} className="bg-gradient-to-r from-purple-50 to-indigo-50 rounded-xl p-4 border border-purple-100">
              <h4 className="text-lg font-semibold text-purple-800 mb-3 flex items-center gap-2">
                <i className="font_family icon-juli text-purple-600"></i>
                {entity}
              </h4>
              
              {data.error ? (
                <p className="text-red-500 text-sm">{data.error}</p>
              ) : (
                <div className="space-y-4">
                  {/* 供应链标签 */}
                  {data.supply_chain && (
                    <div className="flex flex-wrap gap-2">
                      <span className="text-gray-500 text-sm">供应链:</span>
                      {data.supply_chain.upstream?.map((u: any, i: number) => (
                        <span key={i} className="px-2 py-0.5 bg-blue-100 text-blue-700 rounded text-xs">
                          ↑ {u.name}
                        </span>
                      ))}
                      {data.supply_chain.downstream?.map((d: any, i: number) => (
                        <span key={i} className="px-2 py-0.5 bg-green-100 text-green-700 rounded text-xs">
                          ↓ {d.name}
                        </span>
                      ))}
                    </div>
                  )}
                  
                  {/* 供需数据卡片 */}
                  {data.supply_demand && (
                    <div className="bg-white rounded-lg p-3 shadow-sm">
                      <div className="flex flex-wrap gap-4 text-sm mb-2">
                        <span className="text-gray-600">
                          供给: <strong className="text-purple-700">{data.supply_demand.total_supply}万吨</strong>
                        </span>
                        <span className="text-gray-600">
                          需求: <strong className="text-purple-700">{data.supply_demand.total_demand}万吨</strong>
                        </span>
                        <span className="text-gray-600">
                          供需比: <strong className="text-indigo-700">{data.supply_demand.supply_demand_ratio}</strong>
                        </span>
                        <span className={`font-medium px-2 py-0.5 rounded ${
                          data.supply_demand.status === '供过于求' 
                            ? 'bg-orange-100 text-orange-600' 
                            : 'bg-green-100 text-green-600'
                        }`}>
                          {data.supply_demand.status}
                        </span>
                      </div>
                    </div>
                  )}
                  
                  {/* 图表区域 */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-4">
                    {/* 供需饼图 */}
                    {data.supply_demand && (
                      <div className="bg-white rounded-lg p-3 shadow-sm">
                        <SupplyDemandChart supplyDemand={data.supply_demand} entity={entity} />
                      </div>
                    )}
                    
                    {/* 产能柱状图 */}
                    {data.producers?.length > 0 && (
                      <div className="bg-white rounded-lg p-3 shadow-sm">
                        <MarketShareChart producers={data.producers} entity={entity} />
                      </div>
                    )}
                  </div>
                  
                  {/* 生产商表格 */}
                  {data.producers?.length > 0 && (
                    <div className="bg-white rounded-lg p-3 shadow-sm">
                      {renderProducersTable(data.producers, entity)}
                    </div>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>
    );
  };

  // 渲染从联网搜索提取的图表数据（真实数据）
  const renderChartData = (chartData: Record<string, any>, _entity: string) => {
    if (!chartData || chartData.source === "extraction_failed") return null;
    
    const hasData = chartData.price_data || chartData.capacity_data?.length || chartData.supply_demand;
    if (!hasData) return null;
    
    return (
      <div className="mb-6">
        <div className="flex items-center gap-2 mb-3">
          <span className="px-2 py-1 bg-green-600 text-white text-xs rounded font-medium">
            实时数据
          </span>
          <span className="text-gray-600 text-sm">来源: 联网搜索提取</span>
        </div>
        <div className="bg-gradient-to-r from-green-50 to-emerald-50 rounded-xl p-4 border border-green-100">
          {/* 价格数据 */}
          {chartData.price_data && Object.keys(chartData.price_data).length > 0 && (
            <div className="mb-4">
              <h5 className="text-sm font-medium text-green-800 mb-2">📈 最新价格</h5>
              <div className="flex flex-wrap gap-3">
                {Object.entries(chartData.price_data).map(([chem, data]: [string, any]) => (
                  data?.current && (
                    <div key={chem} className="bg-white rounded-lg px-4 py-2 shadow-sm">
                      <span className="text-gray-600 text-sm">{chem}: </span>
                      <span className="text-green-700 font-bold">{data.current}</span>
                      <span className="text-gray-500 text-xs ml-1">{data.unit || '万元/吨'}</span>
                      {data.trend && (
                        <span className={`ml-2 text-xs px-1.5 py-0.5 rounded ${
                          data.trend === '上涨' ? 'bg-red-100 text-red-600' :
                          data.trend === '下跌' ? 'bg-green-100 text-green-600' :
                          'bg-gray-100 text-gray-600'
                        }`}>
                          {data.trend}
                        </span>
                      )}
                    </div>
                  )
                ))}
              </div>
            </div>
          )}
          
          {/* 供需数据 */}
          {chartData.supply_demand && Object.keys(chartData.supply_demand).length > 0 && (
            <div className="mb-4">
              <h5 className="text-sm font-medium text-green-800 mb-2">⚖️ 供需状况</h5>
              <div className="flex flex-wrap gap-3">
                {Object.entries(chartData.supply_demand).map(([chem, data]: [string, any]) => (
                  data && (
                    <div key={chem} className="bg-white rounded-lg px-4 py-2 shadow-sm">
                      <span className="text-gray-700 font-medium">{chem}: </span>
                      <span className="text-blue-600">供给 {data.supply || 'N/A'}</span>
                      <span className="text-gray-400 mx-1">/</span>
                      <span className="text-purple-600">需求 {data.demand || 'N/A'}</span>
                      <span className="text-gray-500 text-xs ml-1">{data.unit || '万吨'}</span>
                      {data.balance && (
                        <span className={`ml-2 text-xs px-1.5 py-0.5 rounded ${
                          data.balance.includes('过于求') ? 'bg-orange-100 text-orange-600' :
                          data.balance.includes('不应求') ? 'bg-red-100 text-red-600' :
                          'bg-green-100 text-green-600'
                        }`}>
                          {data.balance}
                        </span>
                      )}
                    </div>
                  )
                ))}
              </div>
            </div>
          )}
          
          {/* 产能数据 */}
          {chartData.capacity_data?.length > 0 && (
            <div>
              <h5 className="text-sm font-medium text-green-800 mb-2">🏭 企业产能</h5>
              <div className="flex flex-wrap gap-2">
                {chartData.capacity_data.slice(0, 6).map((item: any, i: number) => (
                  item?.company && (
                    <div key={i} className="bg-white rounded-lg px-3 py-1.5 shadow-sm text-sm">
                      <span className="text-gray-700">{item.company}: </span>
                      <span className="text-indigo-600 font-medium">{item.capacity || 'N/A'}</span>
                      <span className="text-gray-500 text-xs ml-1">{item.unit || '万吨/年'}</span>
                    </div>
                  )
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    );
  };

  // 渲染网络搜索结果
  const renderWebResults = (webResults: any[]) => {
    if (!webResults.length) return null;
    
    return (
      <div className="mb-6">
        <div className="flex items-center gap-2 mb-3">
          <span className="px-2 py-1 bg-blue-600 text-white text-xs rounded font-medium">
            网络搜索
          </span>
          <span className="text-gray-600 text-sm">共 {webResults.length} 条结果</span>
        </div>
        <div className="bg-blue-50 rounded-xl p-4 border border-blue-100 max-h-[300px] overflow-y-auto">
          <div className="space-y-3">
            {webResults.slice(0, 10).map((result, i) => (
              <div key={i} className="border-b border-blue-100 pb-2 last:border-0">
                <a
                  href={result.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-blue-700 hover:text-blue-900 font-medium text-sm flex items-center gap-1"
                >
                  <i className="font_family icon-lianjie text-xs"></i>
                  {result.title}
                </a>
                <p className="text-gray-500 text-xs mt-1 line-clamp-2">
                  {result.snippet}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  };

  // 渲染报告
  const renderReport = (report: string, isLoading: boolean) => {
    if (!report && !isLoading) return null;
    
    return (
      <div className="mb-6">
        <div className="flex items-center gap-2 mb-3">
          <span className="px-2 py-1 bg-gradient-to-r from-purple-600 to-blue-600 text-white text-xs rounded font-medium">
            深度分析报告
          </span>
          {isLoading && <span className="text-gray-500 text-sm animate-pulse">生成中...</span>}
        </div>
        <div className="bg-white rounded-xl p-6 border border-gray-200 shadow-sm">
          <div className="prose prose-sm max-w-none prose-headings:text-gray-800 prose-p:text-gray-600 prose-strong:text-purple-700 prose-li:text-gray-600">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>
              {report}
            </ReactMarkdown>
          </div>
        </div>
      </div>
    );
  };

  // 渲染单个聊天项
  const renderChatItem = (chat: KGChatItem, index: number) => {
    return (
      <div key={index} className="mb-8">
        {/* 用户问题 */}
        <div className="flex justify-end mb-4">
          <div className="max-w-[80%] bg-gradient-to-r from-purple-500 to-indigo-500 text-white px-4 py-3 rounded-2xl rounded-tr-sm shadow-md">
            {chat.query}
          </div>
        </div>
        
        {/* 状态提示 */}
        {chat.loading && chat.status && (
          <div className="flex items-center gap-2 text-gray-500 text-sm mb-4">
            <div className="w-2 h-2 bg-purple-500 rounded-full animate-pulse"></div>
            {chat.status}
          </div>
        )}
        
        {/* 错误信息 */}
        {chat.error && (
          <div className="bg-red-50 border border-red-200 rounded-lg p-4 mb-4">
            <p className="text-red-600 text-sm">{chat.error}</p>
          </div>
        )}
        
        {/* 识别的实体 */}
        {renderEntities(chat.entities)}
        
        {/* 知识图谱数据（产业链结构） */}
        {renderKGData(chat.kgData)}
        
        {/* 从联网搜索提取的图表数据（真实数据） */}
        {chat.chartData && renderChartData(chat.chartData, chat.entities[0] || '')}
        
        {/* 网络搜索结果 */}
        {renderWebResults(chat.webResults)}
        
        {/* 分析报告 */}
        {renderReport(chat.report, chat.loading && !chat.report)}
        
        {/* 加载动画 */}
        {chat.loading && !chat.report && <LoadingDot />}
      </div>
    );
  };

  return (
    <div className="h-full w-full flex justify-center">
      <div className="p-6 flex flex-col flex-1 w-0 max-w-[1000px]">
        {/* 标题栏 */}
        <div className="w-full flex justify-between mb-4">
          <div className="w-full flex items-center pb-2">
            <Logo />
            <div className="overflow-hidden whitespace-nowrap text-ellipsis text-lg font-semibold text-gray-800 mr-3">
              {chatTitle || "知识图谱深度研究"}
            </div>
            <div className="rounded px-2 py-0.5 bg-purple-100 text-purple-700 text-xs font-medium flex items-center gap-1">
              <i className="font_family icon-juli"></i>
              知识图谱
            </div>
          </div>
        </div>
        
        {/* 聊天内容区 */}
        <div
          className="w-full flex-1 overflow-auto no-scrollbar mb-4"
          ref={chatRef}
        >
          {chatList.map((chat, index) => renderChatItem(chat, index))}
        </div>
        
        {/* 输入框 */}
        <GeneralInput
          placeholder={loading ? "正在分析中..." : "输入锂电池产业链相关问题，如：碳酸锂供需分析"}
          showBtn={false}
          size="medium"
          disabled={loading}
          product={product}
          send={(info) => sendKGMessage(info)}
        />
      </div>
    </div>
  );
};

export default KGResearch;
