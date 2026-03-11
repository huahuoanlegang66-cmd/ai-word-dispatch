# ProjectB_Architecture.md

**项目名称**：基于 CrewAI 的云边协同智能工单调度与评估系统  
**文档类型**：MAR (Markdown Architecture Record)  
**版本**：v1.0  
**日期**：2026-03-01  
**前置依赖**：Project A（南宁电信本地化知识蒸馏与边缘部署）已完成  
**状态**：Chief Architect 审批中

------------------------------------------------------------------------

# 1. 项目目标

在 Project A 完成本地 1.5B 蒸馏模型边缘部署的基础上，构建一套**云端驱动、多智能体协同**的智能工单调度系统。

**三大核心目标**：

| # | 目标 | 说明 |
|---|------|------|
| 1 | **云边协同** | 云端大模型 API（DeepSeek/Qwen）承担推理决策，本地仅运行 CrewAI 编排代码与轻量 RAG 检索，彻底释放 1050Ti 算力 |
| 2 | **多智能体工作流** | 基于 CrewAI 声明式框架，编排"分诊客服 → RAG 专家 → 工单调度员"三角色协同流转，覆盖从用户报障到工单派发的端到端流程 |
| 3 | **自动化评测体系** | 构建 Harness Engineering 流水线，基于 Pytest + Ragas + 自定义评估指标，对多智能体系统的准确率、工具调用正确性、工单质量进行批量回归测试 |

**场景锁定**：延续 Project A 范围，仅覆盖南宁电信宽带与弱电排障场景。工单类型限定为：故障报修、现场派单、远程指导三类。

------------------------------------------------------------------------

# 2. 硬件与选型约束

## 2.1 硬件约束矩阵

| 层级 | 硬件 | 约束 | 结论 |
|------|------|------|------|
| **本地** | GTX 1050Ti 4GB | 无法支撑多 Agent 并发推理，单模型推理已占满显存 | **严禁本地 LLM 推理** |
| **云端** | DeepSeek API / Qwen API | 按 token 计费，延迟 200-800ms | 作为全部 Agent 的推理后端 |

## 2.2 技术选型决策

| 决策点 | 选项 A | 选项 B | **决策** | 理由 |
|--------|--------|--------|----------|------|
| Agent 框架 | LangGraph（状态机手写） | CrewAI（声明式编排） | **CrewAI** | 单人开发，拒绝手写状态机；CrewAI 声明式 YAML 可在 30 分钟内完成三角色编排 |
| LLM 后端 | 本地 Ollama 1.5B | 云端 API | **云端 API** | 4GB 显存硬性约束，多 Agent 并发必须上云 |
| RAG 引擎 | LangChain RetrievalQA | CrewAI 内置 Knowledge / 自建轻量 RAG | **自建轻量 RAG** | 基于 ChromaDB + sentence-transformers，本地 CPU 可运行，不吃显存 |
| 评测框架 | 人工抽查 | Pytest + Ragas 自动化 | **Pytest + Ragas** | 必须可回归、可量化、可 CI 集成 |

## 2.3 核心依赖清单

```text
crewai>=0.80.0          # 多智能体编排框架
crewai-tools>=0.14.0    # CrewAI 官方工具集
chromadb>=0.5.0         # 向量数据库（RAG 检索）
sentence-transformers   # Embedding 模型（CPU 运行）
openai>=1.0             # DeepSeek/Qwen API 兼容 OpenAI 协议
ragas>=0.2.0            # RAG 评估框架
pytest>=8.0             # 自动化测试
pydantic>=2.0           # Tool Schema 定义
httpx                   # 异步 HTTP 调用（Mock 接口）
```

------------------------------------------------------------------------

# 3. 总体架构流程

## 3.1 端到端编排流程图

