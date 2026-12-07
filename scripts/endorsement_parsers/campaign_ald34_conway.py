"""Bill Conway (34th Ward) campaign site, Endorsements page (https://www.newdayconway.com/endorsements/).

Page read on the 2026-11-14 snapshot: a <section> with <h2>Proudly Endorsed By</h2>, then groups
<h4>Elected Officials</h4>, <h4>Organized Labor</h4>, <h4>Organizations</h4>, <h4>Media</h4>, each
followed by one <p> per endorser (Media items are links). Empty <p> (a non-breaking space) separate the
groups. endorser_name = the whole <p> text including titles ("U.S. Senator Tammy Duckworth"), as in the
hand rows.
"""

import sys

from .candidate_site import build_rows
from .common import collapse_whitespace, load_html

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
SNAPSHOT_EXTENSION = ".html"

URL = "https://www.newdayconway.com/endorsements/"
CANDIDATE_ID = "ALD-34-001"            # as in hand rows conway-001..034
ENDORSEMENT_KIND = "endorsement"
CYCLE = "unclear"                      # as in the hand rows (reason below)
CYCLE_EVIDENCE = ("no year on page; lists the Chicago Tribune, which had not published 2027 aldermanic "
                  "endorsements as of 2026-11-04, so this may be the 2023 list")
CYCLE_EVIDENCE_ON_PAGE = ""

LIST_HEADING_TEXT = "Proudly Endorsed By"   # the h2 that starts the list
LIST_HEADING_TAG = "h2"
GROUP_HEADING_TAG = "h4"                    # "Elected Officials", "Organized Labor", ...
ENTRY_TAG = "p"
# Quote = "<h2 text> ... <h4 group> ... <entry>".

# endorser_type per endorser, copied from the hand rows (see candidate_site.py OPEN QUESTION).
ENDORSER_TYPE_BY_NAME = {
    'U.S. Senator Tammy Duckworth': ('elected_official', 'conway-001'),
    'U.S. Senator Dick Durbin': ('elected_official', 'conway-002'),
    'Congressman Mike Quigley': ('elected_official', 'conway-003'),
    'Governor JB Pritzker': ('elected_official', 'conway-004'),
    'Former Secretary of State Jesse White': ('former_official', 'conway-005'),
    'Secretary of State Alexi Giannoulias': ('elected_official', 'conway-006'),
    'Cook County Commissioner Bill Lowry': ('elected_official', 'conway-007'),
    'State Senator Mattie Hunter': ('elected_official', 'conway-008'),
    'State Representative Lakesia Collins': ('elected_official', 'conway-009'),
    'State Representative Omar Williams': ('elected_official', 'conway-010'),
    'State Representative Margaret Croke': ('elected_official', 'conway-011'),
    'Alderman Walter Burnett': ('elected_official', 'conway-012'),   # page: "Alderman Walter Burnett, Jr."
    'Alderman Brendan Reilly': ('elected_official', 'conway-013'),
    'Chicago Federation of Labor': ('union', 'conway-014'),
    'AFSCME Council 31': ('union', 'conway-015'),
    'SEIU Illinois State Council': ('union', 'conway-016'),
    'SEIU Local 1': ('union', 'conway-017'),
    'SEIU Local 73': ('union', 'conway-018'),
    'Mid-America Carpenters Regional Council': ('union', 'conway-019'),
    'Ironworkers Local 63': ('union', 'conway-020'),
    'Teamsters Local 705': ('union', 'conway-021'),
    'Teamsters Joint Council 25': ('union', 'conway-022'),
    'Operating Engineers Local 150': ('union', 'conway-023'),
    'Operating Engineers Local 399': ('union', 'conway-024'),
    'International Union of Elevator Constructors Local 2': ('union', 'conway-025'),
    "LiUNA Chicago Laborers' District Council": ('union', 'conway-026'),
    'International Alliance of Theatrical Stage Employees Local 2': ('union', 'conway-027'),
    'Chicago Firefighters Union Local 2': ('union', 'conway-028'),
    'Bricklayers and Allied Craftworkers District Council 1': ('union', 'conway-029'),
    'Sierra Club Illinois': ('advocacy_org', 'conway-030'),
    'Illinois Veterans for Change': ('political_org', 'conway-031'),
    'Chicagoland Chamber of Commerce': ('business_org', 'conway-032'),
    'Chicago Tribune': ('newspaper', 'conway-033'),
    'Gazette Chicago': ('newspaper', 'conway-034'),
}


def parse_with_report(snapshot_path):
    soup = load_html(snapshot_path)
    heading = soup.find(lambda tag: tag.name == LIST_HEADING_TAG
                        and collapse_whitespace(tag.get_text()) == LIST_HEADING_TEXT)
    if heading is None:
        return [], [f"{LIST_HEADING_TAG} {LIST_HEADING_TEXT!r} not found"]
    entries, group = [], ""
    for element in heading.find_next_siblings([GROUP_HEADING_TAG, ENTRY_TAG]):
        text = collapse_whitespace(element.get_text())
        if not text:
            continue                          # empty spacer paragraph
        if element.name == GROUP_HEADING_TAG:
            group = text
            continue
        entries.append((text, f"{LIST_HEADING_TEXT} ... {group} ... {text}"))
    return build_rows(sys.modules[__name__], snapshot_path, entries), []


def parse(snapshot_path):
    return parse_with_report(snapshot_path)[0]
