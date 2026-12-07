"""Blue Voter Guide endorser-org pages (bluevoterguide.org/endorser-org/<Org>/IL/<id>), one shared parser
for the eight bvg_* registry rows (the source_id comes from the snapshot's folder name).

Layout read on the 2026-11-14 snapshots (identical on all eight):
  .selectedElectionDD b                  the election being shown, e.g. "General on November 3, 2026"
                                         (other elections are links in the dropdown; the fetched URL shows
                                         only the default election)
  section.endorsees dl > div             one endorsement each:
      dt                                 office, e.g. "Cook County Board of Commissioners District 10"
      dd                                 candidate name: a link (a.no_trnsl) to BVG's candidate page, or
                                         plain text when BVG has no page for the candidate; plus an
                                         icon-only link a[title="Endorsement Source"] (no text)

SCOPE. These pages list state, county and federal races and older elections. Only Chicago's Feb 2027
municipal races are in scope (Mayor, Clerk, Treasurer, Alderperson by ward, Police District Council).
A listing is kept only if BOTH the election label matches IN_SCOPE_ELECTION_PATTERN and the office
matches one of IN_SCOPE_OFFICE_RULES; every other listing is reported as EXCLUDED with the reason.
On the 2026-11-14 snapshots NO listing is in scope (all are 2026/2024 state, county, federal races).
"""

import re

from .common import collapse_whitespace, join_notes, load_html, new_row, source_id_of, text_file_for

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
SNAPSHOT_EXTENSION = ".html"

# Per source: (endorser_name as the page's heading writes it, endorser_type, registry URL).
# endorser_type is PROPOSED by this parser's author from the org's own description on its page (no
# hand-entered row exists for any bvg_* source yet). OPEN QUESTION (user): confirm each type.
SOURCES = {
    "bvg_chicago_growth_project": (
        "Chicago Growth Project", "political_org",   # "Electing more forward-thinking leaders ..."; leni-033 and tobon-001 also chose political_org
        "https://bluevoterguide.org/endorser-org/Chicago_Growth_Project/IL/8253"),
    "bvg_il_veterans_for_change": (
        "Illinois Veterans For Change", "political_org",   # "Supporting Democratic Veteran candidates"; conway-031 chose political_org
        "https://bluevoterguide.org/endorser-org/Illinois_Veterans_For_Change/IL/4045"),
    "bvg_votevets": (
        "VoteVets", "political_org",   # "Electing veterans to public office"; tobon-002 chose political_org
        "https://bluevoterguide.org/endorser-org/VoteVets/IL/3744"),
    "bvg_grassroots_il_action": (
        "Grassroots Illinois Action", "political_org",   # gutierrez-037 chose political_org
        "https://bluevoterguide.org/endorser-org/Grassroots_Illinois_Action/IL/6430"),
    "bvg_ward48_dems": (
        "48th Ward (IL) Democrats", "party_or_ward_org",   # a ward Democratic organization; leni-031 chose party_or_ward_org
        "https://bluevoterguide.org/endorser-org/48th_Ward_(IL)_Democrats/IL/8476"),
    "ward47_dems_bvg": (
        "Chicago 47th Ward Democratic Organization", "party_or_ward_org",   # a ward Democratic organization
        "https://bluevoterguide.org/endorser-org/Chicago_47th_Ward_Democratic_Organization/IL/3306"),
    "bvg_northside_dfa": (
        "Northside Democracy for America", "political_org",   # leni-036 chose political_org
        "https://bluevoterguide.org/endorser-org/Northside_Democracy_for_America/IL/2509"),
    "bvg_young_dems_chicago": (
        "Young Democrats of Chicago", "political_org",   # a Democratic club, not a ward org (proposal)
        "https://bluevoterguide.org/endorser-org/Young_Democrats_of_Chicago/IL/5746"),
}
ENDORSEMENT_KIND = "endorsement"   # the page lists "Candidate Endorsements"

# Selectors (see the module docstring).
SELECTED_ELECTION_SELECTOR = ".selectedElectionDD b"
ENDORSEMENT_ITEM_SELECTOR = "section.endorsees dl > div"
OFFICE_SELECTOR = "dt"
CANDIDATE_SELECTOR = "dd"   # its visible text is the name (the source link has no text)
QUOTE_HEADING = "Candidate Endorsements"   # the list heading on the page