```mermaid
flowchart TD
    subgraph 用户侧
        U[用户报障输入]
    end

    subgraph CrewAI 编排层 - 本地 CPU
        U --> T["🤖 Triage Agent<br/>分诊客服"]
        T -->|分类结果| D{故障类型判定}
        D -->|需要知识查询| R["📚 RAG Expert Agent<br/>知识检索专家"]
        D -->|需要业务操作| S["🔧 Dispatch Agent<br/>工单调度员"]
        R -->|SOP 检索结果| S
        S -->|调用业务工具| TOOLS

        subgraph TOOLS[Agent Skills - 业务工具集]
            T1[查欠费接口<br/>query_arrears]
            T2[Ping 光猫接口<br/>ping_modem]
            T3[查工单历史<br/>query_ticket_history]
            T4[创建工单<br/>create_ticket]
        end

        TOOLS -->|工具返回| S
        S --> O[📋 结构化工单输出]
    end

    subgraph 云端 LLM API
        API["DeepSeek / Qwen API<br/>全部 Agent 推理后端"]
    end

    T -.->|API 调用| API
    R -.->|API 调用| API
    S -.->|API 调用| API

    subgraph Harness 评测层
        O --> EVAL["🧪 自动化评测<br/>Pytest + Ragas"]
        EVAL --> REPORT["📊 评估报告"]
    end

    style API fill:#4a9eff,stroke:#333,color:#fff
    style TOOLS fill:#ff9800,stroke:#333,color:#fff
    style EVAL fill:#4caf50,stroke:#333,color:#fff
```

## 3.2 数据流转说明

| 阶段 | 输入 | 处理者 | 输出 | 关键决策 |
|------|------|--------|------|----------|
| 1. 分诊 | 用户自然语言报障 | Triage Agent | 故障分类标签 + 紧急度 | 是否需要 RAG / 是否需要业务工具 |
| 2. 知识检索 | 故障关键词 | RAG Expert Agent | Top-K SOP 片段 | 检索阈值 ≥ 0.6 才返回 |
| 3. 工具调用 | 结构化参数 | Dispatch Agent → Tools | 业务系统返回值 | Schema 校验 → 调用 → 异常捕获 |
| 4. 工单生成 | 上述全部上下文 | Dispatch Agent | 结构化工单 JSON | 必须包含故障分类、SOP 引用、工具证据 |

------------------------------------------------------------------------

# 4. Multi-Agent 拓扑结构

## 4.1 CrewAI 角色定义

### Agent 1：Triage Agent（分诊客服）

```yaml
role: "南宁电信智能分诊客服"
goal: >
  准确理解用户报障意图，判定故障类型（宽带断网/光猫异常/弱电线路/其他），
  评估紧急程度（P1-P4），并决策后续流转路径（RAG检索 / 工具调用 / 直接应答）。
backstory: >
  你是一位拥有5年南宁电信客服经验的资深坐席，熟悉本地宽带与弱电的常见故障模式。
  你的职责是快速分诊，绝不遗漏关键信息，绝不误判故障类型。
allow_delegation: true
verbose: true
llm: deepseek-chat  # 云端 API
```

### Agent 2：RAG Expert Agent（知识检索专家）

```yaml
role: "南宁电信SOP知识库专家"
goal: >
  根据分诊结果，从本地SOP知识库中检索最相关的排障流程与解决方案，
  返回结构化的SOP片段（含文档来源、步骤编号），供调度员参考。
backstory: >
  你是一位熟读南宁电信全部SOP文档的知识管理专家，能从数百份文档中
  精准定位到最匹配的排障标准操作流程。
allow_delegation: false
verbose: true
llm: deepseek-chat
tools:
  - rag_search_tool  # 挂载 ChromaDB 检索工具
```

### Agent 3：Dispatch Agent（工单调度员）

```yaml
role: "南宁电信智能工单调度员"
goal: >
  综合分诊结果与SOP建议，调用业务系统工具（查欠费、Ping光猫等）获取实时证据，
  生成格式规范的工单JSON，包含：故障分类、紧急度、SOP引用、工具调用证据、
  建议处理方案、是否需要派单上门。
backstory: >
  你是一位经验丰富的工单调度员，你深知一份高质量工单必须包含充足的证据链，
  而非凭空臆断。你严格遵守"无证据不派单"原则。
allow_delegation: false
verbose: true
llm: deepseek-chat
tools:
  - query_arrears_tool
  - ping_modem_tool
  - query_ticket_history_tool
  - create_ticket_tool
```

## 4.2 Task 编排定义

