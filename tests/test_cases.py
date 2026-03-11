"""
test_cases.py — v1.4 自动化评测测试用例
5 个测试类，每类验证工单输出的一个质量维度。
仅对前 2 个用例运行完整 LLM 流水线（节省 token）。
"""
import pytest
import json
import re

# ── 测试用例数据集 ──────────────────────────────────────────────────────────
CASES = [
    {
        "id": "case_01",
        "input": (
            "我家网断了，光猫LOS灯一直红灯闪，"
            "青秀区民族大道88号，手机号13907710001"
        ),
        "expected_fault_keywords": ["宽带", "断网", "光猫"],
        "expected_priority": ["P1", "P2"],
        "expected_fields": [
            "fault_type", "priority", "fault_description",
            "suggested_action", "needs_onsite", "evidence",
        ],
    },
    {
        "id": "case_02",
        "input": (
            "收到欠费短信，宽带用不了，"
            "兴宁区朝阳路66号，电话13512345678"
        ),
        "expected_fault_keywords": ["欠费", "停机", "宽带", "断网"],
        "expected_priority": ["P2", "P3"],
        "expected_fields": [
            "fault_type", "priority", "fault_description",
            "suggested_action", "needs_onsite", "evidence",
        ],
    },
    {
        "id": "case_03",
        "input": "网速很慢，但没断，西乡塘区大学路1号",
        "expected_fault_keywords": ["网速", "异常", "缓慢"],
        "expected_priority": ["P3", "P4"],
        "expected_fields": [
            "fault_type", "priority", "fault_description",
            "suggested_action", "needs_onsite", "evidence",
        ],
    },
    {
        "id": "case_04",
        "input": (
            "光猫重启后还是断网，PON灯也不亮，"
            "江南区江南大道20号，联系13600000001"
        ),
        "expected_fault_keywords": ["宽带", "断网", "光猫"],
        "expected_priority": ["P1", "P2"],
        "expected_fields": [
            "fault_type", "priority", "fault_description",
            "suggested_action", "needs_onsite", "evidence",
        ],
    },
    {
        "id": "case_05",
        "input": "我家宽带突然断了，不知道什么原因，良庆区玉洞大道5号",
        "expected_fault_keywords": ["宽带", "断网"],
        "expected_priority": ["P1", "P2", "P3"],
        "expected_fields": [
            "fault_type", "priority", "fault_description",
            "suggested_action", "needs_onsite", "evidence",
        ],
    },
]

# 用于测试的用例子集（节省 token：只跑前 2 个）
TEST_CASES = CASES[:2]


def run_case(crew, user_input: str) -> dict:
    """
    运行单个测试用例，返回解析后的工单字典。
    先尝试从 CrewOutput.raw 提取 JSON，
    失败则在完整字符串中扫描最后一个完整 JSON 对象。
    """
    result = crew.kickoff(inputs={"user_input": user_input})

    # 获取原始输出
    raw = result.raw if hasattr(result, "raw") else str(result)

    # 去除 markdown 代码块包装
    if "```json" in raw:
        raw = raw.split("```json")[1].split("```")[0].strip()
    elif "```" in raw:
        raw = raw.split("```")[1].split("```")[0].strip()

    # 尝试直接解析
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    # 扫描最后一个完整 JSON 对象
    try:
        start = raw.rfind("{")
        end = raw.rfind("}") + 1
        if start != -1 and end > start:
            return json.loads(raw[start:end])
    except Exception:
        pass

    return {}


# ── 测试类 1：工单必填字段完整性 ────────────────────────────────────────────
class TestTicketCompleteness:
    def test_all_required_fields_present(self, crew):
        """验证工单所有必填字段存在且非空（字段完整率 = 100%）"""
        for case in TEST_CASES:
            ticket = run_case(crew, case["input"])
            assert ticket, f"[{case['id']}] 工单解析结果为空，原始输出可能不是 JSON"
            for field in case["expected_fields"]:
                assert field in ticket and ticket[field] is not None, \
                    f"[{case['id']}] 工单缺失必填字段: {field}"


# ── 测试类 2：故障类型分类有效性 ────────────────────────────────────────────
class TestFaultClassification:
    def test_fault_type_not_empty(self, crew):
        """验证 fault_type 字段存在且非空字符串"""
        for case in TEST_CASES:
            ticket = run_case(crew, case["input"])
            fault_type = ticket.get("fault_type", "")
            assert fault_type and isinstance(fault_type, str), \
                f"[{case['id']}] fault_type 为空或非字符串: {fault_type!r}"


# ── 测试类 3：优先级合法性 ──────────────────────────────────────────────────
class TestPriorityValidity:
    def test_priority_is_valid(self, crew):
        """验证 priority 为 P1/P2/P3/P4 之一"""
        valid_priorities = {"P1", "P2", "P3", "P4"}
        for case in TEST_CASES:
            ticket = run_case(crew, case["input"])
            priority = ticket.get("priority", "")
            assert any(p in str(priority) for p in valid_priorities), \
                f"[{case['id']}] 非法优先级值: {priority!r}，期望 P1-P4"


# ── 测试类 4：证据链非空 ─────────────────────────────────────────────────────
class TestEvidenceChain:
    def test_evidence_not_empty(self, crew):
        """验证 evidence 字段存在且包含至少一条非空键值"""
        for case in TEST_CASES:
            ticket = run_case(crew, case["input"])
            evidence = ticket.get("evidence", {})
            assert evidence, f"[{case['id']}] evidence 字段为空"
            # 至少一个证据子项非空
            has_content = any(v for v in evidence.values() if v)
            assert has_content, \
                f"[{case['id']}] evidence 所有子项均为空: {evidence}"


# ── 测试类 5：派单字段存在性 ────────────────────────────────────────────────
class TestOnSiteField:
    def test_needs_onsite_is_boolean_like(self, crew):
        """验证 needs_onsite 字段存在且为布尔类型（true/false）"""
        for case in TEST_CASES:
            ticket = run_case(crew, case["input"])
            assert "needs_onsite" in ticket, \
                f"[{case['id']}] 工单缺少 needs_onsite 字段"
            onsite = ticket.get("needs_onsite")
            # 允许 bool 或 "true"/"false" 字符串（LLM 偶尔输出字符串）
            assert isinstance(onsite, (bool, int)) or str(onsite).lower() in ("true", "false"), \
                f"[{case['id']}] needs_onsite 值不合法: {onsite!r}"
