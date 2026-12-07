"""Run the per-source endorsement parsers and compare their rows with the hand-entered rows (PLAN.md §4).

Input
  data/raw/endorsements/<source_id>/<UTC timestamp>.<html|json|txt>   snapshots (scripts/fetch_endorsement_pages.py)
  data/endorsements/endorsements_manual.csv                           hand/agent rows (read only, except --append)
Output
  data/endorsements/endorsements_extracted.csv   every parsed row (rebuilt on each run), plus three
                                                 comparison columns (EXTRA_OUTPUT_COLUMNS)
  stdout                                         the comparison, per source

Usage (from the repo root):
  python scripts/run_endorsement_parsers.py                         dry run on each source's NEWEST snapshot
  python scripts/run_endorsement_parsers.py --snapshot-from-manual  dry run on the snapshot(s) the manual
                                                                    rows of each source cite (reproduce check)
  python scripts/run_endorsement_parsers.py --only ID1,ID2          just these source_ids
  python scripts/run_endorsement_parsers.py --append                NOT RUN YET; the user decides when.
                                                                    Appends new-key rows to endorsements_manual.csv.

Per source the comparison lists
  (a) parser-only rows  (in the snapshot, not in endorsements_manual.csv: --append would add them)
  (b) manual-only rows  (hand rows the parser does not find; never deleted, listed for the user)
  (c) matched rows      (same DEDUP_KEY), with any differences in COMPARE_FIELDS
plus rows dropped because their quote is not in the snapshot, and manual rows whose own quote is not
in the snapshot they cite.
"""

import argparse
import csv
import importlib
import re
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))
from endorsement_parsers.common import (SNAPSHOT_ROOT, normalize_endorser,  # noqa: E402
                                        quote_found_in_text, quote_words_in_order, repo_relative)
from match_endorsements import MANUAL_COLUMNS, TREAT_HYPHEN_AS_SPACE, race_of  # noqa: E402
from names import normalize_name  # noqa: E402

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
REPO = SCRIPTS_DIR.parent
MANUAL_PATH = REPO / "data" / "endorsements" / "endorsements_manual.csv"
EXTRACTED_PATH = REPO / "data" / "endorsements" / "endorsements_extracted.csv"

# source_id -> module in scripts/endorsement_parsers/. For now THIS TABLE is the source of truth for which
# sources have a parser; the registry's `parser` column (config/endorsement_sources.csv) will be filled
# from it once the user approves. Order = run order = output order.
PARSERS = {
    "bsc_action_fund_2027": "bsc_action_fund_2027",
    "chicago_dsa_2027": "chicago_dsa_2027",
    "one_peoples_campaign_2027_round1": "one_peoples_campaign_2027_round1",
    # One shared Blue Voter Guide endorser-org parser (layout identical on all eight pages).
    "bvg_chicago_growth_project": "blue_voter_guide",
    "bvg_il_veterans_for_change": "blue_voter_guide",
    "bvg_votevets": "blue_voter_guide",
    "bvg_grassroots_il_action": "blue_voter_guide",
    "bvg_ward48_dems": "blue_voter_guide",
    "ward47_dems_bvg": "blue_voter_guide",
    "bvg_northside_dfa": "blue_voter_guide",
    "bvg_young_dems_chicago": "blue_voter_guide",
    # Candidates' own endorsement pages.
    "campaign_ald48_manaa_hoppenworth": "campaign_ald48_manaa_hoppenworth",
    "campaign_ald14_gutierrez": "campaign_ald14_gutierrez",
    "campaign_ald01_yepez": "campaign_ald01_yepez",
    "campaign_ald34_conway": "campaign_ald34_conway",
    "campaign_ald44_lawson": "campaign_ald44_lawson",
    "campaign_ald35_quezada": "campaign_ald35_quezada",
    "campaign_ald32_gilsenan": "campaign_ald32_gilsenan",
    "campaign_ald35_tobon": "campaign_ald35_tobon",
}

# DEDUP_KEY: when a parsed row and a manual row are "the same endorsement". Three parts:
#   1. source_id, exactly.
#   2. endorser: endorsement_parsers.common.normalize_endorser (accents stripped, uppercase, punctuation
#      and apostrophes dropped, JR/SR/II/III/IV dropped, spaces collapsed).
#   3. candidate: "id:<candidate_id>" when the row has a candidate_id (candidates' own sites; the id fixes
#      the race too); otherwise the candidate name through names.normalize_name (the matcher's
#      normalization), hyphens read as spaces when match_endorsements.TREAT_HYPHEN_AS_SPACE is on, plus
#      the race (office code, district number) from match_endorsements.race_of(office_raw, ward_raw).
# Caveat: a row with candidate_id and a row without one never share a key, even for the same person.
DEDUP_KEY = "source_id | normalize_endorser(endorser_name) | candidate_id, else normalized name + race"

