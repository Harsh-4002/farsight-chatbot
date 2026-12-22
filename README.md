# Farsight Africa RAG Chatbot

AI chatbot that answers questions about Farsight Africa using its website content (RAG).

## Pipeline
Read -> Cut -> Tag -> Store -> Find -> Answer
(Ingest -> Chunk -> Embed -> Vector DB -> Retrieve -> Generate)

## Project Structure
```
farsight-chatbot/
├── app/
│   ├── config.py            # all settings (.env overridable)
│   ├── logger.py            # shared logging
│   ├── models.py            # Document schema
│   ├── ingestion/           # PHASE 1 (done)
│   │   ├── wp_client.py     #   Extract: WP REST API, pagination, retries
│   │   ├── cleaner.py       #   Transform: HTML -> structured text
│   │   └── pipeline.py      #   Orchestrate + save raw/processed
│   ├── processing/          # PHASE 2: chunking
│   ├── embeddings/          # PHASE 3: text -> vectors (Gemini)
│   ├── vectorstore/         # PHASE 4: ChromaDB
│   ├── rag/                 # PHASE 5: retriever + prompt + generator
│   └── api/                 # PHASE 6: FastAPI /chat endpoint
├── frontend/                # PHASE 7: chat widget
├── scripts/ingest.py        # CLI entry points
├── tests/
├── data/raw/                # untouched API responses
└── data/processed/          # cleaned documents.json
```

## Setup
```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env              # add your details
```

## Run
```bash
python -m scripts.ingest          # Phase 1: fetch + clean
pytest                            # run tests
```