```yaml
tasks:
  - name: triage_task
    description: >
      分析用户报障信息：「{user_input}」，
      输出标准分诊结果，包含故障类型、紧急度、是否建议RAG检索、是否需要工具调用。
    agent: triage_agent
    expected_output: >
      JSON格式：{"fault_type": "...", "priority": "P1-P4",
                  "needs_rag": true/false, "needs_tools": ["tool_name"]}

  - name: rag_search_task
    description: >
      根据分诊结果中的故障类型「{fault_type}」，检索SOP知识库，
      返回Top-3最相关的SOP片段。
    agent: rag_expert_agent
    context:
      - triage_task
    expected_output: >
      JSON数组：[{"doc_id": "...", "title": "...", "content": "...", "score": 0.85}]

  - name: dispatch_task
    description: >
      综合分诊结果和SOP检索结果，调用必要的业务工具获取实时数据，
      生成最终工单。
    agent: dispatch_agent
    context:
      - triage_task
      - rag_search_task
    expected_output: >
      完整工单JSON，包含所有证据链。
```

## 4.3 Crew 编排模式

```python
from crewai import Crew, Process

crew = Crew(
    agents=[triage_agent, rag_expert_agent, dispatch_agent],
    tasks=[triage_task, rag_search_task, dispatch_task],
    process=Process.sequential,   # 顺序执行：分诊 → RAG → 调度
    verbose=True,
    memory=True,                  # 开启短期记忆，上下文在 Task 间流转
    max_rpm=30,                   # 限制每分钟 API 调用次数，控制成本
)

result = crew.kickoff(inputs={"user_input": "我家宽带断了两天了，兴宁区朝阳路"})
```

------------------------------------------------------------------------

# 5. Agent Skills 规范（Tool Schema 设计）

## 5.1 设计理念

每个 Tool 遵循 **Pydantic Schema-First** 原则：

- 入参（Input Schema）和出参（Output Schema）必须通过 `pydantic.BaseModel` 严格定义
- Agent 调用 Tool 前，CrewAI 引擎自动校验入参是否符合 Schema，**不合规则拒绝调用**
- 防止 AI 幻觉导致的"凭空编造参数"问题

## 5.2 Tool 清单

### Tool 1：`query_arrears` — 查欠费接口

**业务场景**：用户报障时，首先排查是否因欠费导致停机。

```python
from crewai.tools import BaseTool
from pydantic import BaseModel, Field

class QueryArrearsInput(BaseModel):
    """查询用户欠费状态的入参"""
    phone_number: str = Field(
        ..., description="用户手机号或宽带账号", pattern=r"^\d{7,11}$"
    )
    area_code: str = Field(
        default="0771", description="区号，默认南宁0771"
    )

class QueryArrearsOutput(BaseModel):
    """查询用户欠费状态的出参"""
    is_arrears: bool = Field(description="是否欠费")
    arrears_amount: float = Field(description="欠费金额（元）")
    last_payment_date: str = Field(description="最近一次缴费日期")
    account_status: str = Field(description="账户状态：normal/suspended/cancelled")

class QueryArrearsTool(BaseTool):
    name: str = "query_arrears"
    description: str = "查询指定用户的欠费状态，用于判断是否因欠费导致宽带停机"
    args_schema: type = QueryArrearsInput

    def _run(self, phone_number: str, area_code: str = "0771") -> dict:
        """Mock 实现 — 企业落地时替换为真实 API 调用"""
        # ====== MOCK START ======
        mock_data = {
            "is_arrears": True,
            "arrears_amount": 58.00,
            "last_payment_date": "2026-01-15",
            "account_status": "suspended"
        }
        return mock_data
        # ====== MOCK END ======
```

### Tool 2：`ping_modem` — Ping 光猫接口

**业务场景**：远程检测用户侧光猫是否在线，判断是线路故障还是设备故障。

