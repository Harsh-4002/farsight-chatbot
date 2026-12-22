"""CLI entry point. Run from project root:  python -m scripts.ingest"""
from app.ingestion.pipeline import run_ingestion

if __name__ == "__main__":
    run_ingestion()
