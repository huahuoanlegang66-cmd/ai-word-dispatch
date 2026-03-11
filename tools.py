"""
tools.py — 南宁电信排障业务工具集（MVP Mock 实现）
所有工具基于 Pydantic Schema-First 设计，继承 CrewAI BaseTool。
"""
import datetime
from typing import Optional

from crewai.tools import BaseTool
from pydantic import BaseModel, Field


# ──────────────────────────────────────────────
# Tool 1: 查欠费接口
# ──────────────────────────────────────────────
class QueryArrearsInput(BaseModel):
    """查询用户欠费状态的入参 Schema"""
    phone_number: str = Field(
        ...,
        description="用户手机号或宽带账号（7-11位数字）",
        pattern=r"^\d{7,11}$",
    )
    area_code: str = Field(
        default="0771",
        description="区号，默认南宁 0771",
    )


class QueryArrearsTool(BaseTool):
    name: str = "query_arrears"
    description: str = (
        "查询指定用户的欠费状态，用于判断是否因欠费导致宽带停机。"
        "输入手机号，返回是否欠费、欠费金额及最近缴费日期。"
    )
    args_schema: type[BaseModel] = QueryArrearsInput

    def _run(self, phone_number: str, area_code: str = "0771") -> dict:
        """Mock 实现 — 企业落地时替换为真实 BSS 系统 API 调用"""
        return {
            "phone_number": phone_number,
            "area_code": area_code,
            "is_arrears": True,
            "arrears_amount": 58.0,
            "last_payment_date": "2026-01-15",
            "account_status": "suspended",
            "remark": "[MOCK] 用户账户因欠费已暂停服务",
        }


# ──────────────────────────────────────────────
# Tool 2: Ping 光猫连通性检测
# ──────────────────────────────────────────────
class PingModemInput(BaseModel):
    """Ping 光猫（ONU）的入参 Schema"""
    modem_ip: str = Field(
        default="192.168.1.1",
        description="光猫管理 IP 地址，默认 192.168.1.1",
    )
    timeout_seconds: int = Field(
        default=5,
        description="超时时间（秒），范围 1-30",
        ge=1,
        le=30,
    )


class PingModemTool(BaseTool):
    name: str = "ping_modem"
    description: str = (
        "远程检测用户侧光猫（ONU）的在线状态和 LOS 告警，"
        "用于判断是设备故障还是线路故障。"
    )
    args_schema: type[BaseModel] = PingModemInput

    def _run(self, modem_ip: str = "192.168.1.1", timeout_seconds: int = 5) -> dict:
        """Mock 实现 — 企业落地时替换为 NMS/EMS 接口"""
        return {
            "modem_ip": modem_ip,
            "is_online": False,
            "packet_loss": 100,
            "latency_ms": -1,
            "los_alarm": True,
            "modem_model": "华为 HG8245H",
            "remark": "[MOCK] 光猫离线，LOS 告警触发，疑似光纤链路中断",
        }


# ──────────────────────────────────────────────
# Tool 3: 查历史工单
# ──────────────────────────────────────────────
class QueryTicketHistoryInput(BaseModel):
    """查询用户历史工单的入参 Schema"""
    phone_number: str = Field(
        ...,
        description="用户手机号或宽带账号",
    )
    limit: int = Field(
        default=3,
        description="返回最近 N 条工单，默认 3",
        ge=1,
        le=20,
    )


class QueryTicketHistoryTool(BaseTool):
    name: str = "query_ticket_history"
    description: str = (
        "查询用户的历史故障工单，判断是否重复报障，"
        "并获取上次处理方案作为本次参考。"
    )
    args_schema: type[BaseModel] = QueryTicketHistoryInput

    def _run(self, phone_number: str, limit: int = 3) -> dict:
        """Mock 实现 — 企业落地时替换为工单系统 CRUD API"""
        return {
            "phone_number": phone_number,
            "total_count": 1,
            "tickets": [
                {
                    "ticket_id": "TK20260223001",
                    "fault_type": "宽带断网",
                    "created_at": "2026-02-23",
                    "status": "已完成",
                    "resolution": "上门检查后更换光猫至分纤箱段尾纤，恢复正常",
                    "technician": "陈工",
                }
            ],
            "is_repeat_fault": True,
            "remark": "[MOCK] 7天内存在同类型断网报修记录，疑似线路隐患未彻底解决",
        }


# ──────────────────────────────────────────────
# Tool 4: 创建工单
# ──────────────────────────────────────────────
class CreateTicketInput(BaseModel):
    """创建正式故障工单的入参 Schema"""
    fault_type: str = Field(
        ...,
        description="故障类型：宽带断网 / 光猫异常 / 弱电线路 / 其他",
    )
    priority: str = Field(
        ...,
        description="紧急度：P1（1小时响应）/ P2（4小时）/ P3（24小时）/ P4（72小时）",
    )
    address: str = Field(
        ...,
        description="用户地址（区 + 街道 + 门牌）",
    )
    description: str = Field(
        ...,
        description="故障现象描述摘要（100字以内）",
    )
    needs_onsite: bool = Field(
        ...,
        description="是否需要上门派单",
    )


class CreateTicketTool(BaseTool):
    name: str = "create_ticket"
    description: str = (
        "在工单系统中创建正式故障工单。"
        "必须提供故障类型、紧急度、用户地址、描述、是否上门等信息。"
        "遵循'无证据不调用'原则，需先调用查欠费/Ping光猫等工具取证后再创建工单。"
    )
    args_schema: type[BaseModel] = CreateTicketInput

    def _run(
        self,
        fault_type: str,
        priority: str,
        address: str,
        description: str,
        needs_onsite: bool,
    ) -> dict:
        """Mock 实现 — 企业落地时替换为 ITSM 系统 API"""
        ticket_id = f"TK{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"
        return {
            "ticket_id": ticket_id,
            "status": "created",
            "fault_type": fault_type,
            "priority": priority,
            "address": address,
            "description": description,
            "needs_onsite": needs_onsite,
            "estimated_response": "4小时内响应" if priority == "P2" else "按优先级响应",
            "remark": f"[MOCK] 工单 {ticket_id} 已成功创建并进入调度队列",
        }
