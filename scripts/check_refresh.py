"""Checks after an automated refresh (`make refresh`), before anything is published.

Compares the rebuilt tables with the last committed version (git HEAD) and looks for things the user must see.
  HARD  -> nothing is published; the workflow run fails (GitHub emails the repo owner).
  SOFT  -> published anyway (user, 2026-12-01: "it should publish all updates available to it"); listed as one comment
           on the GitHub issue ISSUE_TITLE (.github/workflows/update-data.yml).
A build error stops `make refresh` before this script runs, which also blocks publishing.

Outputs (data/refresh/, committed with each publish):
  check_report.md     everything below, for the run's summary page
  soft_warnings.md    soft warnings only (empty file = none)
  result.json         checked_at, hard_failures, soft_warning_count, docs_changed

Usage:
  python scripts/check_refresh.py
"""

import csv
import io
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Configuration: every threshold lives here.
# ---------------------------------------------------------------------------
REPO = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO / "data" / "refresh"
DOCS_DIR = "docs"                                     # what GitHub Pages serves (the live page)

FINANCE_SUMMARY = "data/tables/finance_summary.csv"
LIST_CHECK = "data/candidates/candidate_list_check.csv"
LIST_FLAGS = "data/candidates/candidate_list_flags.csv"
ISBE_REVIEW = "data/crosswalk/candidate_isbe_review.csv"
FINANCE_REPORTS = "data/tables/finance_reports.csv"
SUBSET_STATE = "data/isbe_subset/state.json"
SUBSET_LAST_UPDATE = "data/isbe_subset/last_update.json"

# HARD: more candidates newly off the ballot in one run than this = probably a parsing problem, not real removals.
# (12 came off at once on the 11/25/2026 list.)
MAX_NEWLY_OFF_LIST_PER_RUN = 25

# HARD: a candidate's money column falls by more than this fraction AND more than this many dollars since the last
# publish. Totals since a fixed date should not fall (an amended report can lower them a little).
MONEY_COLUMN_CHECKED = "since_2023_07_01_raised"
MONEY_DROP_FRACTION = 0.25
MONEY_DROP_MIN_DOLLARS = 10_000

# SOFT: remind the user to do a local full pull (make isbe-full-pull) when the last one is older than this.
FULL_PULL_REMINDER_DAYS = 30

# ---------------------------------------------------------------------------


def read_csv_now(path):
    full = REPO / path
    return list(csv.DictReader(open(full, newline=""))) if full.exists() else []


def read_csv_at_head(path):
    """Rows of path as last committed ([] if not in git yet)."""
    shown = subprocess.run(["git", "show", f"HEAD:{path}"], cwd=REPO, capture_output=True, text=True)
    return list(csv.DictReader(io.StringIO(shown.stdout))) if shown.returncode == 0 else []


