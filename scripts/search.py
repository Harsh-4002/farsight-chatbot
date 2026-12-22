"""CLI entry point. Run from project root:  python -m scripts.search "what services do you offer?" """
import sys

from app.vectorstore.pipeline import search

if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or input("Question: ")
    for rank, hit in enumerate(search(question), 1):
        print(f"\n#{rank}  score={hit.score:.3f}  {hit.heading}\n    {hit.url}")
        print("    " + hit.text[:200].replace("\n", " ") + ("..." if len(hit.text) > 200 else ""))