# For matched rows, differences in these fields are printed (the parser's value vs the manual row's).
COMPARE_FIELDS = ["endorser_name", "endorser_type", "endorsement_kind", "candidate_name_raw", "office_raw",
                  "ward_raw", "candidate_id", "cycle", "url", "announced_on"]

# Columns added after MANUAL_COLUMNS in endorsements_extracted.csv.
EXTRA_OUTPUT_COLUMNS = [
    "dedup_key",              # DEDUP_KEY of the row
    "comparison",             # "new" (not in manual; --append would add it) | "matched"
    "matched_manual_row_id",  # endorsement_row_id of the manual row with the same key
]

# --append only. Row ids are <prefix>-<NNN>, continuing the source's numbering in endorsements_manual.csv
# (the prefix is read from the source's existing ids). Sources with no manual rows yet need a prefix
# here, chosen by the user; until then --append skips them.
NEW_SOURCE_ROW_ID_PREFIXES = {}
ROW_ID_NUMBER_WIDTH = 3


# ---------------------------------------------------------------------------
# Keys
# ---------------------------------------------------------------------------
def candidate_key_part(row):
    if row["candidate_id"]:
        return "id:" + row["candidate_id"]
    name = normalize_name(row["candidate_name_raw"] or "")
    if TREAT_HYPHEN_AS_SPACE:
        name = " ".join(name.replace("-", " ").split())
    office_code, district = race_of(row)
    return f"name:{name} race:{office_code}-{district}"


def dedup_key(row):
    return f"{row['source_id']} | {normalize_endorser(row['endorser_name'])} | {candidate_key_part(row)}"


# ---------------------------------------------------------------------------
# Snapshots
# ---------------------------------------------------------------------------
def newest_snapshot(source_id, extension):
    """Newest snapshot file of the source with this extension (file names are UTC timestamps)."""
    files = sorted((SNAPSHOT_ROOT / source_id).glob(f"*{extension}"))
    return [files[-1]] if files else []


def manual_snapshots(source_id, manual_rows, extension):
    """Snapshot files the manual rows of this source cite, as the parser's extension, newest first."""
    cited = sorted({row["snapshot_file"] for row in manual_rows if row["snapshot_file"]}, reverse=True)
    return [(REPO / cited_file).with_suffix(extension) for cited_file in cited]


def check_quote(module, quote, snapshot_path):
    """The module's own quote check if it has one (JSON sources); else the visible-text check."""
    if hasattr(module, "quote_found"):
        return module.quote_found(quote, snapshot_path)
    return quote_found_in_text(quote, Path(snapshot_path).with_suffix(".txt"))


def run_parser(module, snapshot_path):
    if hasattr(module, "parse_with_report"):
        return module.parse_with_report(snapshot_path)
    return module.parse(snapshot_path), []


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------
def candidate_label(row):
    if row["candidate_id"]:
        return row["candidate_id"]
    return f"{row['candidate_name_raw']} ({row['office_raw']} {row['ward_raw']})".replace(" )", ")")


