"""Streamlit UI for the search API.  Run:  uv run streamlit run ui/streamlit_app.py"""
import os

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


def main() -> None:
    st.set_page_config(page_title="Search POC")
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
        submitted = st.form_submit_button("Search")

    if submitted and query.strip():
        try:
            show_results(run_search(query, model, size))
        except requests.RequestException as e:
            st.error(f"Search failed: {e}")


main()
