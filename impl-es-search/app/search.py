"""Search logic: pick the fields for the chosen model and run the query."""
from elasticsearch import Elasticsearch

from app import config


def fields_for_model(model: str) -> list[str]:
    """bm25 -> ["title^2", "text"],  tfidf -> ["title.tfidf^2", "text.tfidf"]"""
    suffix = "" if model == "bm25" else f".{model}"
    title, text = (f"{field}{suffix}" for field in config.SEARCH_FIELDS)
    return [f"{title}^{config.TITLE_BOOST}", text]


def search(es: Elasticsearch, query: str, model: str, size: int = config.TOP_K) -> dict:
    response = es.search(
        index=config.INDEX_NAME,
        query={
            "multi_match": {
                "query": query,
                "fields": fields_for_model(model),
            }
        },
        size=size,
    )

    hits = response["hits"]
    return {
        "query": query,
        "model": model,
        "total": hits["total"]["value"],
        "results": [{"score": hit["_score"], **hit["_source"]} for hit in hits["hits"]],
    }
