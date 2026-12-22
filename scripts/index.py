"""CLI entry point. Run from project root:  python -m scripts.index"""
from app.vectorstore.pipeline import run_indexing

if __name__ == "__main__":
    run_indexing()