```python
class PingModemInput(BaseModel):
    """Ping光猫的入参"""
    modem_ip: str = Field(
        ..., description="光猫管理IP地址", pattern=r"^\d{1,3}(\.\d{1,3}){3}$"
    )
    timeout_seconds: int = Field(
        default=5, description="超时时间（秒）", ge=1, le=30
    )

class PingModemOutput(BaseModel):
    """Ping光猫的出参"""
    is_reachable: bool = Field(description="光猫是否可达")
    latency_ms: float = Field(description="平均延迟（毫秒），不可达时为-1")
    packet_loss_rate: float = Field(description="丢包率（0-1）")
    modem_model: str = Field(description="光猫型号（若可识别）")

class PingModemTool(BaseTool):
    name: str = "ping_modem"
    description: str = "远程Ping用户侧光猫，检测设备在线状态与网络延迟"
    args_schema: type = PingModemInput

    def _run(self, modem_ip: str, timeout_seconds: int = 5) -> dict:
        """Mock 实现"""
        mock_data = {
            "is_reachable": False,
            "latency_ms": -1,
            "packet_loss_rate": 1.0,
            "modem_model": "华为 HG8245H"
        }
        return mock_data
```

### Tool 3：`query_ticket_history` — 查工单历史

**业务场景**：查询用户近期是否有重复报障，避免重复派单，同时获取历史处理方案作为参考。

```python
class QueryTicketHistoryInput(BaseModel):
    """查询工单历史的入参"""
    phone_number: str = Field(
        ..., description="用户手机号或宽带账号"
    )
    days: int = Field(
        default=30, description="查询最近N天的工单", ge=1, le=365
    )

class QueryTicketHistoryOutput(BaseModel):
    """查询工单历史的出参"""
    total_tickets: int = Field(description="历史工单总数")
    recent_tickets: list = Field(
        description="最近工单列表，每条含 ticket_id, fault_type, status, created_at, resolution"
    )
    is_repeat_fault: bool = Field(description="是否为重复故障（30天内同类型≥2次）")

class QueryTicketHistoryTool(BaseTool):
    name: str = "query_ticket_history"
    description: str = "查询用户的历史工单记录，判断是否重复报障"
    args_schema: type = QueryTicketHistoryInput

    def _run(self, phone_number: str, days: int = 30) -> dict:
        """Mock 实现"""
        mock_data = {
            "total_tickets": 2,
            "recent_tickets": [
                {
                    "ticket_id": "TK20260215001",
                    "fault_type": "宽带断网",
                    "status": "已完成",
                    "created_at": "2026-02-15",
                    "resolution": "更换光猫尾纤，恢复正常"
                },
                {
                    "ticket_id": "TK20260228003",
                    "fault_type": "宽带断网",
                    "status": "处理中",
                    "created_at": "2026-02-28",
                    "resolution": None
                }
            ],
            "is_repeat_fault": True
        }
        return mock_data
```

### Tool 4：`create_ticket` — 创建工单

**业务场景**：Agent 完成全部分析后，生成正式工单写入系统。

```python
class CreateTicketInput(BaseModel):
    """创建工单的入参"""
    phone_number: str = Field(..., description="用户手机号")
    fault_type: str = Field(..., description="故障类型：宽带断网/光猫异常/弱电线路/其他")
    priority: str = Field(..., description="紧急度：P1/P2/P3/P4")
    address: str = Field(..., description="用户地址")
    fault_description: str = Field(..., description="故障描述摘要")
    sop_reference: str = Field(default="", description="引用的SOP文档ID")
    evidence: dict = Field(default_factory=dict, description="工具调用证据链")
    suggested_action: str = Field(..., description="建议处理方案")
    needs_onsite: bool = Field(..., description="是否需要上门")

class CreateTicketOutput(BaseModel):
    """创建工单的出参"""
    ticket_id: str = Field(description="工单编号")
    status: str = Field(description="工单状态：created/queued/assigned")
    estimated_response_time: str = Field(description="预计响应时间")

class CreateTicketTool(BaseTool):
    name: str = "create_ticket"
    description: str = "创建正式故障工单，写入工单系统"
    args_schema: type = CreateTicketInput

    def _run(self, **kwargs) -> dict:
        """Mock 实现"""
        import datetime
        mock_data = {
            "ticket_id": f"TK{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}",
            "status": "created",
            "estimated_response_time": "2小时内响应"
        }
        return mock_data
```

------------------------------------------------------------------------

# 6. RAG 知识检索设计

## 6.1 架构定位

RAG 模块运行在**本地 CPU**，不占用显存。负责将南宁电信 SOP 文档向量化存储，并在 RAG Expert Agent 调用时执行语义检索。

