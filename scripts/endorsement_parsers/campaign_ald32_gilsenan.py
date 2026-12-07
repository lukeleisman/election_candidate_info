"""Patrick Gilsenan (32nd Ward) campaign site, Endorsements list (https://www.patrickfor32.com/).

Page read on the 2026-11-14 and 2026-11-24 snapshots: one Squarespace list section (see squarespace.py)
titled "Endorsements"; each item title is the endorser ("Drake Warren", "Abundant Housing Illinois") and
the description is a role ("19th Police District Councilor") or, for one org, its full name.
endorser_name = the item title, except where ENDORSER_NAME_FROM_HAND_ROWS says otherwise.
"""

import sys

from .candidate_site import build_rows
from .common import load_html
from .squarespace import list_items

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
SNAPSHOT_EXTENSION = ".html"

URL = "https://www.patrickfor32.com/"
CANDIDATE_ID = "ALD-32-002"            # as in hand rows gilsenan-001..007
ENDORSEMENT_KIND = "endorsement"
CYCLE = "2027"                         # as in the hand rows
CYCLE_EVIDENCE = "page lists election dates 'February 23, 2027'"
CYCLE_EVIDENCE_ON_PAGE = "February 23, 2027"

ENDORSEMENT_LIST_TITLES = ["Endorsements"]
# Quote = "<list title> ... <item title> <description lines>" (all on the page, in that order).

# Item title -> endorser_name, where the hand row joined title and description (gilsenan-006).
ENDORSER_NAME_FROM_HAND_ROWS = {
    "The People's 32nd": "The People's 32nd, 32nd Ward Independent Political Organization",   # gilsenan-006
}

# endorser_type per endorser, copied from the hand rows (see candidate_site.py OPEN QUESTION).
ENDORSER_TYPE_BY_NAME = {
    'Drake Warren': ('elected_official', 'gilsenan-001'),
    'Sam Schoenburg': ('elected_official', 'gilsenan-002'),
    'Jenny Schaffer': ('elected_official', 'gilsenan-003'),
    'Maurilio Garcia': ('elected_official', 'gilsenan-004'),
    'Abundant Housing Illinois': ('advocacy_org', 'gilsenan-005'),
    "The People's 32nd, 32nd Ward Independent Political Organization": ('political_org', 'gilsenan-006'),
    'Better Streets Chicago Action Fund': ('advocacy_org', 'gilsenan-007'),
}


def parse_with_report(snapshot_path):
    soup = load_html(snapshot_path)
    items, titles_found = list_items(soup, ENDORSEMENT_LIST_TITLES)
    report = [f"list title on page not in ENDORSEMENT_LIST_TITLES (not read): {title!r}"
              for title in titles_found if title not in ENDORSEMENT_LIST_TITLES]
    entries = []
    for list_title, item_title, description_lines in items:
        endorser_name = ENDORSER_NAME_FROM_HAND_ROWS.get(item_title, item_title)
        quote = " ".join([f"{list_title} ... {item_title}"] + description_lines)
        entries.append((endorser_name, quote))
    return build_rows(sys.modules[__name__], snapshot_path, entries), report


def parse(snapshot_path):
    return parse_with_report(snapshot_path)[0]
