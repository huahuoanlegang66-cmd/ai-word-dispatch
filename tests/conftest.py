"""
conftest.py — pytest 共享固件
提供 session 级别的 Crew 实例，所有测试共用同一 Crew 对象，避免重复初始化。
"""
import pytest
import sys
import os

# 将项目根目录加入 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from crewai import Crew, Process
from agents import triage_agent, rag_expert_agent, dispatch_agent
from tasks import triage_task, rag_search_task, dispatch_task


@pytest.fixture(scope="session")
def crew():
    """Session 级别 Crew 实例，所有用例共用，节省初始化开销。"""
    return Crew(
        agents=[triage_agent, rag_expert_agent, dispatch_agent],
        tasks=[triage_task, rag_search_task, dispatch_task],
        process=Process.sequential,
        verbose=False,
        max_rpm=10,
    )
