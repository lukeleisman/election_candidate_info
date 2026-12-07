"""ONE People's Campaign, "Our first round of 2027 Chicago Municipal Election Endorsements!" (blog post).

Reads the fetcher's visible-text file (.txt), because the summary list is plain lines. Page read on the
2026-11-14 snapshot, summary block near the top:
    Police District Council Endorsements:
    17th Police District: Lisa Levy, Beth Rochford, and Paddy Lindley
    ...
    20th Police District: Nassir Faulkner, Rebecca Kling, Erik Smith,
    ...
    City Council Endorsements:
    40th Ward: Andre Vasquez
    ...
The block ends at the first line that is neither a SECTION_HEADINGS line nor a LIST_LINE.
The longer write-ups further down repeat the same people (some with full names, e.g. "Elizabeth (Beth)
Rochford"); the parser uses only the summary block, as the hand rows do.
"""

import re
from pathlib import Path

from .common import cycle_fields, join_notes, new_row, source_id_of

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
SNAPSHOT_EXTENSION = ".txt"

URL = "https://onepeoplescampaign.org/2026/10/our-first-round-of-2027-chicago-municipal-election-endorsements/"

# Fixed values, copied from the hand-entered rows opc2027-001..017.
ENDORSER_NAME = "ONE People's Campaign"
ENDORSER_TYPE = "political_org"
ENDORSEMENT_KIND = "endorsement"
CYCLE = "2027"
CYCLE_EVIDENCE = "Our first round of 2027 Chicago Municipal Election Endorsements!"
CYCLE_EVIDENCE_ON_PAGE = "Our first round of 2027 Chicago Municipal Election Endorsements!"

# Section heading line (exact) -> office_raw for the lines under it (office_raw values of the hand rows).
SECTION_HEADINGS = {
    "Police District Council Endorsements:": "Police District Council",
    "City Council Endorsements:": "City Council",
}
# A list line: "<N>th Police District: names" or "<N>th Ward: names". Group 1 = the prefix as written,
# group 2 = the district/ward number, group 3 = the names.
LIST_LINE = re.compile(r"^((\d+)(?:st|nd|rd|th) (?:Police District|Ward):)\s*(.+)$")
# Names on one line are separated by commas and/or "and" ("A, B, and C"; "A, B, C,").
NAME_SEPARATOR = re.compile(r",\s*(?:and\s+)?|\s+and\s+")

# Quote = "<section heading> ... <the whole list line>". The hand rows wrote "<heading> <line prefix> ...
# <name>", which joins two lines that are not next to each other on the page (fails the strict check
# for every line but the first under a heading); this keeps the elision marker between them instead.
# announced_on: the first line that is a date like "Oct 7, 2026" (shown under the title).
DATE_LINE = re.compile(r"^([A-Z][a-z]{2}) (\d{1,2}), (\d{4})$")
MONTHS = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6, "Jul": 7, "Aug": 8, "Sep": 9,
          "Oct": 10, "Nov": 11, "Dec": 12}


def parse_with_report(snapshot_path):
    source_id = source_id_of(snapshot_path)
    lines = Path(snapshot_path).read_text(encoding="utf-8").splitlines()
    report = []

    announced_on = ""
    for line in lines:
        date_match = DATE_LINE.match(line)
        if date_match and date_match.group(1) in MONTHS:
            month, day, year = date_match.groups()
            announced_on = f"{year}-{MONTHS[month]:02d}-{int(day):02d}"
            break
    cycle, cycle_evidence, cycle_note = cycle_fields(snapshot_path, CYCLE, CYCLE_EVIDENCE, CYCLE_EVIDENCE_ON_PAGE)

    rows = []
    section_heading = None
    for line in lines:
        if line in SECTION_HEADINGS:
            section_heading = line
            continue
        if section_heading is None:
            continue                      # not in the summary block yet
        list_match = LIST_LINE.match(line)
        if not list_match:
            break                         # first other line ends the block
        _line_prefix, number, names_text = list_match.groups()
        names = [name.strip() for name in NAME_SEPARATOR.split(names_text) if name.strip()]
        for name in names:
            rows.append(new_row(
                source_id, snapshot_path,
                endorser_name=ENDORSER_NAME,
                endorser_type=ENDORSER_TYPE,
                endorsement_kind=ENDORSEMENT_KIND,
                candidate_name_raw=name,
                office_raw=SECTION_HEADINGS[section_heading],
                ward_raw=number,
                cycle=cycle,
                cycle_evidence=cycle_evidence,
                quote=f"{section_heading} ... {line}",
                url=URL,
                announced_on=announced_on,
                notes=join_notes(cycle_note),
            ))
    if section_heading is None:
        report.append("no SECTION_HEADINGS line found")
    return rows, report


def parse(snapshot_path):
    return parse_with_report(snapshot_path)[0]