def days_since(timestamp_text):
    then = datetime.strptime(timestamp_text[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - then).days


def main():
    hard, soft, info = [], [], []

    # --- Candidates off the ballot (scripts/check_candidate_list.py) ---
    before = {row["candidate_id"]: row["list_result"] for row in read_csv_at_head(LIST_CHECK)}
    now = {row["candidate_id"]: row for row in read_csv_now(LIST_CHECK)}
    newly_off = [row for candidate_id, row in now.items()
                 if row["list_result"] == "not_on_list" and before.get(candidate_id) != "not_on_list"]
    if len(newly_off) > MAX_NEWLY_OFF_LIST_PER_RUN:
        hard.append(f"{len(newly_off)} candidates newly off the ballot in one run "
                    f"(> MAX_NEWLY_OFF_LIST_PER_RUN = {MAX_NEWLY_OFF_LIST_PER_RUN}): check the Candidate List parse")
    elif newly_off:
        soft.append(f"{len(newly_off)} candidate(s) newly off the ballot (greyed out): " + "; ".join(
            f"{row['candidate_id']} {row['ballot_name_raw']} ({row['removal_reason']})" for row in newly_off))

    flags = read_csv_now(LIST_FLAGS)
    if flags:
        soft.append(f"{len(flags)} Candidate List flag(s) for you in {LIST_FLAGS} (page not changed for them)")

    # --- ISBE record judgment calls (make isbe-rule leaves them blank) ---
    blank_calls = [row for row in read_csv_now(ISBE_REVIEW)
                   if row["rule_outcome"] == "judgment_call" and not row["accept"].strip()]
    if blank_calls:
        soft.append(f"{len(blank_calls)} ISBE record judgment call(s) with blank accept in {ISBE_REVIEW}: "
                    + ", ".join(sorted({row['candidate_id'] for row in blank_calls})))

    # --- Money drops ---
    old_money = {row["candidate_id"]: row.get(MONEY_COLUMN_CHECKED, "") for row in read_csv_at_head(FINANCE_SUMMARY)}
    for row in read_csv_now(FINANCE_SUMMARY):
        try:
            old_value, new_value = float(old_money[row["candidate_id"]]), float(row[MONEY_COLUMN_CHECKED])
        except (KeyError, ValueError):
            continue
        drop = old_value - new_value
        if old_value > 0 and drop > MONEY_DROP_MIN_DOLLARS and drop / old_value > MONEY_DROP_FRACTION:
            hard.append(f"{row['candidate_id']} {MONEY_COLUMN_CHECKED} fell from {old_value:,.0f} to {new_value:,.0f}")

    # --- Quarterly reports newer than REPORTS_THROUGH_DATE (scripts/build_finance_tables.py) ---
    late = [row for row in read_csv_now(FINANCE_REPORTS)
            if row["not_used_reason"] == "after_reports_through_date" and row["Archived"] == "False"]
    if late:
        soft.append(f"{len(late)} live report(s) end after REPORTS_THROUGH_DATE (not used): time to move "
                    f"REPORTS_THROUGH_DATE in scripts/build_finance_tables.py")

    # --- ISBE subset (scripts/isbe_subset.py) ---
    state = json.loads((REPO / SUBSET_STATE).read_text())
    last_update_path = REPO / SUBSET_LAST_UPDATE
    if last_update_path.exists():
        last_update = json.loads(last_update_path.read_text())
        if last_update["not_covered_committees"]:
            soft.append(f"Committees not in the last full pull ({last_update['new_committee_rows']}): "
                        f"{last_update['not_covered_committees']}: run `make isbe-full-pull` locally")
        for report in last_update["files"]:
            if report["result"] == "start_differs_needs_full_pull":
                soft.append(f"{report['file']}: start of ISBE's file changed, subset NOT updated (older data): "
                            f"run `make isbe-full-pull` locally")
            info.append(f"ISBE {report['file']}: {report['result']}"
                        + (f", {report['downloaded_bytes']:,} bytes downloaded" if "downloaded_bytes" in report else ""))
    age = days_since(state["built_at"])
    if age > FULL_PULL_REMINDER_DAYS:
        soft.append(f"Last local full pull was {age} days ago (> FULL_PULL_REMINDER_DAYS = {FULL_PULL_REMINDER_DAYS})")

    # --- Did the published page change? ---
    status = subprocess.run(["git", "status", "--porcelain", DOCS_DIR], cwd=REPO, capture_output=True, text=True)
    docs_changed = bool(status.stdout.strip())

    # --- Write outputs ---
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    checked_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    report = [f"# Refresh check {checked_at}", "",
              f"**{'HARD CHECK FAILED: not published' if hard else 'Hard checks passed'}**; "
              f"page changed: {docs_changed}", ""]
    for title, items in [("Hard failures", hard), ("Soft warnings", soft), ("Info", info)]:
        report += [f"## {title}", ""] + ([f"- {item}" for item in items] or ["- none"]) + [""]
    (OUTPUT_DIR / "check_report.md").write_text("\n".join(report))
    (OUTPUT_DIR / "soft_warnings.md").write_text(
        "\n".join([f"Refresh check {checked_at}:", ""] + [f"- {item}" for item in soft]) + "\n" if soft else "")
    (OUTPUT_DIR / "result.json").write_text(json.dumps(
        {"checked_at": checked_at, "hard_failures": hard, "soft_warning_count": len(soft),
         "docs_changed": docs_changed}, indent=1) + "\n")
    print("\n".join(report))
    if hard:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
