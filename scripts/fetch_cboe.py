"""Download candidate documents from the Chicago Board of Elections (CBOE) pages in CBOE_PAGES.

Saves, verbatim, under data/raw/cboe/ (gitignored):
  - the candidates page HTML itself, once per run, named by retrieval time
  - every linked document whose link text matches CBOE_DOCUMENT_PATTERNS

Documents are never overwritten. CBOE puts a timestamp in the file name of
each new filing report (e.g. "Candidate Filing Report_20261026174516936.pdf"),
so later reports land next to earlier ones and can be compared. A document
already on disk under the same name is re-checked with a HEAD request
(RECHECK_EXISTING_DOCUMENTS): if the server's Last-Modified differs from the
newest saved copy, the new version is saved NEXT TO it as
"<name>__<retrieved_at><extension>"; if not, an "unchanged" row is written to
the manifest (so "checked on" dates are true). Added 2026-11-24 (user): CBOE
could re-post an updated list under the same file name.

Every download is recorded in data/raw/cboe/manifest.json: URL, link text,
local path, retrieved_at (UTC), HTTP status, bytes, sha256, Last-Modified.

Usage:
  python scripts/fetch_cboe.py
"""

import hashlib
import json
import re
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

# ---------------------------------------------------------------------------
# Configuration — every choice about what to fetch lives here.
# ---------------------------------------------------------------------------

CBOE_CANDIDATES_PAGE = "https://chicagoelections.gov/getting-ballot/candidates"
# Pages scanned for document links: (label used in the saved page's file name, URL).
# Electoral Board page added 2026-12-01 (user pointed to it): from late November it carried the newer Candidate
# Lists (11/25/2026) and the Summary of Decisions, while the candidates page still linked the 10/27 list.
CBOE_PAGES = [
    ("candidates_page", CBOE_CANDIDATES_PAGE),
    ("electoral_board_page", "https://chicagoelections.gov/getting-ballot/petition-filing-chicago-electoral-board"),
]

# Link texts (case-insensitive regular expressions) whose documents we keep.
# Checked against the page on 2026-10-27; the link texts then were
#   "Candidate Filing Report", "Click here for the full Candidate List for ...",
#   "Ballot Placement Lottery Results for ...", "Library of Electoral Board Decisions",
#   "Index of Electoral Board Decisions".
# Forms (waivers, subpoenas, ...) and guides are deliberately not fetched.
CBOE_DOCUMENT_PATTERNS = [
    r"candidate filing report",
    r"candidate list",
    r"ballot placement lottery",
    r"electoral board decisions",
    # Added 2026-12-01, as worded on the Electoral Board page that day:
    r"candidate and referenda list",     # "Candidate and Referenda List" -> Candidate List_20261125-1.pdf
    r"summary of decisions",             # "Summary of Decisions with Linked Case Documents: Updated ..."
]

# The CBOE web server and its blob storage have rejected non-browser clients
# in the past (WebFetch got 403 on related sites), so send a browser User-Agent.
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)

# Pause between document downloads, to be polite to the server.
SECONDS_BETWEEN_REQUESTS = 2

REQUEST_TIMEOUT_SECONDS = 60

# Re-check documents already on disk (one HEAD request each) and save a new copy when the server's
# Last-Modified differs from the newest saved copy. False = skip any document already on disk (old behavior).
RECHECK_EXISTING_DOCUMENTS = True

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "data" / "raw" / "cboe"
DOCUMENTS_DIR = OUTPUT_DIR / "documents"
PAGES_DIR = OUTPUT_DIR / "pages"
MANIFEST_PATH = OUTPUT_DIR / "manifest.json"