def compare_source(source_id, module, snapshots, manual_rows):
    """Parse the snapshots, check quotes, compare with manual rows. Returns (output rows, printed lines)."""
    lines = [f"== {source_id}  [module {module.__name__.split('.')[-1]}]"]
    if not snapshots:
        lines.append("   no snapshot to parse; skipped")
        return [], lines, None
    lines.append("   snapshot(s): " + ", ".join(repo_relative(path) for path in snapshots))

    parsed_by_key, dropped, report_lines, duplicate_keys = {}, [], [], []
    for snapshot_path in snapshots:   # newest first: the newest snapshot's row wins a shared key
        rows, report = run_parser(module, snapshot_path)
        report_lines.extend(report)
        seen_in_this_snapshot = set()
        for row in rows:
            if not check_quote(module, row["quote"], snapshot_path):
                dropped.append(row)
                continue
            key = dedup_key(row)
            if key in seen_in_this_snapshot:
                duplicate_keys.append(key)
                continue
            seen_in_this_snapshot.add(key)
            parsed_by_key.setdefault(key, row)

    manual_by_key, manual_duplicates = {}, []
    for row in manual_rows:
        key = dedup_key(row)
        if key in manual_by_key:
            manual_duplicates.append(f"{manual_by_key[key]['endorsement_row_id']} and {row['endorsement_row_id']}")
        manual_by_key.setdefault(key, row)

    matched = [key for key in parsed_by_key if key in manual_by_key]
    parser_only = [key for key in parsed_by_key if key not in manual_by_key]
    manual_only = [key for key in manual_by_key if key not in parsed_by_key]
    counts = {"parsed": len(parsed_by_key), "matched": len(matched), "parser_only": len(parser_only),
              "manual_only": len(manual_only), "manual": len(manual_rows), "dropped": len(dropped)}
    lines.append(f"   parsed {counts['parsed']} | manual {counts['manual']} | matched {counts['matched']} | "
                 f"parser-only {counts['parser_only']} | manual-only {counts['manual_only']} | "
                 f"dropped (quote not in snapshot) {counts['dropped']}")

    for line in report_lines:
        lines.append("   REPORT  " + line)
    for row in dropped:
        lines.append(f"   DROPPED (quote not found)  {row['endorser_name']} -> {candidate_label(row)} | {row['quote']}")
    for key in duplicate_keys:
        lines.append(f"   DUPLICATE KEY in one snapshot (second copy ignored)  {key}")
    for pair in manual_duplicates:
        lines.append(f"   MANUAL ROWS SHARE A KEY  {pair}")
    for key in parser_only:
        row = parsed_by_key[key]
        lines.append(f"   (a) PARSER-ONLY  {row['endorser_name']} -> {candidate_label(row)} | "
                     f"type={row['endorser_type'] or '(blank)'} | {row['quote']}")
    for key in manual_only:
        row = manual_by_key[key]
        lines.append(f"   (b) MANUAL-ONLY  {row['endorsement_row_id']} {row['endorser_name']} -> "
                     f"{candidate_label(row)} | {row['quote']}")
    for key in matched:
        parsed, manual = parsed_by_key[key], manual_by_key[key]
        for field in COMPARE_FIELDS:
            if parsed[field] != manual[field]:
                lines.append(f"   (c) MATCHED, FIELD DIFFERS  {manual['endorsement_row_id']} {field}: "
                             f"manual={manual[field]!r} parser={parsed[field]!r}")

    # Manual rows' own quotes, checked the same way against the snapshot each one cites. Failures are
    # sorted by the loose word-order check (common.quote_words_in_order): FORMAT ONLY = every word is on
    # the page in order (punctuation, apostrophes or line joins differ); WORDS MISSING = a word is not.
    format_only_ids = []
    for row in manual_rows:
        cited = REPO / row["snapshot_file"]
        snapshot_for_check = cited.with_suffix(module.SNAPSHOT_EXTENSION)
        if not snapshot_for_check.exists() or check_quote(module, row["quote"], snapshot_for_check):
            continue
        if not hasattr(module, "quote_found") and quote_words_in_order(row["quote"], snapshot_for_check.with_suffix(".txt")):
            format_only_ids.append(row["endorsement_row_id"])
        else:
            lines.append(f"   MANUAL QUOTE NOT VERBATIM (WORDS MISSING)  {row['endorsement_row_id']} | {row['quote']}")
    if format_only_ids:
        lines.append(f"   MANUAL QUOTE NOT VERBATIM (FORMAT ONLY: punctuation/joins) {len(format_only_ids)} rows: "
                     + ", ".join(format_only_ids))

    output_rows = []
    for key, row in parsed_by_key.items():
        out = dict(row)
        out["dedup_key"] = key
        out["comparison"] = "matched" if key in manual_by_key else "new"
        out["matched_manual_row_id"] = manual_by_key[key]["endorsement_row_id"] if key in manual_by_key else ""
        output_rows.append(out)
    return output_rows, lines, counts


