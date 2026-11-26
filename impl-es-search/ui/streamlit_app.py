"""Streamlit UI for the search API.  Run:  uv run streamlit run ui/streamlit_app.py"""
import os

import pandas as pd
import requests
import streamlit as st

API_URL = os.getenv("API_URL", "http://localhost:8000")


@st.cache_data
def get_models() -> list[str]:
    response = requests.get(f"{API_URL}/models", timeout=10)
    response.raise_for_status()
    return response.json()


def run_search(query: str, model: str, size: int) -> dict:
    response = requests.get(
        f"{API_URL}/search",
        params={"query": query, "model": model, "size": size},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def show_results(data: dict) -> None:
    st.caption(f"{data['total']} matches for '{data['query']}' using **{data['model']}**")
    for rank, doc in enumerate(data["results"], 1):
        st.subheader(f"{rank}. {doc.get('title', '(no title)')}")
        st.write(f"Score: `{doc['score']:.3f}` · Date: {doc.get('date', '-')}")
        if doc.get("link"):
            st.write(doc["link"])
        with st.expander("Text"):
            st.write(doc.get("text", ""))


# ---------------- Compare ----------------
def doc_label(doc: dict) -> str:
    return f"[{doc.get('id', '?')}] {doc.get('title', '(no title)')}"


def run_all_models(query: str, models: list[str], size: int) -> dict[str, dict]:
    return {model: run_search(query, model, size) for model in models}


def show_comparison(query: str, results: dict[str, dict]) -> None:
    models = list(results)
    st.header(f"Comparison for '{query}'")

    # 1. Number of matches per model
    st.subheader("Matches per model")
    cols = st.columns(len(models))
    for col, model in zip(cols, models):
        col.metric(model, results[model]["total"])

    # 2. Top results side by side
    st.subheader("Top results side by side")
    size = max(len(r["results"]) for r in results.values())
    side_by_side = pd.DataFrame(
        {
            model: [doc_label(d) for d in results[model]["results"]]
            + [""] * (size - len(results[model]["results"]))
            for model in models
        },
        index=range(1, size + 1),
    )
    side_by_side.index.name = "Rank"
    st.dataframe(side_by_side, width="stretch")

    # 3. Rank and score of each document under every model
    st.subheader("Rank of each document per model")
    rows = {}
    for model in models:
        for rank, doc in enumerate(results[model]["results"], 1):
            row = rows.setdefault(doc_label(doc), {})
            row[f"{model} rank"] = rank
            row[f"{model} score"] = round(doc["score"], 3)
    ranks = pd.DataFrame.from_dict(rows, orient="index")
    ordered = [f"{m} {c}" for m in models for c in ("rank", "score")]
    ranks = ranks.reindex(columns=ordered)
    rank_cols = [c for c in ordered if c.endswith("rank")]
    ranks[rank_cols] = ranks[rank_cols].astype("Int64")  # show 1, not 1.0
    ranks.index.name = "Document"
    st.dataframe(ranks, width="stretch")
    st.caption("Empty cell = the document is not in that model's top results.")

    # 4. How much the top results overlap between models
    st.subheader("Top-result overlap between models")
    top_sets = {m: {doc_label(d) for d in results[m]["results"]} for m in models}
    overlap = pd.DataFrame(
        [
            [
                f"{len(top_sets[a] & top_sets[b]) / len(top_sets[a] | top_sets[b]):.0%}"
                if top_sets[a] | top_sets[b] else "-"
                for b in models
            ]
            for a in models
        ],
        index=models,
        columns=models,
    )
    st.dataframe(overlap, width="stretch")
    st.caption("Share of documents two models have in common in their top results "
               "(100% = same documents, order ignored).")


def main() -> None:
    st.set_page_config(page_title="Search POC", layout="wide")
    st.title("Search POC")

    try:
        models = get_models()
    except requests.RequestException:
        st.error(f"Can't reach the API at {API_URL}. Is it running?")
        return

    with st.form("search"):
        query = st.text_input("Search query", "cycling carbon emissions")
        col1, col2 = st.columns(2)
        model = col1.selectbox("Ranking model", models)
        size = col2.number_input("Results", min_value=1, max_value=100, value=5)
        btn1, btn2, _ = st.columns([1, 1, 6])
        search_clicked = btn1.form_submit_button("Search")
        compare_clicked = btn2.form_submit_button("Compare all models")

    if not query.strip():
        return

    try:
        if search_clicked:
            show_results(run_search(query, model, size))
        elif compare_clicked:
            with st.spinner("Running all models..."):
                results = run_all_models(query, models, size)
            show_comparison(query, results)
    except requests.RequestException as e:
        st.error(f"Search failed: {e}")


main()