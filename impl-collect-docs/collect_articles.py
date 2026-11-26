"""
collect_articles.py
-------------------
Downloads the news / blog articles for the Elasticsearch exercise
("climate change and bikeability") and saves them as JSON.

The URLs are read from a text file (default: urls.txt next to this script),
one URL per line. Blank lines and lines starting with # are ignored.

All generated files go into ONE output directory (default: ./output next to
this script), so the whole folder can be ignored by git with a single line
in .gitignore:

    output/

Output layout:
  output/
    docs/doc01.json ... docs/doc20.json   -> one JSON file per article
    all_documents.json                    -> all articles in one JSON array
    bulk.ndjson                           -> ready to load with the Elasticsearch Bulk API

Each document has the fields:  id, title, date, text, link

Setup (once):
  pip install trafilatura requests

Run:
  python collect_articles.py                      # writes to ./output
  python collect_articles.py --output-dir data    # writes to ./data instead
  python collect_articles.py --urls-file my_urls.txt   # use another URL list
  COLLECT_OUTPUT_DIR=/tmp/articles python collect_articles.py
"""

import argparse
import json
import os
import shutil
import time
from pathlib import Path

import requests
import trafilatura

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT_DIR = SCRIPT_DIR / "output"     # add "output/" to .gitignore
OUTPUT_DIR_ENV_VAR = "COLLECT_OUTPUT_DIR"      # optional override via environment
DEFAULT_URLS_FILE = SCRIPT_DIR / "urls.txt"    # one URL per line, # for comments

INDEX_NAME = "climate_bike"   # Elasticsearch index name used in bulk.ndjson
MAX_CHARS = None              # e.g. 3000 to keep texts short; None = full text
DELAY_SECONDS = 1             # pause between downloads (be polite to the sites)


BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(description="Download articles for the Elasticsearch exercise.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(os.environ.get(OUTPUT_DIR_ENV_VAR, DEFAULT_OUTPUT_DIR)),
        help=f"directory for all generated files (default: {DEFAULT_OUTPUT_DIR}, "
             f"or ${OUTPUT_DIR_ENV_VAR} if set)",
    )
    parser.add_argument(
        "--urls-file",
        type=Path,
        default=DEFAULT_URLS_FILE,
        help=f"text file with one URL per line; blank lines and # comments are ignored "
             f"(default: {DEFAULT_URLS_FILE})",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="delete the output directory before running (removes stale docXX.json files)",
    )
    return parser.parse_args()


def read_urls(path):
    """Read URLs from a text file: one per line, skipping blank lines and # comments."""
    if not path.is_file():
        raise SystemExit(f"URL file not found: {path}")
    urls = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        urls.append(line.split()[0])   # ignore anything after the URL on the same line
    if not urls:
        raise SystemExit(f"No URLs found in {path}")
    return urls


def write_json(path, data, **kwargs):
    """Write JSON atomically: write to a temp file, then rename it into place."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, **kwargs), encoding="utf-8")
    tmp.replace(path)


def download(url):
    """Download a page. Try trafilatura first, then requests with a browser user agent."""
    html = trafilatura.fetch_url(url)
    if html:
        return html
    try:
        response = requests.get(url, headers=BROWSER_HEADERS, timeout=20)
        response.raise_for_status()
        return response.text
    except requests.RequestException as error:
        print(f"    download failed: {error}")
        return None


def extract(html, url):
    """Pull title, date and main text out of the page HTML."""
    result = trafilatura.extract(
        html,
        url=url,
        output_format="json",
        with_metadata=True,
        include_comments=False,   # skip reader comments (e.g. on road.cc)
        include_tables=False,
    )
    if not result:
        return None
    data = json.loads(result)

    text = (data.get("text") or "").strip()
    if MAX_CHARS and len(text) > MAX_CHARS:
        # cut at the last full sentence before the limit
        cut = text[:MAX_CHARS]
        text = cut[: cut.rfind(".") + 1] or cut

    return {
        "title": (data.get("title") or "").strip(),
        "date": data.get("date") or "",   # format YYYY-MM-DD when the page provides one
        "text": text,
        "link": url,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    args = parse_args()
    output_dir = args.output_dir.expanduser().resolve()

    if output_dir in (SCRIPT_DIR, SCRIPT_DIR.parent, Path.home(), Path(output_dir.anchor)):
        raise SystemExit(f"Refusing to use {output_dir} as output directory; pick a dedicated folder.")

    if args.clean and output_dir.exists():
        shutil.rmtree(output_dir)

    urls = read_urls(args.urls_file.expanduser().resolve())
    print(f"Read {len(urls)} URLs from {args.urls_file}")

    docs_dir = output_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    print(f"Writing output to {output_dir}\n")

    documents = []
    failed = []

    for number, url in enumerate(urls, start=1):
        print(f"[{number:02d}/{len(urls)}] {url}")
        html = download(url)
        doc = extract(html, url) if html else None

        if not doc or not doc["text"]:
            print("    -> no text extracted, skipped")
            failed.append(url)
            continue

        doc = {"id": len(documents) + 1, **doc}   # ids stay 1, 2, 3 ... without gaps
        documents.append(doc)

        file_path = docs_dir / f"doc{doc['id']:02d}.json"
        write_json(file_path, doc, indent=2)
        print(f"    -> saved {file_path.name}: \"{doc['title'][:60]}\" ({doc['date'] or 'no date'}, "
              f"{len(doc['text'])} chars)")

        if number < len(urls):
            time.sleep(DELAY_SECONDS)

    # All documents in one file
    write_json(output_dir / "all_documents.json", documents, indent=2)

    # Bulk file for Elasticsearch: one action line + one document line per article
    bulk_path = output_dir / "bulk.ndjson"
    tmp_bulk = bulk_path.with_suffix(".ndjson.tmp")
    with open(tmp_bulk, "w", encoding="utf-8", newline="\n") as bulk:
        for doc in documents:
            bulk.write(json.dumps({"index": {"_index": INDEX_NAME, "_id": str(doc["id"])}}) + "\n")
            bulk.write(json.dumps(doc, ensure_ascii=False) + "\n")
    tmp_bulk.replace(bulk_path)

    print(f"\nDone: {len(documents)} documents saved to {output_dir}")
    if failed:
        print("Could not extract (replace with another link, or copy the text by hand):")
        for url in failed:
            print("  -", url)
    missing_dates = [d["id"] for d in documents if not d["date"]]
    if missing_dates:
        print(f"No date found for doc ids {missing_dates}: fill these in by hand.")


if __name__ == "__main__":
    main()
    