## 6.2 技术栈

| 组件 | 选型 | 理由 |
|------|------|------|
| 向量数据库 | ChromaDB | 轻量嵌入式，无需额外服务，本地持久化 |
| Embedding 模型 | `paraphrase-multilingual-MiniLM-L12-v2` | 多语言支持、CPU 推理快（~50ms/query）、Project A 已验证 |
| 文档分块 | RecursiveCharacterTextSplitter | chunk_size=500, overlap=50 |
| 检索策略 | 余弦相似度 Top-K（K=3） | 检索阈值 ≥ 0.6，低于阈值返回"未找到相关SOP" |

## 6.3 SOP 文档入库流程

```mermaid
flowchart LR
    A["SOP Markdown/PDF 文档"] --> B["文档解析<br/>markdown/PyPDF2"]
    B --> C["RecursiveCharacterTextSplitter<br/>chunk_size=500"]
    C --> D["sentence-transformers<br/>Embedding"]
    D --> E["ChromaDB<br/>持久化存储"]
```

## 6.4 文档目录结构

```text
project_b/
├── knowledge_base/
│   ├── sop_docs/                    # 原始 SOP 文档
│   │   ├── SOP_宽带断网排查.md
│   │   ├── SOP_光猫重启流程.md
│   │   ├── SOP_弱电线路检测.md
│   │   └── SOP_欠费停机处理.md
│   ├── chroma_db/                   # ChromaDB 持久化目录
│   └── ingest.py                    # 文档入库脚本
```

## 6.5 检索代码示例

```python
import chromadb
from sentence_transformers import SentenceTransformer

class SOPRetriever:
    def __init__(self, db_path: str = "./knowledge_base/chroma_db"):
        self.client = chromadb.PersistentClient(path=db_path)
        self.collection = self.client.get_collection("nanning_telecom_sop")
        self.embedder = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")

    def search(self, query: str, top_k: int = 3, threshold: float = 0.6) -> list:
        query_embedding = self.embedder.encode(query).tolist()
        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k
        )
        # 过滤低于阈值的结果
        filtered = []
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0]
        ):
            score = 1 - dist  # ChromaDB 返回距离，转换为相似度
            if score >= threshold:
                filtered.append({
                    "content": doc,
                    "source": meta.get("source", "unknown"),
                    "score": round(score, 4)
                })
        return filtered if filtered else [{"content": "未找到相关SOP文档", "score": 0}]
```

## 6.6 CrewAI Tool 封装

```python
from crewai.tools import BaseTool

class RAGSearchTool(BaseTool):
    name: str = "rag_search"
    description: str = "从南宁电信SOP知识库中检索与故障相关的标准操作流程"

    def _run(self, query: str) -> str:
        retriever = SOPRetriever()
        results = retriever.search(query)
        return str(results)
```

------------------------------------------------------------------------

# 7. Harness Engineering 自动化评测体系

> **本章为核心亮点章节。** 一个不可测试的 AI 系统是不可交付的。

## 7.1 评测体系总览

```mermaid
flowchart TD
    subgraph 测试集构造
        TC1["人工标注 Golden Dataset<br/>50+ 条标准问答对"] --> TC2["包含：输入、期望故障分类、<br/>期望工具调用、期望工单字段"]
    end

    subgraph 自动化流水线
        TC2 --> R1["Pytest 驱动<br/>批量执行 Crew"]
        R1 --> R2["结果收集<br/>actual vs expected"]
        R2 --> R3["Ragas 评估<br/>Faithfulness / Relevancy"]
        R2 --> R4["自定义指标<br/>分诊准确率 / 工具调用正确率"]
    end

    subgraph 报告输出
        R3 --> RPT["📊 eval_report.json"]
        R4 --> RPT
        RPT --> DASH["Markdown 可视化报告"]
    end

    style TC1 fill:#ff9800,stroke:#333,color:#fff
    style R1 fill:#4a9eff,stroke:#333,color:#fff
    style RPT fill:#4caf50,stroke:#333,color:#fff
```

## 7.2 Golden Dataset 构造规范

每条测试用例为一个 JSON 对象，存储在 `tests/golden_dataset.jsonl` 中：

