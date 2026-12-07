"""Per-source endorsement parsers (PLAN.md §4). Run them with scripts/run_endorsement_parsers.py.

Each module in this package handles one page layout and exposes:
  SNAPSHOT_EXTENSION                 which snapshot file it reads (".html" or ".json")
  parse(snapshot_path) -> list[dict] rows with the MANUAL_COLUMNS fields of scripts/match_endorsements.py
optionally:
  parse_with_report(snapshot_path) -> (rows, report_lines)   lines the runner prints (e.g. exclusions)
  quote_found(quote, snapshot_path) -> bool                  own quote check (JSON sources)

Shared code is in common.py (row building, snapshot paths, quote check, endorser-name normalization)
and squarespace.py (Squarespace "list section" layout used by two candidate sites).
"""
