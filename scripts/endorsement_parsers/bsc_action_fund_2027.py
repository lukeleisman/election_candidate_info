"""Better Streets Chicago Action Fund, 2027 municipal endorsements (JSON API snapshot).

Snapshot: data/raw/endorsements/bsc_action_fund_2027/<timestamp>.json, the response of
https://backbone.betterstreetschicago.org/api/public/elections/2027-municipal (registry notes: the human
page bscactionfund.org/elections is drawn by script from this endpoint; all races in one request).

Structure read on the 2026-11-24 snapshot:
  data.slug = "2027-municipal"; data.ballots[] = {slug, label, date, races[]};
  races[] = {slug ("chicago-city-council-1", "chi-executive-mayor", "ccpsa-1", ...), name, candidates[]};
  candidates[] = {name, isIncumbent, status, endorsement: {endorsed, madeInBallot, revokedInBallot}}.
One row per candidate with endorsement.endorsed == true, for every ballot (general and runoff).

The quote is not page text: there is no visible page in the snapshot. As in the hand-entered rows
(bscaf2027-001..011), it is a JSON object copied from the snapshot's fields (QUOTE_FIELDS), and
quote_found() checks those values against the snapshot instead of searching text.
"""

import json
from pathlib import Path

from .common import join_notes, new_row, source_id_of

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
SNAPSHOT_EXTENSION = ".json"

# Fixed values, copied from the hand-entered rows bscaf2027-001..011.
ENDORSER_NAME = "Better Streets Chicago Action Fund"
ENDORSER_TYPE = "advocacy_org"          # bscaf2027 rows: "endorser_type as for gilsenan-007"
ENDORSEMENT_KIND = "endorsement"        # the API field is literally "endorsed"
CYCLE = "2027"                          # data.slug "2027-municipal"; ballot date 2027-02-23
NOTES = "from the Action Fund elections API (one request, all races); endorser_type as for gilsenan-007"

# Which candidates count: endorsement.endorsed must be exactly this value.
ENDORSED_VALUE = True
# OPEN QUESTION (user): a candidate with endorsed == true AND a non-null revokedInBallot. None exist on
# the 2026-11-24 snapshot. For now such a row is kept and the note says so; the user decides.
REVOKED_NOTE = "API shows revokedInBallot = {value}: endorsement may have been withdrawn"

# Race slug -> (office_raw, how to get ward_raw). office_raw for council races copies the hand rows
# ("City Council", ward from the slug). The other offices have no endorsements yet; their office_raw
# values are the API's own race names and are matched by OFFICE_RAW_TO_CODE in match_endorsements.py.
# Prefix rules, tried in order; ward_raw is the slug text after the prefix (or blank).
RACE_SLUG_RULES = [
    ("chicago-city-council-", "City Council", "suffix"),
    ("ccpsa-", "Police District Council", "suffix"),   # API race name "CCPSA — District N"
    ("chi-executive-mayor", "Mayor", "none"),
    ("chi-executive-city-clerk", "City Clerk", "none"),
    ("chi-executive-city-treasurer", "City Treasurer", "none"),
]

# URL written on each row: the human page for that race (format of the hand rows).
ROW_URL_TEMPLATE = "https://bscactionfund.org/elections?election={election}&race={race}"

# The quote: these candidate fields, in this order, after "race" (format of the hand rows).
QUOTE_FIELDS = ["name", "isIncumbent", "endorsement"]


def race_office_ward(race_slug):
    """(office_raw, ward_raw) for a race slug, or (None, None) if no rule fits (reported)."""
    for prefix, office_raw, ward_rule in RACE_SLUG_RULES:
        if race_slug.startswith(prefix):
            ward_raw = race_slug[len(prefix):] if ward_rule == "suffix" else ""
            return office_raw, ward_raw
    return None, None


def quote_for(race_slug, candidate):
    """JSON text of the race slug plus QUOTE_FIELDS of the candidate (accents kept, as in the hand rows)."""
    quoted = {"race": race_slug}
    quoted.update({field: candidate[field] for field in QUOTE_FIELDS})
    return json.dumps(quoted, ensure_ascii=False)


def parse_with_report(snapshot_path):
    data = json.loads(Path(snapshot_path).read_text(encoding="utf-8"))["data"]
    source_id = source_id_of(snapshot_path)
    rows, report = [], []
    for ballot in data["ballots"]:
        for race in ballot["races"]:
            for candidate in race["candidates"]:
                endorsement = candidate["endorsement"]
                if endorsement["endorsed"] is not ENDORSED_VALUE:
                    continue
                office_raw, ward_raw = race_office_ward(race["slug"])
                if office_raw is None:
                    report.append(f"SKIPPED endorsed candidate in unknown race slug {race['slug']!r}: "
                                  f"{candidate['name']}")
                    continue
                revoked_note = (REVOKED_NOTE.format(value=endorsement["revokedInBallot"])
                                if endorsement["revokedInBallot"] is not None else "")
                rows.append(new_row(
                    source_id, snapshot_path,
                    endorser_name=ENDORSER_NAME,
                    endorser_type=ENDORSER_TYPE,
                    endorsement_kind=ENDORSEMENT_KIND,
                    candidate_name_raw=candidate["name"],
                    office_raw=office_raw,
                    ward_raw=ward_raw,
                    cycle=CYCLE,
                    cycle_evidence=f"election {data['slug']}; ballot {ballot['slug']} date {ballot['date']}",
                    quote=quote_for(race["slug"], candidate),
                    url=ROW_URL_TEMPLATE.format(election=data["slug"], race=race["slug"]),
                    notes=join_notes(NOTES, revoked_note),
                ))
    return rows, report


def parse(snapshot_path):
    return parse_with_report(snapshot_path)[0]


def quote_found(quote, snapshot_path):
    """True if the quoted race slug and candidate fields equal one candidate in the snapshot JSON."""
    try:
        quoted = json.loads(quote)
    except json.JSONDecodeError:
        return False
    data = json.loads(Path(snapshot_path).read_text(encoding="utf-8"))["data"]
    for ballot in data["ballots"]:
        for race in ballot["races"]:
            if race["slug"] != quoted.get("race"):
                continue
            for candidate in race["candidates"]:
                if all(candidate.get(field) == quoted.get(field) for field in QUOTE_FIELDS):
                    return True
    return False