```json
{
  "test_id": "TC001",
  "category": "宽带断网",
  "user_input": "我是兴宁区朝阳路的用户，宽带已经断了两天了，电话是13907710001",
  "expected": {
    "triage": {
      "fault_type": "宽带断网",
      "priority": "P2",
      "needs_rag": true,
      "needs_tools": ["query_arrears", "ping_modem"]
    },
    "tools_called": ["query_arrears", "ping_modem", "query_ticket_history"],
    "ticket": {
      "fault_type": "宽带断网",
      "needs_onsite": true,
      "has_sop_reference": true,
      "has_evidence": true
    }
  }
}
```

**数据集规模要求**：

| 指标 | 最低要求 | 目标 |
|------|----------|------|
| 总条数 | 50 | 100 |
| 故障类型覆盖 | 宽带断网、光猫异常、弱电线路 各≥10条 | 每类≥25条 |
| 边界用例 | ≥10条（模糊描述、信息不全、非目标场景） | ≥20条 |

## 7.3 Pytest 自动化测试框架

### 目录结构

```text
tests/
├── conftest.py                  # 全局 fixture（Crew 初始化、Mock 配置）
├── golden_dataset.jsonl         # 标准测试集
├── test_triage.py               # 分诊准确率测试
├── test_tool_calling.py         # 工具调用正确性测试
├── test_ticket_quality.py       # 工单质量测试
├── test_e2e.py                  # 端到端集成测试
├── eval/
│   ├── metrics.py               # 自定义评估指标
│   ├── ragas_eval.py            # Ragas 评估脚本
│   └── report_generator.py      # 报告生成器
└── reports/
    └── eval_report_YYYYMMDD.md  # 输出报告
```

### 核心测试用例

```python
# tests/test_triage.py
import pytest
import json

@pytest.fixture
def golden_dataset():
    with open("tests/golden_dataset.jsonl", "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]

@pytest.fixture
def crew():
    """初始化 CrewAI Crew 实例"""
    from src.crew import build_crew
    return build_crew()

class TestTriageAccuracy:
    """分诊 Agent 准确率测试"""

    def test_fault_type_classification(self, golden_dataset, crew):
        """验证故障类型分类准确率 ≥ 85%"""
        correct = 0
        total = len(golden_dataset)

        for case in golden_dataset:
            result = crew.kickoff(inputs={"user_input": case["user_input"]})
            triage_output = extract_triage_from_result(result)

            if triage_output.get("fault_type") == case["expected"]["triage"]["fault_type"]:
                correct += 1

        accuracy = correct / total
        assert accuracy >= 0.85, f"分诊准确率 {accuracy:.2%} 低于阈值 85%"

    def test_priority_assignment(self, golden_dataset, crew):
        """验证紧急度判定准确率 ≥ 80%"""
        correct = 0
        total = len(golden_dataset)

        for case in golden_dataset:
            result = crew.kickoff(inputs={"user_input": case["user_input"]})
            triage_output = extract_triage_from_result(result)

            if triage_output.get("priority") == case["expected"]["triage"]["priority"]:
                correct += 1

        accuracy = correct / total
        assert accuracy >= 0.80, f"紧急度准确率 {accuracy:.2%} 低于阈值 80%"
```

```python
# tests/test_tool_calling.py
class TestToolCalling:
    """工具调用正确性测试"""

    def test_correct_tools_selected(self, golden_dataset, crew):
        """验证 Agent 选择了正确的工具（Precision ≥ 80%）"""
        precision_scores = []

        for case in golden_dataset:
            result = crew.kickoff(inputs={"user_input": case["user_input"]})
            actual_tools = extract_tools_called(result)
            expected_tools = set(case["expected"]["tools_called"])

            if actual_tools:
                precision = len(actual_tools & expected_tools) / len(actual_tools)
                precision_scores.append(precision)

        avg_precision = sum(precision_scores) / len(precision_scores)
        assert avg_precision >= 0.80, f"工具选择精确率 {avg_precision:.2%} 低于 80%"

    def test_no_hallucinated_tools(self, golden_dataset, crew):
        """验证 Agent 不会调用不存在的工具"""
        valid_tools = {"query_arrears", "ping_modem", "query_ticket_history", "create_ticket", "rag_search"}

        for case in golden_dataset:
            result = crew.kickoff(inputs={"user_input": case["user_input"]})
            actual_tools = extract_tools_called(result)

            hallucinated = actual_tools - valid_tools
            assert not hallucinated, f"幻觉工具调用: {hallucinated}"
```

