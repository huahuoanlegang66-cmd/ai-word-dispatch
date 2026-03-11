"""
rag_tool.py — RAG 知识库检索工具（v3：纯 Python 关键词匹配，零原生依赖）
从 knowledge_base/sop_store.json 中检索最相关的 SOP 文档。

【检索算法】
使用字符级 TF 匹配（字符级 unigram overlap），对中文文本免分词效果良好。
对每个 SOP 文档计算查询词命中覆盖率，返回 top_k 个高分文档。

【环境说明】
无需 torch / onnxruntime / sentence-transformers，完全纯 Python。
适用于 Windows 缺少 VC++ Redistributable 的环境。
"""
import os
import json
from collections import Counter
from crewai.tools import BaseTool
from pydantic import BaseModel, Field

# ── 路径配置 ──
_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_STORE_PATH = os.path.join(_THIS_DIR, "knowledge_base", "sop_store.json")


class RAGSearchInput(BaseModel):
    """RAG 检索工具入参 Schema"""
    query: str = Field(
        ...,
        description="检索关键词，如 'LOS红灯'、'欠费停机'、'宽带断网'",
    )
    top_k: int = Field(
        default=2,
        description="返回最相关的文档数量，默认2",
        ge=1,
        le=5,
    )


def _char_overlap_score(query: str, doc: str) -> float:
    """
    计算查询串与文档的字符级覆盖率得分。
    原理：对查询中每个字符，统计其在文档中出现的次数（上限为1），
    得分 = 命中字符数 / max(len(query), 1)
    对中文短查询效果好，无需分词器。
    """
    query_chars = Counter(query)
    doc_chars = Counter(doc)
    hits = 0
    for ch, cnt in query_chars.items():
        hits += min(cnt, doc_chars.get(ch, 0))
    return hits / max(len(query), 1)


class RAGSearchTool(BaseTool):
    name: str = "rag_search"
    description: str = (
        "从南宁电信SOP知识库中检索最相关的排障标准操作流程。"
        "输入故障关键词（如'LOS红灯'、'欠费停机'），返回匹配的SOP文档内容。"
    )
    args_schema: type[BaseModel] = RAGSearchInput

    def _run(self, query: str, top_k: int = 2) -> str:
        try:
            if not os.path.exists(_STORE_PATH):
                return (
                    f"⚠️ SOP知识库文件不存在（{_STORE_PATH}），"
                    "请先运行 knowledge_base/ingest.py 初始化。"
                )

            with open(_STORE_PATH, "r", encoding="utf-8") as f:
                docs = json.load(f)

            if not docs:
                return "⚠️ SOP知识库为空，请检查 ingest.py 是否正常运行。"

            # 对每个文档计算相关性得分
            scored = []
            for doc in docs:
                score = _char_overlap_score(query, doc["content"])
                scored.append((score, doc))

            # 按得分降序排列，取 top_k
            scored.sort(key=lambda x: x[0], reverse=True)
            top_docs = scored[:top_k]

            output = []
            for score, doc in top_docs:
                output.append(
                    f"【来源：{doc['source']}】（相关度：{score:.2f}）\n{doc['content']}"
                )

            return "\n\n---\n\n".join(output)

        except Exception as e:
            return f"⚠️ RAG检索失败：{type(e).__name__}: {e}"