# ---------------------------------------------------------------------------
# --append (NOT RUN YET: the user decides when)
# ---------------------------------------------------------------------------
def append_new_rows(output_rows, manual_rows):
    """Append rows with comparison == "new" to endorsements_manual.csv. Existing rows are never changed.

    Ids continue each source's numbering (<prefix>-<NNN>); an id is never reused.
    """
    with open(MANUAL_PATH, newline="", encoding="utf-8") as handle:
        header = next(csv.reader(handle))
    if header != MANUAL_COLUMNS:
        sys.exit("endorsements_manual.csv header differs from MANUAL_COLUMNS; not appending")

    used_ids = {row["endorsement_row_id"] for row in manual_rows}
    to_append = []
    for source_id in PARSERS:
        new_rows = [row for row in output_rows if row["source_id"] == source_id and row["comparison"] == "new"]
        if not new_rows:
            continue
        existing_ids = [row["endorsement_row_id"] for row in manual_rows if row["source_id"] == source_id]
        prefixes = {row_id.rsplit("-", 1)[0] for row_id in existing_ids}
        if len(prefixes) > 1:
            print(f"   {source_id}: several id prefixes {sorted(prefixes)}; skipped")
            continue
        prefix = prefixes.pop() if prefixes else NEW_SOURCE_ROW_ID_PREFIXES.get(source_id)
        if not prefix:
            print(f"   {source_id}: no id prefix (add one to NEW_SOURCE_ROW_ID_PREFIXES); skipped")
            continue
        numbers = [int(row_id.rsplit("-", 1)[1]) for row_id in used_ids
                   if row_id.rsplit("-", 1)[0] == prefix and re.fullmatch(r"\d+", row_id.rsplit("-", 1)[1])]
        next_number = max(numbers, default=0) + 1
        for row in new_rows:
            row_id = f"{prefix}-{next_number:0{ROW_ID_NUMBER_WIDTH}d}"
            assert row_id not in used_ids
            used_ids.add(row_id)
            next_number += 1
            to_append.append({**{column: row[column] for column in MANUAL_COLUMNS}, "endorsement_row_id": row_id})

    with open(MANUAL_PATH, "a", newline="", encoding="utf-8") as handle:
        csv.DictWriter(handle, fieldnames=MANUAL_COLUMNS).writerows(to_append)
    print(f"appended {len(to_append)} rows to {MANUAL_PATH}")


# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--snapshot-from-manual", action="store_true",
                        help="parse the snapshot(s) cited by the manual rows (reproduce check)")
    parser.add_argument("--only", default="", help="comma-separated source_ids")
    parser.add_argument("--append", action="store_true",
                        help="append new-key rows to endorsements_manual.csv (the user decides when)")
    args = parser.parse_args()
    if args.append and args.snapshot_from_manual:
        sys.exit("--append works on the newest snapshots only")

    with open(MANUAL_PATH, newline="", encoding="utf-8") as handle:
        manual_rows = list(csv.DictReader(handle))

    only = {source_id.strip() for source_id in args.only.split(",") if source_id.strip()}
    unknown = only - set(PARSERS)
    if unknown:
        sys.exit(f"no parser for: {sorted(unknown)}")

    mode = "snapshot cited by manual rows" if args.snapshot_from_manual else "newest snapshot"
    print(f"mode: {mode}; {'APPEND' if args.append else 'dry run (nothing written to endorsements_manual.csv)'}")
    print(f"DEDUP_KEY = {DEDUP_KEY}\n")

    all_output, totals = [], {}
    for source_id, module_name in PARSERS.items():
        if only and source_id not in only:
            continue
        module = importlib.import_module(f"endorsement_parsers.{module_name}")
        source_manual = [row for row in manual_rows if row["source_id"] == source_id]
        if args.snapshot_from_manual:
            snapshots = manual_snapshots(source_id, source_manual, module.SNAPSHOT_EXTENSION)
        else:
            snapshots = newest_snapshot(source_id, module.SNAPSHOT_EXTENSION)
        output_rows, lines, counts = compare_source(source_id, module, snapshots, source_manual)
        print("\n".join(lines) + "\n")
        all_output.extend(output_rows)
        if counts:
            totals[source_id] = counts

    with open(EXTRACTED_PATH, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=MANUAL_COLUMNS + EXTRA_OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(all_output)

    print("SUMMARY  source | parsed | matched | parser-only | manual-only | dropped")
    for source_id, counts in totals.items():
        print(f"  {source_id} | {counts['parsed']} | {counts['matched']} | {counts['parser_only']} | "
              f"{counts['manual_only']} | {counts['dropped']}")
    print(f"\nwrote {len(all_output)} rows to {repo_relative(EXTRACTED_PATH)}")

    if args.append:
        append_new_rows(all_output, manual_rows)


if __name__ == "__main__":
    main()