```python
# tests/test_ticket_quality.py
class TestTicketQuality:
    """工单质量测试"""

    def test_ticket_completeness(self, golden_dataset, crew):
        """验证工单必填字段完整率 = 100%"""
        required_fields = ["fault_type", "priority", "address",
                          "fault_description", "suggested_action", "needs_onsite"]

        for case in golden_dataset:
            result = crew.kickoff(inputs={"user_input": case["user_input"]})
            ticket = extract_ticket(result)

            for field in required_fields:
                assert field in ticket, f"工单缺失必填字段: {field}"
                assert ticket[field] is not None, f"工单字段为空: {field}"

    def test_evidence_chain(self, golden_dataset, crew):
        """验证工单包含工具调用证据链"""
        for case in golden_dataset:
            if case["expected"]["ticket"]["has_evidence"]:
                result = crew.kickoff(inputs={"user_input": case["user_input"]})
                ticket = extract_ticket(result)

                assert "evidence" in ticket, "工单缺少证据链"
                assert len(ticket["evidence"]) > 0, "证据链为空"
```

## 7.4 Ragas 评估集成

```python
# tests/eval/ragas_eval.py
from ragas import evaluate
from ragas.metrics import faithfulness, answer_relevancy, context_precision
from datasets import Dataset

def run_ragas_evaluation(results: list[dict]) -> dict:
    """
    对 RAG Expert Agent 的检索质量进行 Ragas 评估。

    results 格式:
    [
        {
            "question": "用户报障原文",
            "answer": "Agent 最终回复",
            "contexts": ["检索到的SOP片段1", "检索到的SOP片段2"],
            "ground_truth": "标准答案"
        }
    ]
    """
    dataset = Dataset.from_list(results)

    eval_result = evaluate(
        dataset=dataset,
        metrics=[
            faithfulness,        # 回复是否忠于检索内容（不瞎编）
            answer_relevancy,    # 回复与问题的相关性
            context_precision,   # 检索精度
        ],
    )
    return eval_result.to_pandas().to_dict()
```

## 7.5 评估指标汇总

| 指标类别 | 指标名称 | 计算方式 | 达标线 | 严重度 |
|----------|----------|----------|--------|--------|
| **分诊** | 故障分类准确率 | correct / total | ≥ 85% | 🔴 阻塞 |
| **分诊** | 紧急度判定准确率 | correct / total | ≥ 80% | 🟡 警告 |
| **工具** | 工具选择精确率 | TP / (TP + FP) | ≥ 80% | 🔴 阻塞 |
| **工具** | 工具选择召回率 | TP / (TP + FN) | ≥ 75% | 🟡 警告 |
| **工具** | 幻觉工具调用数 | 不存在的工具被调用次数 | = 0 | 🔴 阻塞 |
| **RAG** | Faithfulness (Ragas) | 回复忠于上下文程度 | ≥ 0.80 | 🟡 警告 |
| **RAG** | Context Precision (Ragas) | 检索精度 | ≥ 0.75 | 🟡 警告 |
| **工单** | 必填字段完整率 | 非空必填字段 / 总必填字段 | = 100% | 🔴 阻塞 |
| **工单** | 证据链覆盖率 | 有证据工单 / 需要证据工单 | ≥ 90% | 🟡 警告 |

## 7.6 CI 流水线集成（本地执行）

```bash
# 一键运行全量评测
pytest tests/ -v --tb=short --json-report --json-report-file=tests/reports/raw_result.json

# 生成可视化报告
python tests/eval/report_generator.py \
    --input tests/reports/raw_result.json \
    --output tests/reports/eval_report_$(date +%Y%m%d).md
```

**报告模板输出示例**：

