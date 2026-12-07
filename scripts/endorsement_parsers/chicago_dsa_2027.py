"""Chicago DSA, "Announcing Chicago DSA's 2027 Endorsements" (one blog post, HTML snapshot).

Page read on the 2026-11-14 snapshot: one paragraph in div.entry-content names the six candidates, each
as <strong>Name</strong> followed by "(25th Ward)". The post date is in <time datetime="2026-08-15...">.
"""

import re

from .common import (collapse_whitespace, cycle_fields, join_notes, load_html, new_row, source_id_of,
                     text_file_for)

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
SNAPSHOT_EXTENSION = ".html"

URL = "https://chicagodsa.org/2026/08/15/announcing-chicago-dsas-2027-endorsements/"   # registry URL

# Fixed values, copied from the hand-entered rows dsa2027-001..006.
ENDORSER_NAME = "Chicago DSA"
ENDORSER_TYPE = "political_org"
ENDORSEMENT_KIND = "endorsement"       # "members recently voted to endorse six candidates"
OFFICE_RAW = "City Council"            # "in the 2027 City Council elections"
CYCLE = "2027"
CYCLE_EVIDENCE = "Announcing Chicago DSA's 2027 Endorsements ... in the 2027 City Council elections"
# Words that must be on the page for CYCLE to stand (else common.CYCLE_IF_EVIDENCE_MISSING).
CYCLE_EVIDENCE_ON_PAGE = "in the 2027 City Council elections"

# Where the list is: the <p> inside ARTICLE_SELECTOR whose text contains LIST_PARAGRAPH_ANCHOR.
ARTICLE_SELECTOR = "div.entry-content p"
LIST_PARAGRAPH_ANCHOR = "voted to endorse"
# Each candidate: a <strong> name, then the ward in parentheses right after it.
CANDIDATE_TAG = "strong"
WARD_AFTER_NAME = re.compile(r"^\s*\((\d+)(?:st|nd|rd|th) Ward\)")
WARD_TEXT_AFTER_NAME = re.compile(r"^\s*\(([^)]*)\)")

# Quote = the sentence that says they endorse (this regex, on the paragraph text) + " ... " +
# "Name (Nth Ward)", the format of the hand rows.
QUOTE_LEAD = re.compile(r"Chicago DSA members recently voted to endorse .*? elections!")

# announced_on: the post's <time datetime=...> (first 10 characters = YYYY-MM-DD).
DATE_SELECTOR = "time[datetime]"


def parse_with_report(snapshot_path):
    source_id = source_id_of(snapshot_path)
    text_path = text_file_for(snapshot_path)
    soup = load_html(snapshot_path)
    report = []

    paragraphs = [p for p in soup.select(ARTICLE_SELECTOR) if LIST_PARAGRAPH_ANCHOR in p.get_text()]
    if len(paragraphs) != 1:
        return [], [f"expected 1 paragraph containing {LIST_PARAGRAPH_ANCHOR!r}, found {len(paragraphs)}"]
    paragraph = paragraphs[0]
    paragraph_text = collapse_whitespace(paragraph.get_text())
    lead_match = QUOTE_LEAD.search(paragraph_text)
    if not lead_match:
        return [], ["QUOTE_LEAD not found in the list paragraph"]

    time_tag = soup.select_one(DATE_SELECTOR)
    announced_on = time_tag["datetime"][:10] if time_tag else ""
    cycle, cycle_evidence, cycle_note = cycle_fields(text_path, CYCLE, CYCLE_EVIDENCE, CYCLE_EVIDENCE_ON_PAGE)

    rows = []
    for name_tag in paragraph.find_all(CANDIDATE_TAG):
        name = collapse_whitespace(name_tag.get_text())
        following_text = str(name_tag.next_sibling or "")
        ward_match = WARD_AFTER_NAME.match(following_text)
        ward_text_match = WARD_TEXT_AFTER_NAME.match(following_text)
        if not ward_match:
            report.append(f"SKIPPED {name!r}: no '(Nth Ward)' right after the name")
            continue
        rows.append(new_row(
            source_id, text_path,
            endorser_name=ENDORSER_NAME,
            endorser_type=ENDORSER_TYPE,
            endorsement_kind=ENDORSEMENT_KIND,
            candidate_name_raw=name,
            office_raw=OFFICE_RAW,
            ward_raw=ward_match.group(1),
            cycle=cycle,
            cycle_evidence=cycle_evidence,
            quote=f"{lead_match.group(0)} ... {name} ({ward_text_match.group(1)})",
            url=URL,
            announced_on=announced_on,
            notes=join_notes(cycle_note),
        ))
    return rows, report


def parse(snapshot_path):
    return parse_with_report(snapshot_path)[0]