# In-scope election: Chicago's municipal general is 2027-02-23 (bsc_action_fund_2027 API ballot date).
# OPEN QUESTION (user): no BVG page shows a 2027 election yet, so the label BVG will use is unknown
# (e.g. "Municipal General on February 23, 2027"). This pattern accepts any label naming that date.
IN_SCOPE_ELECTION_PATTERN = re.compile(r"February 23, 2027")
CYCLE = "2027"   # only in-scope (Feb 23, 2027) listings become rows

# In-scope offices: regex on the dt text -> (office_raw, regex group holding the ward/district or None).
# OPEN QUESTION (user): BVG's wording for Chicago municipal offices has not been seen; these patterns are
# written to catch likely wordings. Anything not caught is listed as EXCLUDED, so check that list when a
# 2027 election appears.
IN_SCOPE_OFFICE_RULES = [
    (re.compile(r"\bChicago\b.*\bMayor\b|\bMayor of (the City of )?Chicago\b", re.I), "Mayor", None),
    (re.compile(r"\bChicago\b.*\bClerk\b|\bClerk of (the City of )?Chicago\b", re.I), "City Clerk", None),
    (re.compile(r"\bChicago\b.*\bTreasurer\b|\bTreasurer of (the City of )?Chicago\b", re.I), "City Treasurer", None),
    (re.compile(r"\bChicago\b.*\b(?:Alder\w*|City Council)\b.*?\b(?:Ward|District)\s*(\d+)", re.I), "City Council", 1),
    (re.compile(r"\bChicago\b.*\bWard\s*(\d+)\b", re.I), "City Council", 1),
    (re.compile(r"\bPolice District Council\b.*?(\d+)|\b(\d+)\w*\s+Police District Council", re.I),
     "Police District Council", None),
]


def office_in_scope(office_text):
    """(office_raw, ward_raw) if the office matches an IN_SCOPE_OFFICE_RULES rule, else (None, None)."""
    for pattern, office_raw, ward_group in IN_SCOPE_OFFICE_RULES:
        match = pattern.search(office_text)
        if not match:
            continue
        if office_raw == "Police District Council":
            ward_raw = next((group for group in match.groups() if group), "")
        else:
            ward_raw = match.group(ward_group) if ward_group else ""
        return office_raw, ward_raw
    return None, None


def parse_with_report(snapshot_path):
    source_id = source_id_of(snapshot_path)
    endorser_name, endorser_type, url = SOURCES[source_id]
    text_path = text_file_for(snapshot_path)
    soup = load_html(snapshot_path)
    report = []

    election_tag = soup.select_one(SELECTED_ELECTION_SELECTOR)
    election_label = collapse_whitespace(election_tag.get_text()) if election_tag else ""
    election_in_scope = bool(IN_SCOPE_ELECTION_PATTERN.search(election_label))

    rows = []
    items = soup.select(ENDORSEMENT_ITEM_SELECTOR)
    for item in items:
        office_tag, candidate_tag = item.select_one(OFFICE_SELECTOR), item.select_one(CANDIDATE_SELECTOR)
        if office_tag is None or candidate_tag is None:
            report.append(f"SKIPPED an item without dt or candidate link: {collapse_whitespace(item.get_text())!r}")
            continue
        office_text = collapse_whitespace(office_tag.get_text())
        candidate_name = collapse_whitespace(candidate_tag.get_text())
        office_raw, ward_raw = office_in_scope(office_text)
        if not election_in_scope or office_raw is None:
            reasons = []
            if not election_in_scope:
                reasons.append(f"election '{election_label}' not in scope")
            if office_raw is None:
                reasons.append("office not a Chicago municipal office")
            report.append(f"EXCLUDED {candidate_name} | {office_text} | " + "; ".join(reasons))
            continue
        rows.append(new_row(
            source_id, text_path,
            endorser_name=endorser_name,
            endorser_type=endorser_type,
            endorsement_kind=ENDORSEMENT_KIND,
            candidate_name_raw=candidate_name,
            office_raw=office_raw,
            ward_raw=ward_raw,
            cycle=CYCLE,
            cycle_evidence=f"Viewing Endorsements for: {election_label}",
            quote=f"{QUOTE_HEADING} ... {office_text} {candidate_name}",
            url=url,
            notes=join_notes("Blue Voter Guide listing (aggregator); endorser_type proposed by parser, not copied "
                             "from a hand row"),
        ))
    report.insert(0, f"election shown: '{election_label}' ({'in' if election_in_scope else 'NOT in'} scope); "
                     f"{len(items)} listings, {len(rows)} in scope")
    return rows, report


def parse(snapshot_path):
    return parse_with_report(snapshot_path)[0]