```markdown
# 自动化评测报告 — 2026-03-01

## 总览
| 指标 | 结果 | 状态 |
|------|------|------|
| 分诊准确率 | 88.0% | ✅ PASS |
| 工具精确率 | 82.5% | ✅ PASS |
| 幻觉工具数 | 0 | ✅ PASS |
| 工单完整率 | 100% | ✅ PASS |
| Ragas Faithfulness | 0.83 | ✅ PASS |

## 结论
全部阻塞指标通过，系统可进入 UAT 阶段。
```

------------------------------------------------------------------------

# 8. 风险备案

| # | 风险 | 概率 | 影响 | 应对策略 |
|---|------|------|------|----------|
| 1 | **云端 API 延迟 > 3s** | 中 | 用户体验下降，工单生成超时 | ① 设置 API 超时（10s），超时后降级为模板化应答 ② 对 DeepSeek/Qwen 配置双 API Key 负载均衡 ③ 非关键 Agent（RAG Expert）可降级使用更快的小模型 API |
| 2 | **AI 幻觉调用错误工具** | 中 | 查询错误数据，工单包含虚假证据 | ① Pydantic Schema 强校验，入参不合规则拒绝执行 ② Tool 白名单机制：Agent 仅可访问已注册的工具 ③ 自动化测试中设 "幻觉工具调用数 = 0" 为阻塞指标 |
| 3 | **AI 幻觉编造工具返回值** | 低 | Agent 不调用工具而"编造"结果 | ① 在 Agent Backstory 中显式声明"无证据不派单"原则 ② 工单质量测试强制校验 evidence 字段非空 ③ 日志审计：记录每次工具实际调用与返回值 |
| 4 | **云端 API 账单失控** | 低 | 预算超支 | ① CrewAI `max_rpm=30` 限速 ② 设置 API 月度预算告警（如 ¥200/月） ③ 测试环境使用更便宜的模型（如 DeepSeek-V2-Lite） |
| 5 | **RAG 检索召回率低** | 中 | Agent 获取不到相关 SOP，工单质量下降 | ① 调整 chunk_size（500→300）提高检索粒度 ② 添加关键词混合检索（BM25 + 向量）作为 fallback ③ 定期人工审查 SOP 文档覆盖率，补充缺失场景 |
| 6 | **CrewAI 框架版本不兼容** | 低 | 升级后 API 破坏性变更 | ① 锁定 `crewai>=0.80.0,<1.0.0` 版本范围 ② 建立 requirements.txt 版本锁定 ③ 升级前先跑全量评测回归 |

------------------------------------------------------------------------

# 附录 A：项目目录结构

```text
project_b/
├── src/
│   ├── agents/
│   │   ├── triage_agent.py          # 分诊客服 Agent
│   │   ├── rag_expert_agent.py      # RAG 检索专家 Agent
│   │   └── dispatch_agent.py        # 工单调度员 Agent
│   ├── tools/
│   │   ├── query_arrears.py         # 查欠费工具
│   │   ├── ping_modem.py            # Ping光猫工具
│   │   ├── query_ticket_history.py  # 查工单历史工具
│   │   ├── create_ticket.py         # 创建工单工具
│   │   └── rag_search.py            # RAG 检索工具
│   ├── crew.py                      # Crew 编排主入口
│   └── config.py                    # 配置（API Key、模型选择等）
├── knowledge_base/
│   ├── sop_docs/                    # SOP 原始文档
│   ├── chroma_db/                   # 向量数据库
│   └── ingest.py                    # 文档入库脚本
├── tests/
│   ├── conftest.py
│   ├── golden_dataset.jsonl
│   ├── test_triage.py
│   ├── test_tool_calling.py
│   ├── test_ticket_quality.py
│   ├── test_e2e.py
│   └── eval/
│       ├── metrics.py
│       ├── ragas_eval.py
│       └── report_generator.py
├── requirements.txt
├── .env                             # API Keys（不入库）
├── .gitignore
└── README.md
```

------------------------------------------------------------------------

# 附录 B：变更记录

| 版本 | 日期 | 变更内容 |
|------|------|----------|
| v1.0 | 2026-03-01 | 初稿：完成全部 8 章节 + 2 附录 |

------------------------------------------------------------------------

> **Chief Architect 审批状态**：⏳ 待审批  
> **下一步**：审批通过后进入 Agent Skills 开发阶段（优先实现 Mock 工具 + 分诊 Agent）
