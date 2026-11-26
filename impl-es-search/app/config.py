"""All constants and settings in one place."""
import os

# --- Elasticsearch connection (env vars override the defaults) ---
ES_URL = os.getenv("ES_URL", "http://localhost:9200")
ES_USER = os.getenv("ES_USER", "elastic")
ES_PASSWORD = os.getenv("ES_PASSWORD", "YTtJ-5rK=Qzy1WQlWbrA")

# --- Index ---
INDEX_NAME = "my-index"
DATA_FILE = os.getenv("DATA_FILE", "all_documents.json")
NUMBER_OF_SHARDS = 3
NUMBER_OF_REPLICAS = 2
ANALYZER = "english"

# --- Search ---
DEFAULT_MODEL = "bm25"
TOP_K = 5
TITLE_BOOST = 2  # matches in the title count double

# --- Ranking models ---
# bm25 is the Elasticsearch default; every other model gets its own sub-field
# (e.g. text.tfidf) that stores the same text but scores it differently.
MODELS = ["bm25", "tfidf", "boolean", "lm"]

# Custom similarities to define in the index settings.
# "boolean" is built into Elasticsearch, so it needs no definition here.
SIMILARITIES = {
    "tfidf": {
        "type": "scripted",
        "script": {
            "source": "double tf = Math.sqrt(doc.freq); "
                      "double idf = Math.log((field.docCount + 1.0) / (term.docFreq + 1.0)) + 1.0; "
                      "double norm = 1 / Math.sqrt(doc.length); "
                      "return query.boost * tf * idf * norm;"
        },
    },
    "lm": {"type": "LMDirichlet"},
}

# Text fields that are searched, and get one sub-field per model
SEARCH_FIELDS = ["title", "text"]
