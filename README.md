# 🔧 南宁电信宽带智能排障调度系统

基于 CrewAI 的多智能体工单调度系统，覆盖从用户报障到工单派发的端到端流程。

## 项目亮点

- **多智能体协同**：分诊客服 → RAG知识库专家 → 工单调度员，3个Agent顺序流转
- **本地RAG检索**：ChromaDB + 关键词检索，对接南宁电信私有SOP知识库
- **PII数据脱敏**：用户手机号和门牌号在进入云端LLM前自动脱敏
- **生产级防御**：Tenacity自动重试（最多3次），API异常不崩溃
- **工单持久化**：每条工单自动追加写入ticket_log.jsonl
- **自动化评测**：Pytest 5项质量测试，100%通过率，自动生成Markdown评测报告
- **可视化界面**：Gradio Web界面，支持一键诊断与工单展示

## 技术栈

| 层级 | 技术 |
|------|------|
| 多智能体框架 | CrewAI |
| LLM后端 | OpenAI API（兼容中转） |
| RAG检索 | ChromaDB + 关键词匹配 |
| 数据校验 | Pydantic v2 |
| Web界面 | Gradio 6.x |
| 防御层 | Tenacity |
| 自动化测试 | Pytest + pytest-json-report |

## 系统架构
```
用户报障输入
    ↓ PII脱敏
分诊客服 Agent（故障分类 + 优先级判定）
    ↓
RAG专家 Agent（SOP知识库检索）
    ↓
调度员 Agent（调用工具 + 生成工单）
    ↓
结构化工单输出 → ticket_log.jsonl
```

## 项目版本演进

| 版本 | 内容 |
|------|------|
| v1.0 | 核心引擎：2-Agent + 4个Mock工具跑通 |
| v1.1 | Gradio可视化界面 + PII脱敏层 |
| v1.2 | Tenacity重试 + 工单持久化 + 脱敏校验兼容 |
| v1.3 | RAG Expert第三Agent + ChromaDB知识库 |
| v1.4 | Pytest自动化评测 + Markdown评测报告 |

## 快速启动
```bash
# 1. 克隆项目
git clone https://github.com/你的用户名/ai_word.git
cd ai_word

# 2. 创建虚拟环境
python -m venv venv
venv\Scripts\activate

# 3. 安装依赖
pip install -r requirements.txt

# 4. 配置环境变量
cp .env.example .env
# 编辑 .env 填入你的 API Key

# 5. 初始化知识库
python knowledge_base/ingest.py

# 6. 启动Web界面
python app.py
```

访问 http://127.0.0.1:7860

## 评测结果

详见 [tests/reports/eval_report.md](tests/reports/eval_report.md)

| 测试类别 | 通过率 | 状态 |
|----------|--------|------|
| 工单必填字段完整性 | 100% | ✅ |
| 故障分类有效性 | 100% | ✅ |
| 优先级合法性 | 100% | ✅ |
| 证据链完整性 | 100% | ✅ |
| 派单字段合法性 | 100% | ✅ |

## 目录结构
```
ai_word/
├── agents.py           # 3个Agent定义
├── tasks.py            # 3个Task定义
├── tools.py            # 4个Mock业务工具
├── rag_tool.py         # RAG检索工具
├── app.py              # Gradio Web界面
├── main.py             # 终端入口备份
├── knowledge_base/     # SOP知识库
│   ├── sop_docs/       # SOP原始文档
│   └── chroma_db/      # 向量数据库
├── tests/              # 自动化测试
│   ├── test_cases.py
│   ├── conftest.py
│   └── reports/        # 评测报告
└── requirements.txt
```
