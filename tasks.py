"""
tasks.py — CrewAI Task 定义（分诊任务 + 调度任务）
顺序执行：triage_task → dispatch_task
"""
from crewai import Task
from agents import triage_agent, dispatch_agent, rag_expert_agent

# ──────────────────────────────────────────────
# Task 1: 分诊任务
# ──────────────────────────────────────────────
triage_task = Task(
    description=(
        "用户报障信息如下：\n\n"
        "「{user_input}」\n\n"
        "请完成以下分析：\n"
        "1. 识别故障类型：宽带断网 / 光猫异常 / 弱电线路 / 其他\n"
        "2. 评估紧急度：P1（核心中断/1h响应）/ P2（严重/4h）/ P3（一般/24h）/ P4（轻微/72h）\n"
        "3. 提取用户地址（若有）\n"
        "4. 提取用户手机号或账号（若有）\n"
        "5. 列出建议调度员调用的工具（如 query_arrears、ping_modem、query_ticket_history）\n\n"
        "⚠️ 只做分析判断，不调用任何工具。"
    ),
    expected_output=(
        "严格按以下 JSON 格式输出，不允许有额外文字：\n"
        "{\n"
        '  "fault_type": "宽带断网|光猫异常|弱电线路|其他",\n'
        '  "priority": "P1|P2|P3|P4",\n'
        '  "address": "用户地址或null",\n'
        '  "phone_number": "手机号或null",\n'
        '  "needs_tools": ["tool_name1", "tool_name2"],\n'
        '  "triage_reason": "分诊理由简述"\n'
        "}"
    ),
    agent=triage_agent,
)

# ──────────────────────────────────────────────
# Task 2: 调度任务
# ──────────────────────────────────────────────
dispatch_task = Task(
    description=(
        "你已获得分诊客服的分析结果（见上下文）。\n\n"
        "请按以下步骤执行：\n"
        "1. 读取分诊结果中的 fault_type、priority、phone_number、needs_tools\n"
        "2. 若 needs_tools 中包含 query_arrears，调用 query_arrears 工具（使用提取的手机号）\n"
        "3. 若 needs_tools 中包含 ping_modem，调用 ping_modem 工具（使用默认IP 192.168.1.1）\n"
        "4. 若 needs_tools 中包含 query_ticket_history，调用该工具查询历史工单\n"
        "5. 综合所有工具返回的证据，判断是否需要上门\n"
        "6. 调用 create_ticket 工具创建正式工单\n"
        "7. 输出最终结构化工单报告\n\n"
        "⚠️ 严格遵守'无证据不派单'原则，必须先取证再创建工单。"
    ),
    expected_output=(
        "输出完整的工单报告，格式如下：\n"
        "{\n"
        '  "ticket_id": "TK...",\n'
        '  "fault_type": "故障类型",\n'
        '  "priority": "P1|P2|P3|P4",\n'
        '  "address": "用户地址",\n'
        '  "fault_description": "故障现象描述",\n'
        '  "evidence": {\n'
        '    "arrears": "查欠费结果摘要",\n'
        '    "modem_ping": "Ping光猫结果摘要",\n'
        '    "ticket_history": "历史工单摘要"\n'
        "  },\n"
        '  "suggested_action": "建议处理方案（具体步骤）",\n'
        '  "needs_onsite": true|false,\n'
        '  "estimated_response": "预计响应时间"\n'
        "}"
    ),
    agent=dispatch_agent,
    context=[triage_task],   # 待 rag_search_task 定义后在下方重新赋値
)

# ──────────────────────────────────────────────
# v1.3 新增：Task 3: RAG 知识检索任务
# ──────────────────────────────────────────────
rag_search_task = Task(
    description=(
        "根据分诊结果中的故障类型，在SOP知识库中检索最相关的排障流程。\n"
        "检索关键词从以下用户报障信息中提取：{user_input}"
    ),
    expected_output="返回 Top-2 最相关SOP文档内容，包含来源文件名和完整步骤",
    agent=rag_expert_agent,
    context=[triage_task],
)

# v1.3: dispatch_task 需要 rag_search_task 的上下文，
# 在 rag_search_task 定义完成后进行后置赋値，避免前向引用错误
dispatch_task.context = [triage_task, rag_search_task]
