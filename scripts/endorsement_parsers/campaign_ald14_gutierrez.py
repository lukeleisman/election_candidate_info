"""Jeylú Gutiérrez (14th Ward) campaign site (https://www.jeylugutierrez.com/, NationBuilder).

Page read on the 2026-11-14 snapshot:
  <h2 class="headline">Endorsed By:</h2> then div#intro: a table of three endorsement photos (alt text
  "Aaron_Endorsement.jpg", "Alma_Endorsement.jpg", ...), then one <p> per endorser: "✶ State Sen. ...".
  Two hidden divs (#default-share-text, #default-homepage-share-text, style display:none) hold
  "Endorsed By: Chuy Garcia, Aaron Ortiz, Alma Anaya": the names of the three photo endorsements. The
  fetcher's text file includes that hidden text, and hand rows gutierrez-001..003 were entered from it.
"""

import sys

from .candidate_site import build_rows
from .common import collapse_whitespace, load_html

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
SNAPSHOT_EXTENSION = ".html"

URL = "https://www.jeylugutierrez.com/"
CANDIDATE_ID = "ALD-14-001"            # as in hand rows gutierrez-001..037
ENDORSEMENT_KIND = "endorsement"
CYCLE = "unclear"                      # hand rows: "no year on page; list may be from the 2023 race"
CYCLE_EVIDENCE = "no year on page; list may be from the 2023 race (not established)"
CYCLE_EVIDENCE_ON_PAGE = ""            # nothing on the page to check

QUOTE_HEADING = "Endorsed By:"         # the h2 above the list
LIST_ITEM_SELECTOR = "#intro p"        # one endorser per <p>
LIST_BULLET = "✶"                      # leading bullet character, removed from endorser_name

# The hidden share text (see docstring). OPEN QUESTION (user): count names that appear on the page only
# as photos plus hidden share text? The hand rows did; set USE_HIDDEN_SHARE_TEXT = False to stop.
USE_HIDDEN_SHARE_TEXT = True
SHARE_TEXT_SELECTOR = "#default-share-text"       # first copy; the others repeat the same text
SHARE_TEXT_PREFIX = "Endorsed By:"
SHARE_TEXT_SEPARATOR = ","

# endorser_type per endorser, copied from the hand rows (see candidate_site.py OPEN QUESTION).
ENDORSER_TYPE_BY_NAME = {
    'Chuy Garcia': ('elected_official', 'gutierrez-001'),
    'Aaron Ortiz': ('elected_official', 'gutierrez-002'),
    'Alma Anaya': ('elected_official', 'gutierrez-003'),
    'State Sen. Celina Villnueva': ('elected_official', 'gutierrez-004'),
    'State Sen. Javier Cervantes': ('elected_official', 'gutierrez-005'),
    'State Rep. Theresa Mah': ('elected_official', 'gutierrez-006'),
    'State Rep. Edgar Gonzalez': ('elected_official', 'gutierrez-007'),
    'State Rep. Norma Hernandez': ('elected_official', 'gutierrez-008'),
    'State Rep. Abdelnasser Rashid': ('elected_official', 'gutierrez-009'),
    'Commissioner Eira Corral-Sepulveda': ('elected_official', 'gutierrez-010'),
    'Chicago Federation of Labor': ('union', 'gutierrez-011'),
    '14th Ward Democrats': ('party_or_ward_org', 'gutierrez-012'),
    "Democratic Party of IL's 4CD": ('party_or_ward_org', 'gutierrez-013'),
    'Operating Engineers Local 150': ('union', 'gutierrez-014'),
    'Operating Engineers Local 399': ('union', 'gutierrez-015'),
    'Mid-America Carpenters': ('union', 'gutierrez-016'),
    'SEIU Healthcare': ('union', 'gutierrez-017'),
    'SEIU Local 1': ('union', 'gutierrez-018'),
    'SEIU Local 73': ('union', 'gutierrez-019'),
    'SEIU IL State Council': ('union', 'gutierrez-020'),
    'UFCW Local 881': ('union', 'gutierrez-021'),
    'ATU Local 308': ('union', 'gutierrez-022'),
    'Roofers Local 11': ('union', 'gutierrez-023'),
    'Heat & Frost Local 17': ('union', 'gutierrez-024'),
    'IBEW Local 9': ('union', 'gutierrez-025'),
    'Bricklayers DC 1': ('union', 'gutierrez-026'),
    'Illinois Nurses Association': ('union', 'gutierrez-027'),
    'Carpenters Local 1': ('union', 'gutierrez-028'),
    'Carpenters Local 13': ('union', 'gutierrez-029'),
    'Ironworkers Local 1': ('union', 'gutierrez-030'),
    'Ironworkers DC': ('union', 'gutierrez-031'),
    'Machinists Local 126': ('union', 'gutierrez-032'),
    'Plumbers Local 130': ('union', 'gutierrez-033'),
    'Teamsters JC No. 25': ('union', 'gutierrez-034'),
    'Sprinkler Fitters Local 281': ('union', 'gutierrez-035'),
    'Chicago & Cook Co. Bldg & Construction Trades Co.': ('union', 'gutierrez-036'),
    'Grassroots Illinois Action': ('political_org', 'gutierrez-037'),
}


def parse_with_report(snapshot_path):
    soup = load_html(snapshot_path)
    report = []
    entries = []

    if USE_HIDDEN_SHARE_TEXT:
        share_tag = soup.select_one(SHARE_TEXT_SELECTOR)
        share_text = collapse_whitespace(share_tag.get_text()) if share_tag else ""
        if share_text.startswith(SHARE_TEXT_PREFIX):
            for name in share_text[len(SHARE_TEXT_PREFIX):].split(SHARE_TEXT_SEPARATOR):
                if name.strip():
                    entries.append((name.strip(), share_text))   # quote = the whole share text
        else:
            report.append(f"hidden share text not found or without {SHARE_TEXT_PREFIX!r}")

    for paragraph in soup.select(LIST_ITEM_SELECTOR):
        line = collapse_whitespace(paragraph.get_text())
        endorser_name = line.removeprefix(LIST_BULLET).strip()
        if endorser_name:
            entries.append((endorser_name, f"{QUOTE_HEADING} ... {line}"))
    return build_rows(sys.modules[__name__], snapshot_path, entries), report


def parse(snapshot_path):
    return parse_with_report(snapshot_path)[0]
