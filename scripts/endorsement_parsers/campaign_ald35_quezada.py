"""Anthony Quezada (35th Ward) campaign site, Endorsements page (https://www.anthonyquezada.org/endorsements).

Page read on the 2026-11-14 snapshot (Webflow): heading "Anthony is Endorsed by Our Most-Trusted
Progressive Leaders and Organizations.", then one div.review-author per endorser:
p.endorement-title (name; the class name is misspelled on the site) + p.text-14-regular (title).
endorser_name = the name only, as in the hand rows.
"""

import sys

from .candidate_site import build_rows
from .common import collapse_whitespace, load_html

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
SNAPSHOT_EXTENSION = ".html"

URL = "https://www.anthonyquezada.org/endorsements"
CANDIDATE_ID = "ALD-35-002"            # as in hand rows quezada-001..009
ENDORSEMENT_KIND = "endorsement"
CYCLE = "unclear"                      # as in the hand rows
CYCLE_EVIDENCE = "'2026 © People for Anthony'; no election year on the endorsements page"
CYCLE_EVIDENCE_ON_PAGE = ""

QUOTE_HEADING = "Anthony is Endorsed by Our Most-Trusted Progressive Leaders and Organizations."
ENTRY_SELECTOR = "div.review-author"
NAME_SELECTOR = "p.endorement-title"
TITLE_SELECTOR = "p.text-14-regular"
# Quote = QUOTE_HEADING + " ... " + "<name> <title>".

# endorser_type per endorser, copied from the hand rows (see candidate_site.py OPEN QUESTION).
ENDORSER_TYPE_BY_NAME = {
    'Delia Ramirez': ('elected_official', 'quezada-001'),
    'Graciela Guzman': ('elected_official', 'quezada-002'),
    'Jessica Vasquez': ('elected_official', 'quezada-003'),
    'Toni Preckwinkle': ('elected_official', 'quezada-004'),
    'Rossana Rodríguez Sanchez': ('elected_official', 'quezada-005'),
    'Jessie Fuentes': ('elected_official', 'quezada-006'),
    'Lilian Jimenez': ('elected_official', 'quezada-007'),
    'Omar Aquino': ('elected_official', 'quezada-008'),
    'Will Guzzardi': ('elected_official', 'quezada-009'),
}


def parse_with_report(snapshot_path):
    soup = load_html(snapshot_path)
    entries, report = [], []
    for entry in soup.select(ENTRY_SELECTOR):
        name_tag, title_tag = entry.select_one(NAME_SELECTOR), entry.select_one(TITLE_SELECTOR)
        if name_tag is None:
            report.append(f"SKIPPED entry without {NAME_SELECTOR}: {collapse_whitespace(entry.get_text())!r}")
            continue
        name = collapse_whitespace(name_tag.get_text())
        title = collapse_whitespace(title_tag.get_text()) if title_tag else ""
        entries.append((name, f"{QUOTE_HEADING} ... {name} {title}".strip()))
    return build_rows(sys.modules[__name__], snapshot_path, entries), report


def parse(snapshot_path):
    return parse_with_report(snapshot_path)[0]
