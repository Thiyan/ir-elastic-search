"""Create the index and load the documents. Run once:  python -m app.indexing"""
import json
from pprint import pprint

from elasticsearch import Elasticsearch

from app import config
from app.es_client import get_client


def model_subfields() -> dict:
    """One sub-field per non-default model, e.g. {"tfidf": {..., "similarity": "tfidf"}}."""
    return {
        model: {"type": "text", "analyzer": config.ANALYZER, "similarity": model}
        for model in config.MODELS
        if model != "bm25"
    }


def build_mappings() -> dict:
    return {
        "properties": {
            "id": {"type": "integer"},
            "title": {
                "type": "text",
                "analyzer": config.ANALYZER,
                "fields": {"keyword": {"type": "keyword"}, **model_subfields()},
            },
            "date": {"type": "date", "format": "yyyy-MM-dd"},
            "text": {
                "type": "text",
                "analyzer": config.ANALYZER,
                "fields": model_subfields(),
            },
            "link": {"type": "keyword"},
        }
    }


def build_settings() -> dict:
    return {
        "number_of_shards": config.NUMBER_OF_SHARDS,
        "number_of_replicas": config.NUMBER_OF_REPLICAS,
        "similarity": config.SIMILARITIES,
    }


def create_index(es: Elasticsearch) -> None:
    """Delete the index if it exists, then create it with settings and mappings."""
    es.indices.delete(index=config.INDEX_NAME, ignore_unavailable=True)
    es.indices.create(
        index=config.INDEX_NAME,
        settings=build_settings(),
        mappings=build_mappings(),
    )
    print(f"Created index '{config.INDEX_NAME}'")


def load_documents(path: str) -> list[dict]:
    with open(path) as f:
        return json.load(f)


def index_documents(es: Elasticsearch, documents: list[dict]) -> None:
    for doc in documents:
        es.index(index=config.INDEX_NAME, document=doc)
    es.indices.refresh(index=config.INDEX_NAME)
    print("Documents in index:", es.count(index=config.INDEX_NAME)["count"])


def main() -> None:
    es = get_client()
    print("Connected to Elasticsearch")
    pprint(es.info().body)

    create_index(es)
    index_documents(es, load_documents(config.DATA_FILE))


if __name__ == "__main__":
    main()
