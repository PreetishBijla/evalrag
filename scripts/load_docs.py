"""Download PostgreSQL documentation pages and send them to /ingest.

Start the API first, then run:  uv run python scripts/load_docs.py
"""
import json
import urllib.request
from pathlib import Path

from evalrag.ingestion.html_to_md import html_to_markdown

DOCS = "https://www.postgresql.org/docs/17/"  # matches the pg17 image
API = "http://127.0.0.1:8000/ingest"
PAGES = [
    # backup and restore
    "app-pgdump", "app-pgrestore", "app-pg-dumpall", "backup-dump",
    "backup-file", "continuous-archiving",
    # indexes
    "indexes-intro", "indexes-types", "indexes-multicolumn", "indexes-partial",
    "indexes-expressional", "indexes-index-only-scans",
    # vacuum and maintenance
    "routine-vacuuming", "sql-vacuum", "routine-reindex",
]


def fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "EvalRAG-loader/0.1"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def ingest(source_path: str, content: str) -> dict:
    body = json.dumps({"source_path": source_path, "content": content}).encode()
    request = urllib.request.Request(API, body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.load(response)


def main() -> None:
    saved = Path("data/docs")  # Markdown copies, so you can read what was ingested
    saved.mkdir(parents=True, exist_ok=True)
    failed = []
    for page in PAGES:
        url = f"{DOCS}{page}.html"
        try:
            markdown = html_to_markdown(fetch(url))
            (saved / f"{page}.md").write_text(markdown, encoding="utf-8")
            print(page, ingest(url, markdown))
        except (OSError, ValueError) as error:
            failed.append(page)
            print(page, "FAILED:", error)
    print(f"done: {len(PAGES) - len(failed)} of {len(PAGES)} pages")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
