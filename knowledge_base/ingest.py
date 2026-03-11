"""
ingest.py — SOP 文档入库脚本（v3：纯 Python JSON 存储，零原生依赖）
将 sop_docs/ 目录下所有 .txt 文件保存到 knowledge_base/sop_store.json。

【背景】
Windows 环境缺少 VC++ Redistributable 2022，无法加载 onnxruntime/torch DLL。
改用纯 Python JSON 存储，rag_tool.py 使用关键词 TF-IDF 匹配检索。

运行命令（从 ai_word/ 目录）：
    .\\venv\\Scripts\\python knowledge_base/ingest.py
"""
import os
import sys
import json

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SOP_DIR = os.path.join(SCRIPT_DIR, "sop_docs")
STORE_PATH = os.path.join(SCRIPT_DIR, "sop_store.json")


def ingest_sop_docs():
    print(f"[入库] 存储路径：{STORE_PATH}")
    print(f"[入库] SOP 文档目录：{SOP_DIR}")
    print(f"[入库] Embedding 方式：纯 Python 关键词索引（零原生依赖）")

    docs = []
    for filename in sorted(os.listdir(SOP_DIR)):
        if filename.endswith(".txt"):
            filepath = os.path.join(SOP_DIR, filename)
            with open(filepath, "r", encoding="utf-8") as f:
                content = f.read().strip()
            doc_id = filename.replace(".txt", "")
            docs.append({
                "id": doc_id,
                "source": filename,
                "content": content,
            })
            print(f"  ✓ 读取：{filename}（{len(content)} 字符）")

    if not docs:
        print("[入库] ⚠️ 未找到任何 .txt 文件，请检查 sop_docs/ 目录！")
        sys.exit(1)

    with open(STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(docs, f, ensure_ascii=False, indent=2)

    print(f"\n[知识库入库] 成功导入 {len(docs)} 条SOP文档 ✅")
    print(f"[知识库入库] 存储文件：{STORE_PATH}")


if __name__ == "__main__":
    ingest_sop_docs()
