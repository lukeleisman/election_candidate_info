"""Bennett Lawson (44th Ward) campaign site, Endorsements page (https://www.bennettfor44.com/endorsements).

Page read on the 2026-11-14 and 2026-11-24 snapshots (Squarespace): inside <main>, a run of text
blocks (.sqs-html-content), one per endorser, after the block whose text is "Endorsements" and before
the contact block (STOP_PATTERN). endorser_name = the whole block text with titles ("IL Treasurer
Michael Frerichs"), as in the hand rows.
"""

import re
import sys

from .candidate_site import build_rows
from .common import collapse_whitespace, load_html

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
SNAPSHOT_EXTENSION = ".html"

URL = "https://www.bennettfor44.com/endorsements"
CANDIDATE_ID = "ALD-44-003"            # as in hand rows lawson-001..012
ENDORSEMENT_KIND = "endorsement"
CYCLE = "unclear"                      # as in the hand rows (reason below)
CYCLE_EVIDENCE = "no year on page; 'IL State Rep Nominee Paul Kendrick' suggests written in 2026 before Nov 3"
CYCLE_EVIDENCE_ON_PAGE = ""

BLOCK_SELECTOR = "main .sqs-html-content"
LIST_HEADING_TEXT = "Endorsements"     # the block that starts the list
# The first block matching this ends the list (the campaign e-mail address, then "Paid for by").
STOP_PATTERN = re.compile(r"@bennettfor44\.com|^Paid for by")
# Quote = "Endorsements ... <block text>".

# endorser_type per endorser, copied from the hand rows (see candidate_site.py OPEN QUESTION).
ENDORSER_TYPE_BY_NAME = {
    'Abundant Housing Illinois': ('advocacy_org', 'lawson-001'),
    '44th Ward Democrats': ('party_or_ward_org', 'lawson-002'),
    'Sierra Club': ('advocacy_org', 'lawson-003'),
    'IL Treasurer Michael Frerichs': ('elected_official', 'lawson-004'),
    'US Congressman Mike Quigley': ('elected_official', 'lawson-005'),
    'US Congresswoman Jan Schakowsky': ('elected_official', 'lawson-006'),
    'US Congresswoman Robin Kelly': ('elected_official', 'lawson-007'),
    'IL State Senator Sara Feigenholtz': ('elected_official', 'lawson-008'),
    'IL State Rep Margaret Croke': ('elected_official', 'lawson-009'),
    'IL State Rep Ann Williams': ('elected_official', 'lawson-010'),
    'IL State Rep Nominee Paul Kendrick': ('elected_official', 'lawson-011'),
    'Chicago Growth Project': ('political_org', 'lawson-012'),
}


def parse_with_report(snapshot_path):
    soup = load_html(snapshot_path)
    entries, in_list, found_heading = [], False, False
    for block in soup.select(BLOCK_SELECTOR):
        text = collapse_whitespace(block.get_text(" "))
        if not in_list:
            if text == LIST_HEADING_TEXT:
                in_list, found_heading = True, True
            continue
        if STOP_PATTERN.search(text):
            break
        if text:
            entries.append((text, f"{LIST_HEADING_TEXT} ... {text}"))
    report = [] if found_heading else [f"block {LIST_HEADING_TEXT!r} not found"]
    return build_rows(sys.modules[__name__], snapshot_path, entries), report


def parse(snapshot_path):
    return parse_with_report(snapshot_path)[0]
