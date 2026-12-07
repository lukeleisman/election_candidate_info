"""Daniel Tobón (35th Ward) campaign site, home page "Endorsed by" grid (https://www.tobonfor35.com/).

Page read on the 2026-11-14 snapshot: <h2>Endorsed by</h2> then div.egrid with one a.ecard per endorser
(logo image with empty alt, then span.ecard-name "Name" + span.ecard-go "Visit").
endorser_name = span.ecard-name text without the "Visit" span, as in the hand rows.
"""

import sys

from .candidate_site import build_rows
from .common import collapse_whitespace, load_html

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
SNAPSHOT_EXTENSION = ".html"

URL = "https://www.tobonfor35.com/"
CANDIDATE_ID = "ALD-35-001"            # as in hand rows tobon-001..004
ENDORSEMENT_KIND = "endorsement"
CYCLE = "unclear"                      # as in the hand rows
CYCLE_EVIDENCE = ("page does not show a year; candidate applied for the 2025 vacancy, so a 2027 run is "
                  "likely (inference, not on page)")
CYCLE_EVIDENCE_ON_PAGE = ""

QUOTE_HEADING = "Endorsed by"          # the h2 above the grid
ENTRY_SELECTOR = "a.ecard span.ecard-name"
DROP_CHILD_SELECTOR = "span.ecard-go"  # the "Visit" label inside the name span
# Quote = "Endorsed by ... <name>".

# endorser_type per endorser, copied from the hand rows (see candidate_site.py OPEN QUESTION).
ENDORSER_TYPE_BY_NAME = {
    'Chicago Growth Project': ('political_org', 'tobon-001'),
    'VoteVets': ('political_org', 'tobon-002'),
    'A City That Works PAC': ('political_org', 'tobon-003'),
    'Illinois Veterans for Change': ('political_org', 'tobon-004'),
}


def parse_with_report(snapshot_path):
    soup = load_html(snapshot_path)
    entries = []
    for name_span in soup.select(ENTRY_SELECTOR):
        for label in name_span.select(DROP_CHILD_SELECTOR):
            label.decompose()
        name = collapse_whitespace(name_span.get_text())
        if name:
            entries.append((name, f"{QUOTE_HEADING} ... {name}"))
    return build_rows(sys.modules[__name__], snapshot_path, entries), []


def parse(snapshot_path):
    return parse_with_report(snapshot_path)[0]
