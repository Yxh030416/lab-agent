"""
RAG 知识库
==========
规则类问题（开放时间/预约规则/设备要求）走这里；实时状态（余量/占用）走工具调用查数据库。

设计要点：
1. 切片按段落 + 标题层级，避免一条规则被切碎
2. 检索结果注入 system prompt，并显式约束“有据可依，无据说明不清楚”
3. 使用中文向量模型，避免中英文语义空间错位
"""
import os
from pathlib import Path
from typing import List, Dict, Any

from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings
from langchain_community.vectorstores import Chroma


KNOWLEDGE_DIR = Path(os.getenv("KNOWLEDGE_DIR", "./data/knowledge"))
CHROMA_DIR = os.getenv("CHROMA_DIR", "./data/chroma")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")
TOP_K = int(os.getenv("RETRIEVE_TOP_K", "4"))

HEADERS_TO_SPLIT = [("#", "title"), ("##", "section")]
TEXT_SPLITTER = RecursiveCharacterTextSplitter(
    chunk_size=320,
    chunk_overlap=40,
    separators=["\n\n", "\n", "。", "；", "，"],
)


def _embeddings() -> OpenAIEmbeddings:
    """优先用本地方案；这里用 OpenAIEmbeddings 指向兼容的 embedding 服务。
    若想完全本地化，可替换为 HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL)。
    """
    return OpenAIEmbeddings(
        model=EMBEDDING_MODEL,
        api_key=os.getenv("OPENAI_API_KEY"),
        base_url=os.getenv("OPENAI_BASE_URL"),
        check_embedding_ctx_length=False,
    )


def load_documents(doc_dir: Path = KNOWLEDGE_DIR) -> List[Dict[str, Any]]:
    """把目录下的 markdown 切成带元数据的片段。"""
    md_splitter = MarkdownHeaderTextSplitter(headers_to_split_on=HEADERS_TO_SPLIT)
    chunks: List[Dict[str, Any]] = []

    for path in sorted(doc_dir.glob("**/*.md")):
        text = path.read_text(encoding="utf-8")
        for section in md_splitter.split_text(text):
            # 二次切分：单个 section 过长时再拆
            for piece in TEXT_SPLITTER.split_text(section.page_content):
                if not piece.strip():
                    continue
                chunks.append({
                    "content": piece.strip(),
                    "source": path.name,
                    "title": section.metadata.get("title", ""),
                    "section": section.metadata.get("section", ""),
                })
    return chunks


def build_index(doc_dir: Path = KNOWLEDGE_DIR, persist_dir: str = CHROMA_DIR):
    """重建知识库索引（数据更新后调用一次即可）。"""
    chunks = load_documents(doc_dir)
    if not chunks:
        raise RuntimeError(f"知识库为空：{doc_dir} 下没有可用的 .md 文件")

    texts = [c["content"] for c in chunks]
    metadatas = [{k: v for k, v in c.items() if k != "content"} for c in chunks]

    store = Chroma(
        collection_name="lab_rules",
        embedding_function=_embeddings(),
        persist_directory=persist_dir,
    )
    store.add_texts(texts=texts, metadatas=metadatas)
    print(f"[RAG] 入库 {len(texts)} 个片段 → {persist_dir}")
    return store


def get_store(persist_dir: str = CHROMA_DIR) -> Chroma:
    return Chroma(
        collection_name="lab_rules",
        embedding_function=_embeddings(),
        persist_directory=persist_dir,
    )


def retrieve(query: str, k: int = TOP_K) -> List[Dict[str, Any]]:
    """检索相关规则片段。无结果时返回空列表 —— 让上层决定是“追问”还是“说不知道”。"""
    store = get_store()
    docs = store.similarity_search_with_relevance_scores(query, k=k)
    results = []
    for doc, score in docs:
        results.append({
            "content": doc.page_content,
            "title": doc.metadata.get("title", ""),
            "section": doc.metadata.get("section", ""),
            "score": round(float(score), 4),
        })
    return results


def build_rule_context(query: str, k: int = TOP_K) -> str:
    """把检索结果拼成注入 prompt 的上下文。"""
    hits = retrieve(query, k=k)
    if not hits:
        return "（知识库中未检索到相关规则。请如实说明不清楚，并建议联系管理员。）"

    lines = ["以下是知识库中检索到的规则片段，回答必须以此为准："]
    for i, h in enumerate(hits, 1):
        head = f"{h['title']} / {h['section']}".strip(" /")
        lines.append(f"\n[{i}] {head}\n{h['content']}")
    return "\n".join(lines)


if __name__ == "__main__":
    build_index()
