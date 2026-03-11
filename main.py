"""
main.py — 南宁电信宽带排障调度系统入口
组装 Crew 并执行测试工单。
"""
import os
import json

from dotenv import load_dotenv

# 加载环境变量（必须在 import crewai 之前）
load_dotenv()

from crewai import Crew, Process
from agents import triage_agent, dispatch_agent
from tasks import triage_task, dispatch_task

# ──────────────────────────────────────────────
# Crew 组装
# ──────────────────────────────────────────────
crew = Crew(
    agents=[triage_agent, dispatch_agent],
    tasks=[triage_task, dispatch_task],
    process=Process.sequential,
    verbose=True,
    # max_rpm 已移除 — 本地测试环境下限速会引发 1min 阻塞等待，
    # 等待期间 HTTP 连接超时导致 litellm.APIError；生产环境再启用
)

# ──────────────────────────────────────────────
# 测试输入
# ──────────────────────────────────────────────
TEST_INPUT = (
    "我家在青秀区，网突然断了，光猎上的 LOS 灯一直在闪红灯，"
    "而且好像前几天收到了欠费短信，帮我看看咋回事。"
    "我的手机号是 13907710001，地址是青秀区民族大道 188 号。"
)

if __name__ == "__main__":
    print("\n" + "=" * 60)
    print("🚀 南宁电信宽带排障调度系统 — MVP v1.0")
    print("=" * 60)
    print(f"📥 用户报障：{TEST_INPUT}")
    print("=" * 60 + "\n")

    # 启动 Crew
    result = crew.kickoff(inputs={"user_input": TEST_INPUT})

    # 输出最终结果
    print("\n" + "=" * 60)
    print("📋 最终工单结果")
    print("=" * 60)

    # 尝试解析为 JSON 格式化输出
    raw = str(result)
    try:
        # 先从 CrewOutput 对象取 raw 字符串
        if hasattr(result, "raw"):
            raw = result.raw

        # 提取 JSON 块（可能被包裹在 markdown 代码块中）
        if "```json" in raw:
            raw = raw.split("```json")[1].split("```")[0].strip()
        elif "```" in raw:
            raw = raw.split("```")[1].split("```")[0].strip()

        parsed = json.loads(raw)
        print(json.dumps(parsed, ensure_ascii=False, indent=2))
    except (json.JSONDecodeError, IndexError):
        # 原样输出
        print(raw)

    print("=" * 60)
    print("✅ 任务完成！")
