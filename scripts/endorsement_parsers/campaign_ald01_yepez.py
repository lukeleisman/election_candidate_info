"""Laura Yepez (1st Ward) campaign site, Endorsements page (https://laura-yepez.squarespace.com/endorsements).

Page read on the 2026-11-14 and 2026-11-24 snapshots: four Squarespace list sections (see squarespace.py)
titled "Elected Leaders", "LSC Endorsements", "Community Endorsements", "Small Business Endorsements".
Each item title is "Name - Role" (e.g. "Margaret Croke - State Comptroller Elect"), followed by a
testimonial. endorser_name = the part before the first NAME_ROLE_SEPARATOR, as in the hand rows.
"""

import sys

from .candidate_site import build_rows
from .common import load_html
from .squarespace import list_items

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
SNAPSHOT_EXTENSION = ".html"

URL = "https://laura-yepez.squarespace.com/endorsements"
CANDIDATE_ID = "ALD-01-003"            # as in hand rows yepez-001..036
ENDORSEMENT_KIND = "endorsement"
CYCLE = "2027"                         # as in the hand rows (reason below)
CYCLE_EVIDENCE = ("titles 'State Comptroller Elect', 'Cook County Assessor Elect' (elected Nov 3, 2026), "
                  "so the list postdates the 2026 general")
# If these words leave the page (e.g. after the officials take office), the cycle falls back to
# common.CYCLE_IF_EVIDENCE_MISSING and the user re-decides.
CYCLE_EVIDENCE_ON_PAGE = "State Comptroller Elect"

# The list sections that hold endorsements (exact .list-section-title text).
ENDORSEMENT_LIST_TITLES = ["Elected Leaders", "LSC Endorsements", "Community Endorsements",
                           "Small Business Endorsements"]
NAME_ROLE_SEPARATOR = " - "
# Quote = "<list title> ... <item title>" (the hand rows used the page heading "Endorsements" instead of
# the list title; both are on the page).

# endorser_type per endorser, copied from the hand rows (see candidate_site.py OPEN QUESTION).
ENDORSER_TYPE_BY_NAME = {
    'Margaret Croke': ('elected_official', 'yepez-001'),
    'Pat Hynes': ('elected_official', 'yepez-002'),
    'Paul Kendrick': ('elected_official', 'yepez-003'),
    'Paul Rosenfeld': ('elected_official', 'yepez-004'),
    'Amy Zemnick': ('person', 'yepez-005'),
    'Ami Martin': ('person', 'yepez-006'),
    'Jeff Millitante': ('person', 'yepez-007'),
    'Leslie Gonzalez': ('person', 'yepez-008'),
    'Zach Hofeld': ('person', 'yepez-009'),
    'Elaine Coorens': ('person', 'yepez-010'),
    'Steve Jensen': ('person', 'yepez-011'),
    'Linda Buczyna': ('person', 'yepez-012'),
    'Doug Wood': ('person', 'yepez-013'),
    'Bob Zwolinski': ('person', 'yepez-014'),
    'Colby Ganz': ('person', 'yepez-015'),
    'Grant Drutchas': ('person', 'yepez-016'),
    'Kit Graham': ('person', 'yepez-017'),
    'Tom Lupa': ('person', 'yepez-018'),
    'Drew Wasserman': ('person', 'yepez-019'),
    'Alma Wieser': ('person', 'yepez-020'),
    'Catherine Crews': ('person', 'yepez-021'),
    'Tim Gillengerten': ('person', 'yepez-022'),
    'Chris Foreit': ('person', 'yepez-023'),
    'Emily Gloekler': ('person', 'yepez-024'),
    'Felippa Janik': ('person', 'yepez-025'),
    'Ashlee Scodari': ('person', 'yepez-026'),
    'Mark Hinrichs': ('person', 'yepez-027'),
    'Tina Wilkinson': ('person', 'yepez-028'),
    'Kimberly Lowery': ('person', 'yepez-029'),
    'Megan Burton': ('person', 'yepez-030'),
    'Eli Mancha': ('person', 'yepez-031'),
    'Brynn Scheinberg': ('person', 'yepez-032'),
    'Trudy Robinson': ('person', 'yepez-033'),
    'Tyler Brandon': ('person', 'yepez-034'),
    'Aby Fewel': ('person', 'yepez-035'),
    'David Schneider': ('person', 'yepez-036'),
}


def parse_with_report(snapshot_path):
    soup = load_html(snapshot_path)
    items, titles_found = list_items(soup, ENDORSEMENT_LIST_TITLES)
    report = [f"list title on page not in ENDORSEMENT_LIST_TITLES (not read): {title!r}"
              for title in titles_found if title not in ENDORSEMENT_LIST_TITLES]
    entries = []
    for list_title, item_title, _description in items:
        endorser_name = item_title.split(NAME_ROLE_SEPARATOR, 1)[0].strip()
        entries.append((endorser_name, f"{list_title} ... {item_title}"))
    return build_rows(sys.modules[__name__], snapshot_path, entries), report


def parse(snapshot_path):
    return parse_with_report(snapshot_path)[0]
