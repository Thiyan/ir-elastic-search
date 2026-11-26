"""Elasticsearch connection."""
from functools import lru_cache

from elasticsearch import Elasticsearch

from app.config import ES_PASSWORD, ES_URL, ES_USER


@lru_cache
def get_client() -> Elasticsearch:
    """Return one shared Elasticsearch client."""
    return Elasticsearch(ES_URL, basic_auth=(ES_USER, ES_PASSWORD))
