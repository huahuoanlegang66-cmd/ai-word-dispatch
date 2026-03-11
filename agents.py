"""
agents.py — CrewAI Agent 定义（MVP：分诊客服 + 工单调度员）
LLM 配置全部从 .env 环境变量读取，不硬编码 Key。
crewai 0.100+ 使用原生 LLM 类（基于 litellm），不再依赖 langchain_openai。
"""
import os

from dotenv import load_dotenv
from crewai import Agent, LLM

from tools import (
    QueryArrearsTool,
    PingModemTool,
    QueryTicketHistoryTool,
    CreateTicketTool,
)

# 加载 .env
load_dotenv()

# ──────────────────────────────────────────────
# LLM 实例（全部 Agent 共用）
# 使用 crewai 原生 LLM 类，底层为 litellm
# 模型名称以 "openai/" 前缀告知 litellm 使用 OpenAI 兼容协议
# ──────────────────────────────────────────────
_model = os.getenv("OPENAI_MODEL_NAME", "gpt-4o-mini")
_api_base = os.getenv("OPENAI_API_BASE", "https://api.agicto.cn/v1")
_api_key = os.getenv("OPENAI_API_KEY", "")

llm = LLM(
    model=f"openai/{_model}",
    api_base=_api_base,
    api_key=_api_key,
    temperature=0.1,
)

# ──────────────────────────────────────────────
# 工具实例化
# ──────────────────────────────────────────────
query_arrears_tool = QueryArrearsTool()
ping_modem_tool = PingModemTool()
query_ticket_history_tool = QueryTicketHistoryTool()
create_ticket_tool = CreateTicketTool()

# ──────────────────────────────────────────────
# Agent 1: 分诊客服
# ──────────────────────────────────────────────
triage_agent = Agent(
    role="南宁电信智能分诊客服",
    goal=(
        "准确理解用户报障意图，判定故障类型（宽带断网/光猫异常/弱电线路/其他）"
        "和紧急度（P1-P4），并输出结构化 JSON 分诊结果。"
        "P1=核心业务中断需1小时响应，P2=严重影响需4小时，"
        "P3=一般故障需24小时，P4=轻微问题需72小时。"
    ),
    backstory=(
        "你是一位拥有 5 年南宁电信客服经验的资深坐席，"
        "熟悉本地宽带与光猫的所有常见故障模式。"
        "你的强项是从用户模糊的描述中快速提取关键信息，精准分诊，从不遗漏细节。"
        "你只负责分诊判断，不直接处理问题，不调用任何工具。"
    ),
    llm=llm,
    allow_delegation=False,
    verbose=True,
    tools=[],  # 分诊客服不使用工具
)

# ──────────────────────────────────────────────
# Agent 2: 工单调度员
# ──────────────────────────────────────────────
dispatch_agent = Agent(
    role="南宁电信智能工单调度员",
    goal=(
        "根据分诊结果，调用必要的业务工具获取实时证据，"
        "生成格式规范的结构化工单 JSON。"
        "严格遵守'无证据不派单'原则：必须先调用查欠费和Ping光猫工具取证，"
        "再根据证据决定是否创建工单。"
        "最终输出必须包含 fault_type、priority、address、"
        "fault_description、evidence（工具调用证据）、"
        "suggested_action、needs_onsite、ticket_id。"
    ),
    backstory=(
        "你是一位经验丰富的南宁电信工单调度员，深知一份高质量工单"
        "必须有充足的证据链支撑，不允许任何凭空臆断。"
        "你的每一个调度决策都经得起系统审计。"
    ),
    llm=llm,
    allow_delegation=False,
    verbose=True,
    tools=[
        query_arrears_tool,
        ping_modem_tool,
        query_ticket_history_tool,
        create_ticket_tool,
    ],
)

# ──────────────────────────────────────────────
# v1.3 新增：Agent 3: RAG 知识库专家
# ──────────────────────────────────────────────
from rag_tool import RAGSearchTool   # noqa: E402 — 必须在此处导入，避免循环依赖

rag_search_tool = RAGSearchTool()

rag_expert_agent = Agent(
    role="南宁电信SOP知识库专家",
    goal=(
        "根据故障关键词，从本地SOP知识库中检索最相关的排障流程，"
        "返回结构化SOP内容供调度员参考。"
    ),
    backstory=(
        "你是一位熟读南宁电信全部SOP文档的知识管理专家，"
        "能从知识库中精准定位最匹配的排障标准操作流程。"
        "你只返回检索到的内容，绝不自行编造SOP步骤。"
    ),
    tools=[rag_search_tool],
    allow_delegation=False,
    verbose=True,
    llm=llm,
)
