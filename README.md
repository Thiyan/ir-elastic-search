# Elasticsearch Search POC

Search articles about climate change and bikeability, with a choice of ranking model:
`bm25`, `tfidf`, `boolean`, `lm`. Includes a FastAPI backend and a Streamlit UI that can
compare all models for one query.

## Prerequisites

- **Docker** with Docker Compose, to run everything in containers
- **[uv](https://docs.astral.sh/uv/)**, to collect the articles and to run locally (it installs Python for you)
- Internet access, to download the articles
- About 2 GB of free memory for Elasticsearch

## File collection

The articles are downloaded once and saved as JSON. The URLs are listed in
`impl-collect-docs/urls.txt` (one per line, `#` for comments).

```bash
cd impl-collect-docs
uv run --python 3.12 --with-requirements requirements-run.txt collect_articles.py
```

This writes `impl-collect-docs/output/all_documents.json`, which both run options below use.
Use `--clean` to delete old output first, or `--urls-file my_urls.txt` for another URL list.
At the end the script lists any links it couldn't read and documents without a date.

## Run in Docker

Starts Elasticsearch, loads the documents, and runs the API and the UI.

```bash
cd impl-es-search
docker compose up --build
```

| Service       | URL                                                                 |
| ------------- | ------------------------------------------------------------------- |
| UI            | http://localhost:8501                                               |
| API docs      | http://localhost:8000/docs                                          |
| Elasticsearch | http://localhost:9200 (user `elastic`, password `changeme_elastic`) |

- Another password: `ELASTIC_PASSWORD=... docker compose up --build` (applies only when the data volume is first created)
- Reload the documents after collecting again: `docker compose run --rm indexer`
- Stop: `docker compose down` (add `-v` to also delete the Elasticsearch data)

Stop any other Elasticsearch on port 9200 first.

## Run locally

Needs a running Elasticsearch. The easiest way is to start just that container:

```bash
cd impl-es-search
docker compose up -d elasticsearch
```

Then, in `impl-es-search`:

```bash
uv sync

# Connection settings (defaults are in app/config.py)
export ES_PASSWORD=changeme_elastic
export DATA_FILE=../impl-collect-docs/output/all_documents.json

# 1. Create the index and load the documents (once, or after collecting again)
uv run python -m app.indexing

# 2. Start the API -> http://localhost:8000/docs
uv run uvicorn app.main:app --reload

# 3. Start the UI in a second terminal -> http://localhost:8501
uv run streamlit run ui/streamlit_app.py
```

On Windows PowerShell, set the variables with `$env:ES_PASSWORD="changeme_elastic"` instead of `export`.

API examples:

```
GET http://localhost:8000/search?query=cycling carbon emissions&model=tfidf
GET http://localhost:8000/models
```

Other settings: `ES_URL`, `ES_USER` (Elasticsearch connection) and `API_URL` (where the UI finds the API).
