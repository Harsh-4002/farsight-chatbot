"""CLI entry point. Run from project root:  python -m scripts.chunk"""
from app.processing.pipeline import run_chunking

if __name__ == "__main__":
    run_chunking()
