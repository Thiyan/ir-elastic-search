"""
collect_articles.py
-------------------
Downloads the news / blog articles for the Elasticsearch exercise
("climate change and bikeability") and saves them as JSON.

Inputs (kept in git):
  urls.txt     one URL per line; blank lines and lines starting with # are ignored
  manual/      optional: hand-copied articles for pages that cannot be downloaded
               (one JSON file each, see "Manual articles" below)

Output (NOT in git -- add "output/" to .gitignore):
  output/
    docs/doc01.json ... docNN.json   -> one JSON file per article
    all_documents.json               -> all articles in one JSON array
    bulk.ndjson                      -> ready to load with the Elasticsearch Bulk API

Each document has the fields:  id, title, date, text, link

Manual articles
  Some sites block scripts (HTTP 403) or load their text with JavaScript.
  For those, open the page in a browser, copy the text and save it as
  manual/<anything>.json:

      {
        "title": "Article title",
        "date": "2021-10-06",
        "text": "Full article text ...",
        "link": "https://www.example.com/the-article"
      }

  If "link" matches a URL in urls.txt, the manual version is used instead of
  downloading that URL (and keeps its position in the list). Manual files whose
  link is not in urls.txt are added at the end.

Setup (once):
  pip install trafilatura requests

Run:
  python collect_articles.py                          # writes to ./output
  python collect_articles.py --clean                  # delete old output first
  python collect_articles.py --output-dir data        # writes to ./data instead
  python collect_articles.py --urls-file my_urls.txt  # use another URL list
  python collect_articles.py --manual-dir my_texts    # use another manual folder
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
DEFAULT_MANUAL_DIR = SCRIPT_DIR / "manual"     # hand-copied articles (committed to git)

INDEX_NAME = "climate_bike"   # Elasticsearch index name used in bulk.ndjson
MAX_CHARS = None              # e.g. 3000 to keep texts short; None = full text
DELAY_SECONDS = 1             # pause between downloads (be polite to the sites)
TIMEOUT_SECONDS = 20

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,de;q=0.8",
}


# ---------------------------------------------------------------------------
# Command line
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
        "--manual-dir",
        type=Path,
        default=DEFAULT_MANUAL_DIR,
        help=f"folder with hand-copied article JSON files (default: {DEFAULT_MANUAL_DIR})",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="delete the output directory before running (removes stale docXX.json files)",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------

def normalize_url(url):
    """Compare URLs loosely: ignore surrounding spaces and a trailing slash."""
    return url.strip().rstrip("/")


def read_urls(path):
    """Read URLs from a text file: one per line, skipping blank lines and # comments."""
    if not path.is_file():
        raise SystemExit(f"URL file not found: {path}")
    urls = []
    seen = set()
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        url = line.split()[0]   # ignore anything after the URL on the same line
        if not url.startswith(("http://", "https://")):
            print(f"  warning: line {line_number} is not a URL, ignored: {url}")
            continue
        if normalize_url(url) in seen:
            print(f"  warning: duplicate URL on line {line_number}, ignored: {url}")
            continue
        seen.add(normalize_url(url))
        urls.append(url)
    if not urls:
        raise SystemExit(f"No URLs found in {path}")
    return urls


def read_manual_docs(folder):
    """Load hand-copied articles from folder/*.json, keyed by normalized link."""
    manual = {}
    if not folder.is_dir():
        return manual
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise SystemExit(f"Invalid JSON in {path}: {error}")
        missing = [key for key in ("title", "text", "link") if not str(data.get(key) or "").strip()]
        if missing:
            raise SystemExit(f"{path} is missing required field(s): {', '.join(missing)}")
        doc = {
            "title": data["title"].strip(),
            "date": (data.get("date") or "").strip(),
            "text": shorten(data["text"].strip()),
            "link": data["link"].strip(),
        }
        key = normalize_url(doc["link"])
        if key in manual:
            raise SystemExit(f"Two manual files use the same link: {doc['link']}")
        manual[key] = (path.name, doc)
    return manual


# ---------------------------------------------------------------------------
# Download & extraction
# ---------------------------------------------------------------------------

def download_candidates(url):
    """
    Yield (source, html) from each download method in turn, so the caller can
    try extraction on each. This way the requests fallback is also used when
    trafilatura gets a page back that turns out not to contain the article
    (e.g. a consent or bot-check page).
    """
    html = trafilatura.fetch_url(url)
    if html:
        yield "trafilatura", html
    else:
        print("    trafilatura: no page received")

    try:
        response = requests.get(url, headers=BROWSER_HEADERS, timeout=TIMEOUT_SECONDS,
                                allow_redirects=True)
    except requests.RequestException as error:
        print(f"    requests: failed ({error.__class__.__name__}: {error})")
        return
    redirect_note = f", redirected to {response.url}" if response.url != url else ""
    print(f"    requests: HTTP {response.status_code}{redirect_note}")
    if response.ok:
        yield "requests", response.text


