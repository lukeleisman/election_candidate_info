"""Leni Manaa-Hoppenworth (48th Ward) campaign site, Endorsements section (https://www.voteleni.com/).

Page read on the 2026-11-14 and 2026-11-24 snapshots: under <h1>Endorsements</h1> an intro paragraph
("Leni has received the following endorsements for reelection in 2027 ..."), then one
<p class="text-component ..."> per endorser: <strong>Name</strong><br/> title lines (people) or just
<strong>Org name</strong> (organizations). The section ends at the "Newsletter Signup" heading.
"""

import sys

from .candidate_site import build_rows
from .common import collapse_whitespace, element_lines, load_html

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
SNAPSHOT_EXTENSION = ".html"

URL = "https://www.voteleni.com/"
CANDIDATE_ID = "ALD-48-001"            # as in hand rows leni-001..041
ENDORSEMENT_KIND = "endorsement"
CYCLE = "2027"                         # as in the hand rows; the intro sentence says "for reelection in 2027"
CYCLE_EVIDENCE = ("Leni has received the following endorsements for reelection in 2027 from these "
                  "individuals and organizations:")
CYCLE_EVIDENCE_ON_PAGE = "for reelection in 2027"

# The intro paragraph (exact text, whitespace collapsed); entries are the ENTRY_TAG elements with an
# ENTRY_NAME_TAG child after it, up to the first element whose whole text is STOP_TEXT.
INTRO_TEXT = ("Leni has received the following endorsements for reelection in 2027 from these "
              "individuals and organizations:")
ENTRY_TAG = "p"
ENTRY_CLASS = "text-component"
ENTRY_NAME_TAG = "strong"              # endorser_name = this tag's text (hand rows: name only, no title)
STOP_TEXT = "Newsletter Signup"
# Quote = INTRO_TEXT + " ... " + the entry's lines joined by spaces ("Name Title District").

# endorser_type per endorser, copied from the hand rows (see candidate_site.py OPEN QUESTION).
ENDORSER_TYPE_BY_NAME = {
    'Theresa Mah': ('elected_official', 'leni-001'),
    'Hoan Huynh': ('elected_official', 'leni-002'),
    'Demi Palecek': ('elected_official', 'leni-003'),
    'Kevin Olickal': ('elected_official', 'leni-004'),
    'Fritz Kaegi': ('elected_official', 'leni-005'),
    'Precious Brady-Davis': ('elected_official', 'leni-006'),
    'Daniel La Spata': ('elected_official', 'leni-007'),
    'Lamont Robinson': ('elected_official', 'leni-008'),
    'Desmon Yancy': ('elected_official', 'leni-009'),
    'William Hall': ('elected_official', 'leni-010'),
    'Julia Ramirez': ('elected_official', 'leni-011'),
    'Jeylú Gutiérrez': ('elected_official', 'leni-012'),
    'Jeanette Taylor': ('elected_official', 'leni-013'),
    'Ronnie Mosley': ('elected_official', 'leni-014'),
    'Mke Rodriguez': ('elected_official', 'leni-015'),
    'Byron Sigcho-Lopez': ('elected_official', 'leni-016'),
    'Jessie Fuentes': ('elected_official', 'leni-017'),
    'Ruth Cruz': ('elected_official', 'leni-018'),
    'Rossana Rodríguez Sánchez': ('elected_official', 'leni-019'),
    'Anthony Quezada': ('elected_official', 'leni-020'),
    'Andre Vasquez': ('elected_official', 'leni-021'),
    'Angela Clay': ('elected_official', 'leni-022'),
    'Matt Martin': ('elected_official', 'leni-023'),
    'Maria Hadden': ('elected_official', 'leni-024'),
    'Anna Rubin': ('elected_official', 'leni-025'),
    'Veronica Arreola': ('elected_official', 'leni-026'),
    'Ebony DeBerry': ('elected_official', 'leni-027'),
    "Maggie O'Keefe": ('elected_official', 'leni-028'),
    'Michael Rabbit': ('elected_official', 'leni-029'),
    'Sean Tenner': ('elected_official', 'leni-030'),
    '48th Ward Democratic Organization': ('party_or_ward_org', 'leni-031'),
    'Abundant Housing Illinois': ('advocacy_org', 'leni-032'),
    'Chicago Growth Project': ('political_org', 'leni-033'),
    'Girl I Guess Progressive Voter Guide': ('political_org', 'leni-034'),
    'Neighbors of Edgewater and Uptown': ('political_org', 'leni-035'),
    'Northside Democracy for America': ('political_org', 'leni-036'),
    'NWSOFA-Indivisible': ('political_org', 'leni-037'),
    "ONE People's Campaign": ('political_org', 'leni-038'),
    'Jan Schakowsky': ('elected_official', 'leni-039'),
    'Asian American Midwest Progressives': ('political_org', 'leni-040'),
    'Better Streets Chicago': ('advocacy_org', 'leni-041'),
}


def parse_with_report(snapshot_path):
    soup = load_html(snapshot_path)
    intro = soup.find(lambda tag: tag.name == ENTRY_TAG and collapse_whitespace(tag.get_text()) == INTRO_TEXT)
    if intro is None:
        return [], ["INTRO_TEXT paragraph not found"]
    entries = []
    for element in intro.find_all_next(True):
        if collapse_whitespace(element.get_text()) == STOP_TEXT:
            break
        if element.name != ENTRY_TAG or ENTRY_CLASS not in (element.get("class") or []):
            continue
        name_tag = element.find(ENTRY_NAME_TAG)
        if name_tag is None:
            continue
        endorser_name = collapse_whitespace(name_tag.get_text())
        quote = f"{INTRO_TEXT} ... {' '.join(element_lines(element))}"
        entries.append((endorser_name, quote))
    return build_rows(sys.modules[__name__], snapshot_path, entries), []


def parse(snapshot_path):
    return parse_with_report(snapshot_path)[0]
