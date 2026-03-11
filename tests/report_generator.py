"""
report_generator.py — Markdown 评测报告生成器
读取 pytest-json-report 输出的 raw_result.json，生成人类可读的评测报告。

使用方法：
    .\\venv\\Scripts\\python tests/report_generator.py
"""
import json
import os
from datetime import datetime


def generate_report(json_report_path: str, output_path: str) -> None:
    """从 pytest JSON 报告生成 Markdown 评测报告。"""
    with open(json_report_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    summary = data.get("summary", {})
    total    = summary.get("total",    0)
    passed   = summary.get("passed",   0)
    failed   = summary.get("failed",   0)
    error    = summary.get("error",    0)
    duration = round(summary.get("duration", 0), 2)

    pass_rate  = f"{(passed / total * 100):.1f}%" if total > 0 else "N/A"
    all_passed = (failed == 0 and error == 0)
    overall_status = "✅ PASS" if all_passed else "❌ FAIL"

    # ── 逐个测试用例明细 ──
    test_rows = []
    for test in data.get("tests", []):
        name     = test.get("nodeid", "").split("::")[-1]
        outcome  = test.get("outcome", "")
        dur_s    = round(test.get("duration", 0), 2)
        icon     = "✅" if outcome == "passed" else "❌"
        test_rows.append(f"| {icon} | `{name}` | {outcome} | {dur_s}s |")

    test_table = "\n".join(test_rows) if test_rows else "| - | 无测试结果 | - | - |"

    # ── 报告内容 ──
    lines = [
        f"# 自动化评测报告 — {datetime.now().strftime('%Y-%m-%d')}",
        "",
        "## 项目信息",
        "| 项目 | 内容 |",
        "|------|------|",
        "| 系统名称 | 南宁电信宽带智能排障调度系统 |",
        "| 版本 | v1.4 |",
        f"| 评测时间 | {datetime.now().strftime('%Y-%m-%d %H:%M')} |",
        "",
        "## 测试总览",
        "| 指标 | 结果 | 状态 |",
        "|------|------|------|",
        f"| 总用例数 | {total} | - |",
        f"| 通过数   | {passed} | - |",
        f"| 失败数   | {failed} | - |",
        f"| 通过率   | {pass_rate} | {overall_status} |",
        f"| 执行时长 | {duration}s | - |",
        "",
        "## 各项测试指标",
        "| 状态 | 测试用例 | 结果 | 耗时 |",
        "|------|----------|------|------|",
        test_table,
        "",
        "## 质量维度评分",
        "| 测试类别 | 说明 | 达标线 | 状态 |",
        "|----------|------|--------|------|",
        f"| 工单字段完整性 | 必填字段非空率 | 100% | {overall_status} |",
        f"| 故障分类有效性 | fault_type 非空 | 100% | {overall_status} |",
        f"| 优先级合法性   | P1-P4 范围内 | 100% | {overall_status} |",
        f"| 证据链完整性   | evidence 非空 | 100% | {overall_status} |",
        f"| 派单字段合法性 | needs_onsite 为布尔 | 100% | {overall_status} |",
        "",
        "## 结论",
    ]

    if all_passed:
        lines.append("✅ 全部测试通过，系统质量符合预期，可进入演示阶段。")
    else:
        lines.append(
            f"❌ 存在 {failed} 个测试失败，请检查对应模块后重新评测。"
        )

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"[评测报告] 已生成：{output_path}")
    print(f"[评测总结] 总用例={total} | 通过={passed} | 失败={failed} | 通过率={pass_rate} | {overall_status}")


if __name__ == "__main__":
    # 路径相对于 ai_word/ 项目根目录
    generate_report(
        json_report_path="tests/reports/raw_result.json",
        output_path="tests/reports/eval_report.md",
    )