def utc_now_text():
    """Current UTC time as ISO-8601 text, to the second."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_manifest():
    """Return the list of earlier download records (empty on first run)."""
    if MANIFEST_PATH.exists():
        return json.loads(MANIFEST_PATH.read_text())
    return []


def save_manifest(records):
    MANIFEST_PATH.write_text(json.dumps(records, indent=2) + "\n")


def local_path_for(document_url):
    """Local path for a document: documents/<blob folder>/<original file name>.

    The blob URLs look like .../prod/2026-10/<name>.pdf; the "2026-10" folder
    is kept so two documents with the same name in different months don't collide.
    URLs on other hosts (app.chicagoelections.com/...) use their last folder name.
    """
    url_path = urllib.parse.unquote(urllib.parse.urlparse(document_url).path)
    path_parts = [part for part in url_path.split("/") if part]
    file_name = path_parts[-1]
    folder_name = path_parts[-2] if len(path_parts) >= 2 else "root"
    return DOCUMENTS_DIR / folder_name / file_name


def download(session, url):
    """GET a URL; return (response, content bytes). Raises on HTTP errors."""
    response = session.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response, response.content


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    DOCUMENTS_DIR.mkdir(exist_ok=True)
    PAGES_DIR.mkdir(exist_ok=True)
    manifest = load_manifest()

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    # 1. Each page in CBOE_PAGES, saved every run (they change as CBOE posts new lists).
    wanted_links = []
    for page_label, page_url in CBOE_PAGES:
        if wanted_links:
            time.sleep(SECONDS_BETWEEN_REQUESTS)
        retrieved_at = utc_now_text()
        page_response, page_bytes = download(session, page_url)
        page_path = PAGES_DIR / f"{page_label}_{retrieved_at.replace(':', '')}.html"
        page_path.write_bytes(page_bytes)
        manifest.append({
            "kind": "page",
            "url": page_url,
            "local_path": str(page_path.relative_to(OUTPUT_DIR)),
            "retrieved_at": retrieved_at,
            "http_status": page_response.status_code,
            "bytes": len(page_bytes),
            "sha256": hashlib.sha256(page_bytes).hexdigest(),
        })
        print(f"page: {page_url} -> {page_path.name} ({len(page_bytes):,} bytes)")

        # 2. Find links whose text matches one of the patterns (a URL linked from both pages is kept once).
        soup = BeautifulSoup(page_bytes, "html.parser")
        for anchor in soup.find_all("a", href=True):
            link_text = anchor.get_text(" ", strip=True)
            if any(re.search(pattern, link_text, re.IGNORECASE) for pattern in CBOE_DOCUMENT_PATTERNS):
                # Hrefs contain raw spaces; quote them so requests sends a valid URL.
                absolute_url = urllib.parse.urljoin(page_url, anchor["href"])
                quoted_url = urllib.parse.quote(urllib.parse.unquote(absolute_url), safe=":/?&=%")
                if quoted_url not in {url for _, url in wanted_links}:
                    wanted_links.append((link_text, quoted_url))
    print(f"{len(wanted_links)} matching document links")

    # 3. Download each new document; re-check ones already on disk (RECHECK_EXISTING_DOCUMENTS).
    for link_text, document_url in wanted_links:
        destination = local_path_for(document_url)
        if destination.exists():
            if not RECHECK_EXISTING_DOCUMENTS:
                print(f"  skip (already have): {destination.relative_to(OUTPUT_DIR)}")
                continue
            # Newest saved copy of this URL (downloads only; "unchanged" rows carry the same Last-Modified).
            saved = [row for row in manifest if row.get("url") == document_url and row.get("kind") == "document"]
            saved_last_modified = saved[-1].get("last_modified") if saved else None
            time.sleep(SECONDS_BETWEEN_REQUESTS)
            checked_at = utc_now_text()
            head = session.head(document_url, timeout=REQUEST_TIMEOUT_SECONDS, allow_redirects=True)
            head.raise_for_status()
            server_last_modified = head.headers.get("Last-Modified")
            if server_last_modified is not None and server_last_modified == saved_last_modified:
                manifest.append({
                    "kind": "document_unchanged",
                    "link_text": link_text,
                    "url": document_url,
                    "local_path": saved[-1]["local_path"],
                    "retrieved_at": checked_at,
                    "http_status": head.status_code,
                    "last_modified": server_last_modified,
                })
                print(f"  unchanged (Last-Modified {server_last_modified}): {saved[-1]['local_path']}")
                continue
            # Changed (or no Last-Modified to compare): keep the old file, save the new one beside it.
            destination = destination.with_name(
                f"{destination.stem}__{checked_at.replace(':', '')}{destination.suffix}")
            print(f"  CHANGED on server (saved {saved_last_modified}, now {server_last_modified}): "
                  f"new copy -> {destination.relative_to(OUTPUT_DIR)}")
        time.sleep(SECONDS_BETWEEN_REQUESTS)
        retrieved_at = utc_now_text()
        response, content = download(session, document_url)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        manifest.append({
            "kind": "document",
            "link_text": link_text,
            "url": document_url,
            "local_path": str(destination.relative_to(OUTPUT_DIR)),
            "retrieved_at": retrieved_at,
            "http_status": response.status_code,
            "bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
            "last_modified": response.headers.get("Last-Modified"),
        })
        print(f"  got: {destination.relative_to(OUTPUT_DIR)} ({len(content):,} bytes)")

    save_manifest(manifest)
    print(f"manifest: {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
