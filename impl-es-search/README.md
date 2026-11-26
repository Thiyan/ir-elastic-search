# Elasticsearch Search POC

Search articles with a choice of ranking model: `bm25`, `tfidf`, `boolean`, `lm`.

## Structure

```
app/
  config.py      constants: connection, index, models, search defaults
  es_client.py   shared Elasticsearch client
  indexing.py    create the index and load all_documents.json (run once)
  search.py      build and run the query for a model
  main.py        FastAPI endpoints
ui/
  streamlit_app.py   search page that calls the API
all_documents.json
pyproject.toml   dependencies (managed with uv)
uv.lock
```

## Run

```bash
uv sync

# 1. Create the index and load the data (once, or when the data/mapping changes)
uv run python -m app.indexing

# 2. Start the API
uv run uvicorn app.main:app --reload

# 3. Start the UI (second terminal) -> http://localhost:8501
uv run streamlit run ui/streamlit_app.py
```

The UI talks to the API at `http://localhost:8000`; set `API_URL` to change it.

Add a package: `uv add <package>`

## Use

```
GET http://localhost:8000/search?query=cycling carbon emissions&model=tfidf
GET http://localhost:8000/models
```

Interactive docs: http://localhost:8000/docs

The password can be set with `ES_PASSWORD` (also `ES_URL`, `ES_USER`) instead of editing `config.py`.
