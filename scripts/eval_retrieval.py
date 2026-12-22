"""Retrieval quality check. Run from project root:  python -m scripts.eval_retrieval
For each question in tests/eval_questions.json: is the expected page in the top-k results?
Re-run after changing chunking, embeddings or min_similarity."""
import json

from app.config import BASE_DIR, settings
from app.embeddings.embedder import Embedder
from app.rag.retriever import search_query
from app.vectorstore.pipeline import search
from app.vectorstore.store import VectorStore

if __name__ == "__main__":
    cases = json.loads((BASE_DIR / "tests" / "eval_questions.json").read_text(encoding="utf-8"))
    embedder, store = Embedder(), VectorStore()
    hit1 = hitk = 0
    for case in cases:
        hits = search(search_query(case["question"]), settings.top_k, embedder=embedder, store=store)
        urls = [h.url for h in hits if h.score >= settings.min_similarity]
        rank = urls.index(case["expected_url"]) + 1 if case["expected_url"] in urls else None
        hit1 += rank == 1
        hitk += rank is not None
        print(f"{'ok ' if rank else 'MISS'} rank={rank or '-'} top={hits[0].score:.3f}  {case['question']}")
    n = len(cases)
    print(f"\nhit@1 = {hit1}/{n} ({hit1 / n:.0%})   hit@{settings.top_k} = {hitk}/{n} ({hitk / n:.0%})")
