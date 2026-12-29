import re
from functools import lru_cache

from backend.config.settings import KNOWLEDGE_DIR
import chromadb
from langchain_core.runnables import RunnableLambda
from langchain_core.prompts import PromptTemplate


def words(text):
    return set(re.findall("[a-z]+", text.lower()))


@lru_cache
def index():
    # Binary term vectors keep the tiny corpus offline, including first run.
    rows = []
    for source in ("faq.md", "pricelist.md"):
        for block in (KNOWLEDGE_DIR / source).read_text(encoding="utf8").split("## ")[1:]:
            keys, answer = block.strip().split("\n", 1)
            rows.append((source, words(keys), answer))
    vocab = sorted(set.union(*(keys for _, keys, _ in rows)))
    collection = chromadb.EphemeralClient().get_or_create_collection(
        "repair_notes", embedding_function=None, metadata={"hnsw:space": "cosine"})
    collection.upsert(ids=[str(i) for i in range(len(rows))],
                      embeddings=[[float(t in keys) for t in vocab] for _, keys, _ in rows],
                      documents=[answer for _, _, answer in rows],
                      metadatas=[{"source": src} for src, _, _ in rows])
    return collection, vocab


def retrieve(query):
    collection, vocab = index()
    terms = words(query) & set(vocab)
    prices = words("fee cost costs price prices pricing charge charges much rates repair labor")
    devices = terms & words("washer washing machine fridge refrigerator oven")
    if words(query) & words("cancel cancellation reschedule late weekend emergency discount shipping delivery"):
        return None
    if words(query) & prices:
        if words(query) & words("dryer dishwasher microwave tv air conditioner"):
            return None
        if not devices and not terms & {"visit", "diagnostic", "inspection", "service", "fee", "pricing", "price"}:
            return None
        terms = devices if devices and not terms & {"visit", "diagnostic", "inspection"} else {"fee"}
    else:
        terms -= devices | {"visit", "service"}
    if not terms:
        return None
    hit = collection.query(query_embeddings=[[float(t in terms) for t in vocab]], n_results=1)
    return dict(answer=hit["documents"][0][0], source=hit["metadatas"][0][0]["source"])


search = RunnableLambda(retrieve, name="search_repair_notes")
reply = PromptTemplate.from_template("{answer} • {prompt}")