def shorten(text):
    """Apply MAX_CHARS, cutting at the last full sentence before the limit."""
    if MAX_CHARS and len(text) > MAX_CHARS:
        cut = text[:MAX_CHARS]
        text = cut[: cut.rfind(".") + 1] or cut
    return text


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
    text = shorten((data.get("text") or "").strip())
    if not text:
        return None
    return {
        "title": (data.get("title") or "").strip(),
        "date": data.get("date") or "",   # format YYYY-MM-DD when the page provides one
        "text": text,
        "link": url,
    }


def fetch_article(url):
    """Try every download method until one yields extractable article text."""
    for source, html in download_candidates(url):
        doc = extract(html, url)
        if doc:
            return doc
        print(f"    {source}: page downloaded but no article text found "
              f"(bot check, consent page or JavaScript-only content?)")
    return None


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def write_json(path, data, **kwargs):
    """Write JSON atomically: write to a temp file, then rename it into place."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, **kwargs), encoding="utf-8")
    tmp.replace(path)


def write_bulk(path, documents):
    """Bulk file for Elasticsearch: one action line + one document line per article."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as bulk:
        for doc in documents:
            bulk.write(json.dumps({"index": {"_index": INDEX_NAME, "_id": str(doc["id"])}}) + "\n")
            bulk.write(json.dumps(doc, ensure_ascii=False) + "\n")
    tmp.replace(path)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    args = parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    urls_file = args.urls_file.expanduser().resolve()
    manual_dir = args.manual_dir.expanduser().resolve()

    if output_dir in (SCRIPT_DIR, SCRIPT_DIR.parent, Path.home(), Path(output_dir.anchor)):
        raise SystemExit(f"Refusing to use {output_dir} as output directory; pick a dedicated folder.")
    if output_dir == manual_dir or manual_dir.is_relative_to(output_dir):
        raise SystemExit("The manual folder must not be inside the output folder (it would be deleted by --clean).")

    urls = read_urls(urls_file)
    manual = read_manual_docs(manual_dir)
    print(f"Read {len(urls)} URLs from {urls_file}")
    print(f"Read {len(manual)} manual article(s) from {manual_dir}")

    if args.clean and output_dir.exists():
        shutil.rmtree(output_dir)
    docs_dir = output_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    print(f"Writing output to {output_dir}\n")

    documents = []
    failed = []
    used_manual = set()

    def add(doc, origin):
        doc = {"id": len(documents) + 1, **doc}   # ids stay 1, 2, 3 ... without gaps
        documents.append(doc)
        file_path = docs_dir / f"doc{doc['id']:02d}.json"
        write_json(file_path, doc, indent=2)
        print(f"    -> saved {file_path.name} [{origin}]: \"{doc['title'][:60]}\" "
              f"({doc['date'] or 'no date'}, {len(doc['text'])} chars)")

    for number, url in enumerate(urls, start=1):
        print(f"[{number:02d}/{len(urls)}] {url}")
        key = normalize_url(url)

        if key in manual:
            file_name, doc = manual[key]
            used_manual.add(key)
            add(doc, f"manual/{file_name}")
            continue

        doc = fetch_article(url)
        if doc:
            add(doc, "downloaded")
        else:
            print("    -> skipped")
            failed.append(url)

        if number < len(urls):
            time.sleep(DELAY_SECONDS)

    # Manual articles whose link is not in urls.txt go at the end
    extra = [key for key in manual if key not in used_manual]
    if extra:
        print("\nManual articles not listed in the URL file:")
    for key in extra:
        file_name, doc = manual[key]
        print(f"  {doc['link']}")
        add(doc, f"manual/{file_name}")

    write_json(output_dir / "all_documents.json", documents, indent=2)
    write_bulk(output_dir / "bulk.ndjson", documents)

    # Remove docXX.json files left over from an earlier run with more documents
    for stale in docs_dir.glob("doc*.json"):
        number = stale.stem[3:]
        if number.isdigit() and int(number) > len(documents):
            stale.unlink()

    print(f"\nDone: {len(documents)} documents saved to {output_dir}")
    if failed:
        print(f"\nCould not get {len(failed)} article(s). Copy the text by hand into "
              f"{manual_dir}/<name>.json (see the top of this script), or replace the link:")
        for url in failed:
            print("  -", url)
    missing_dates = [d["id"] for d in documents if not d["date"]]
    if missing_dates:
        print(f"\nNo date found for doc ids {missing_dates}: add one via a manual file if needed.")


if __name__ == "__main__":
    main()
    