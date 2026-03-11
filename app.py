"""
app.py — 南宁电信宽带智能排障调度系统 v1.2 防御层
Gradio Web UI + PII 脱敏 + tool_phone 占位符 + Tenacity 重试 + 工单持久化

【架构约束】
- 不修改 tools.py / agents.py / tasks.py / main.py
- main.py 保留为纯终端备份
- 本文件是唯一新增文件
"""
import os
import re
import json
import traceback
from datetime import datetime
from typing import Tuple

from dotenv import load_dotenv

# 必须在 import crewai 之前加载环境变量
load_dotenv()

import openai
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    RetryCallState,
)
import gradio as gr
from crewai import Crew, Process
from agents import triage_agent, dispatch_agent, rag_expert_agent
from tasks import triage_task, rag_search_task, dispatch_task


# ──────────────────────────────────────────────
# 任务一：PII 脱敏 + tool_phone 占位符提取
# ──────────────────────────────────────────────
def mask_pii(text: str) -> Tuple[str, str]:
    """
    对用户输入进行 PII 脱敏，传入 CrewAI 前必须调用。
    返回 (masked_text, tool_phone)

    脱敏规则：
    1. 手机号（1开头 11 位数字）→ "139****XXXX"（保留后4位）
    2. 详细门牌号（X栈/X单元/X号/X室/X楼 等）→ "***"

    tool_phone 规则：
    - 若检测到手机号，提取其后 4 位，拼接为 "1390000XXXX"（纯数字，通过 Pydantic 校验）
    - 若未检测到手机号，返回默认占位号 "13900000000"
    """
    original_len = len(text)
    tool_phone = "13900000000"   # 默认占位号

    # 规则 1：手机号脱敏，同时提取占位号
    def mask_phone(m: re.Match) -> str:
        num = m.group(0)
        nonlocal tool_phone
        tool_phone = f"1390000{num[-4:]}"   # 纯数字，11 位，通过 \d{7,11} 校验
        return f"139****{num[-4:]}"

    text = re.sub(r"1[3-9]\d{9}", mask_phone, text)

    # 规则 2：详细门牌号脱敏
    patterns = [
        r"\d{1,4}\s*[栋幢]\s*\d{1,4}\s*[单元号室楼层]?",   # X栋X单元 / X栋X号
        r"\d{1,4}\s*单元\s*\d{1,4}\s*[号室楼]?",                   # X单元X号
        r"\d{1,4}\s*[号室楼层弄巷]",                              # X号 / X室 / X楼
    ]
    for pat in patterns:
        text = re.sub(pat, "***", text)

    # 终端寡计日志
    print(f"[PII脱敏] 原始长度={original_len} 脱敏后={text}")
    print(f"[工具占位号] tool_phone={tool_phone}")

    return text, tool_phone


# ──────────────────────────────────────────────
# CrewAI Crew（每次调用复用同一实例）
# ──────────────────────────────────────────────
crew = Crew(
    agents=[triage_agent, rag_expert_agent, dispatch_agent],
    tasks=[triage_task, rag_search_task, dispatch_task],
    process=Process.sequential,
    verbose=True,
    # max_rpm 不设置 — 本地测试环境，避免阻塞等待导致 API 超时
)


# ──────────────────────────────────────────────
# 任务二：Tenacity 重试包装器
# ──────────────────────────────────────────────
def _before_retry_log(retry_state: RetryCallState) -> None:
    """Tenacity 每次重试前的回调，在终端打印详情。"""
    n = retry_state.attempt_number
    exc = retry_state.outcome.exception() if retry_state.outcome else "unknown"
    print(f"[Retry] 第{n}次重试，原因：{type(exc).__name__}: {exc}")


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=2, max=10),
    retry=retry_if_exception_type(
        (openai.APIConnectionError, openai.APITimeoutError, openai.RateLimitError)
    ),
    before_sleep=_before_retry_log,
    reraise=True,
)
def run_crew_with_retry(inputs: dict):
    """
    封装 crew.kickoff，针对瞬时 API 错误（连接超时、限流）自动重试最多 3 次。
    3 次全部失败后 reraise=True 让异常向上抛出，由 Gradio try/except 捕获。
    """
    return crew.kickoff(inputs=inputs)


# ──────────────────────────────────────────────
# 任务三：工单持久化
# ──────────────────────────────────────────────
LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ticket_log.jsonl")


def save_ticket_log(masked_input: str, result: str) -> None:
    """将工单追加写入 ticket_log.jsonl，每行一条 JSON。"""
    record = {
        "timestamp": datetime.now().isoformat(),
        "masked_input": masked_input,
        "result": result,
    }
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"[工单已保存] ticket_log.jsonl 新增1条记录")

