"""FastAPI app.  Run:  uvicorn app.main:app --reload"""
from enum import Enum

from fastapi import FastAPI, Query

from app import config
from app.es_client import get_client
from app.search import search

app = FastAPI(title="Elasticsearch Search POC")

# Turns the model list into a dropdown in the API docs and rejects unknown models
Model = Enum("Model", {m: m for m in config.MODELS}, type=str)


@app.get("/search")
def search_documents(
    query: str = Query(..., min_length=1, description="Search text"),
    model: Model = Query(Model(config.DEFAULT_MODEL), description="Ranking model"),
    size: int = Query(config.TOP_K, ge=1, le=100, description="Number of results"),
):
    return search(get_client(), query, model.value, size)


@app.get("/models")
def list_models():
    return config.MODELS