# ──────────────────────────────────────────────
# 核心处理函数（绑定到 Gradio 按钮）
# ──────────────────────────────────────────────
def handle_dispatch(user_input: str):
    """
    处理用户报障输入：脱敏 → 提取 tool_phone → CrewAI → 持久化 → 格式化输出
    返回値：(脱敏预览, 工单结果)
    """
    if not user_input or not user_input.strip():
        return "(输入为空，未发送)", "⚠️ 请输入报障信息后再点击调度按鈕。"

    # Step 1: PII 脱敏 + 提取 tool_phone
    masked_text, tool_phone = mask_pii(user_input.strip())

    # Step 2: 调用 CrewAI（启用 Tenacity 重试）
    try:
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 开始调度任务...")
        result = run_crew_with_retry(inputs={
            "user_input": masked_text,
            "tool_phone": tool_phone,
        })

        # Step 3: 提取原始字符串
        raw = result.raw if hasattr(result, "raw") else str(result)

        # Step 4: 尝试解析 JSON 并格式化
        try:
            if "```json" in raw:
                raw = raw.split("```json")[1].split("```")[0].strip()
            elif "```" in raw:
                raw = raw.split("```")[1].split("```")[0].strip()

            parsed = json.loads(raw)
            formatted = json.dumps(parsed, ensure_ascii=False, indent=2)
            ticket_id = parsed.get("ticket_id", "未知")
            output = f"✅ 工单创建成功 — {ticket_id}\n\n{formatted}"
        except (json.JSONDecodeError, IndexError):
            output = f"📋 Agent 输出：\n\n{raw}"

        # Step 5: 持久化工单（仅在工单成功时写入）
        save_ticket_log(masked_text, raw)

        print(f"[{datetime.now().strftime('%H:%M:%S')}] 调度完成")
        return masked_text, output

    except Exception as e:
        err_detail = traceback.format_exc()
        print(f"[ERROR] {err_detail}")
        error_msg = (
            f"❌ 调度执行失败\n\n"
            f"错误类型：{type(e).__name__}\n"
            f"错误信息：{str(e)}\n\n"
            f"--- 详细堆栈 ---\n{err_detail}"
        )
        return masked_text, error_msg


# ──────────────────────────────────────────────
# Gradio 界面构建
# ──────────────────────────────────────────────
PLACEHOLDER = (
    "示例：\n"
    "我家在青秀区民族大道188号，网突然断了，光猫上的 LOS 灯一直在闪红灯，"
    "好像前几天收到了欠费短信。我的手机号是 13907710001。"
)

with gr.Blocks(
    title="南宁电信宽带智能排障调度系统",
) as app:

    # ── 页面标题 ──
    with gr.Row(elem_id="title-row"):
        gr.Markdown(
            "# 🔧 南宁电信宽带智能排障调度系统\n"
            "**MVP v1.1** · 基于 CrewAI 多智能体编排 · 云端 API 驱动"
        )

    gr.Markdown(
        "ℹ️ 手机号与门牌号将在发送前自动脱敏，原始信息不进入大模型。",
        elem_id="subtitle",
    )

    # ── 主内容区 ──
    with gr.Row():

        # ── 左侧：输入区 ──
        with gr.Column(scale=1):
            gr.Markdown("### 📥 报障信息输入")
            input_box = gr.Textbox(
                label="请输入报障信息",
                lines=6,
                placeholder=PLACEHOLDER,
            )
            dispatch_btn = gr.Button(
                "🚀 智能分诊与调度",
                variant="primary",
                elem_classes=["dispatch-btn"],
                size="lg",
            )

            # 使用说明
            gr.Markdown(
                """
                **使用说明**
                1. 在左侧输入用户报障信息（尽量包含手机号和地址）
                2. 点击「🚀 智能分诊与调度」
                3. 等待约 10-30 秒，右侧将显示生成的工单
                """,
            )

        # ── 右侧：输出区 ──
        with gr.Column(scale=1):
            gr.Markdown("### 📤 处理结果")
            masked_box = gr.Textbox(
                label="🔒 脱敏后实际发送内容",
                lines=3,
                interactive=False,
                elem_id="masked-box",
            )
            result_box = gr.Textbox(
                label="📋 工单处理结果",
                lines=18,
                interactive=False,
                elem_id="result-box",
            )

    # ── 事件绑定 ──
    dispatch_btn.click(
        fn=handle_dispatch,
        inputs=[input_box],
        outputs=[masked_box, result_box],
        show_progress="full",
    )

    # ── 示例输入（快速填充测试用例）──
    gr.Examples(
        examples=[
            [
                "我家在青秀区民族大道188号3栋2单元501室，宽带断了两天了，"
                "光猫LOS灯一直闪红，手机号 13907710001，好像欠费了。"
            ],
            [
                "兴宁区朝阳路88号，网络时断时续，光猫正常但路由器连接频繁掉线，"
                "联系电话 13512345678。"
            ],
            [
                "江南区江南大道20栋，新装宽带一直没信号，光猫所有灯都不亮，"
                "手机号 07712345678。"
            ],
        ],
        inputs=[input_box],
        label="📌 快速填充示例",
    )

    # ── 页脚 ──
    gr.Markdown(
        "---\n"
        "**技术栈**：CrewAI 0.203 · gpt-4o-mini（Agicto API） · Gradio · Pydantic v2 · Tenacity  \n"
        "**Project B** — 云边协同智能工单调度系统 **v1.2 防御层**",
        elem_id="subtitle",
    )


# ──────────────────────────────────────────────
# 启动
# ──────────────────────────────────────────────
if __name__ == "__main__":
    print("=" * 55)
    print("🚀 南宁电信宽带智能排障调度系统 v1.2 启动中...")
    print(f"[工单日志路径] {LOG_PATH}")
    print("=" * 55)
    app.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        show_error=True,
        theme=gr.themes.Soft(
            primary_hue="blue",
            secondary_hue="slate",
            neutral_hue="slate",
        ),
        css="""
        #title-row { text-align: center; padding: 12px 0 4px 0; }
        #title-row h1 { font-size: 1.5rem; font-weight: 700; color: #1e3a5f; }
        #subtitle { text-align: center; color: #64748b; margin-bottom: 8px; font-size: 0.9rem; }
        .dispatch-btn { background: #1d4ed8 !important; color: white !important;
                        font-size: 1rem !important; font-weight: 600 !important; }
        .dispatch-btn:hover { background: #1e40af !important; }
        #masked-box textarea { background: #f8fafc; color: #475569; font-family: monospace; }
        #result-box textarea { background: #f0fdf4; font-family: monospace; font-size: 0.85rem; }
        """
    )
