"""List every line in the endorsement snapshots that names a 2027 candidate (a reading list, not data).

Why: after `make fetch-endorsements`, many pages come back "changed" only because of menus, headlines or
event calendars (30 of 33 on 2026-11-24). This script points at the lines that matter: lines naming a
candidate, marked when the line is new since the page's previous snapshot and when we have no endorsement
row yet for that source + candidate. It never writes endorsement rows; a person (or agent) reads the leads
and enters rows by hand (docs/process_endorsement_research.md).

Input
  data/raw/endorsements/<source_id>/<UTC timestamp>.txt|.json   snapshots (scripts/fetch_endorsement_pages.py)
  data/candidates/candidates_cboe.csv                            the official candidate list
  data/endorsements/endorsements.csv                             matched endorsement rows (scripts/match_endorsements.py)
  config/endorsement_sources.csv                                 registry (org name, source tier)
Output
  data/endorsements/snapshot_name_leads.csv                      one row per (source, candidate, line)

Usage (from the repo root):
  python scripts/scan_endorsement_snapshots.py                   newest vs previous snapshot of every source
  python scripts/scan_endorsement_snapshots.py --before 20261124T000000Z
        pretend the newest snapshot is the last one taken before this UTC timestamp (to test on older runs)
"""

import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from names import NICKNAME_GROUPS, normalize_name, quoted_nicknames  # noqa: E402

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
REPO = Path(__file__).resolve().parent.parent
SNAPSHOT_DIR = REPO / "data" / "raw" / "endorsements"
CANDIDATES_PATH = REPO / "data" / "candidates" / "candidates_cboe.csv"
MATCHED_ENDORSEMENTS_PATH = REPO / "data" / "endorsements" / "endorsements.csv"
REGISTRY_PATH = REPO / "config" / "endorsement_sources.csv"
OUTPUT_PATH = REPO / "data" / "endorsements" / "snapshot_name_leads.csv"

# Snapshot file types read. .txt = visible text the fetcher pulled from HTML. .json = API responses (e.g.
# Better Streets), pretty-printed one value per line before scanning.
SNAPSHOT_SUFFIXES = [".txt", ".json"]

# How a candidate's name is looked for in a line. Both the line and the name go through names.py
# normalize_name (accents stripped, uppercase, punctuation removed), and hyphens count as spaces
# ("Rodriguez-Sanchez" = "RODRIGUEZ SANCHEZ"). A name must appear as whole words.
# Name forms tried for a ballot name of words W1 W2 ... Wn (match_kind in the output):
#   "full_name"      W1 + every tail of the surname words: W1 Wn, W1 Wn-1 Wn, ... , W1 W2 ... Wn
#                    (covers a dropped middle name: 'Anthony Quezada' for ANTHONY JOEL QUEZADA, and
#                    compound surnames: 'Rossana Rodriguez Sanchez')
#   "nickname"       a quoted ballot nickname or a names.py NICKNAME_GROUPS equivalent of W1, + Wn
#                    ('Beth Rochford', 'Jenny Schaffer')
#   "surname_only"   Wn alone; see SURNAME_ONLY_MODE
MATCH_NICKNAMES = True
# Surname-only hits are very noisy (Johnson, Smith, Hall, King, Ward ...). Options:
#   "off"                    never report them
#   "with_endorsement_word"  (default) only when the same line also has a word from ENDORSEMENT_WORDS
#   "all"                    report every surname-only hit
SURNAME_ONLY_MODE = "with_endorsement_word"
# Surnames shorter than this are never matched alone (too many accidental hits).
SURNAME_ONLY_MIN_LETTERS = 4
# Surnames that are also everyday words on these pages; never matched alone (full names still are).
# Seen 2026-12-07: EDWARD WARD (PDC-11) on every "40th Ward"; WILLIAM E. HALL (ALD-06) on "City Hall".
SURNAME_ONLY_SKIP = {"WARD", "HALL"}
# Words (normalized, uppercase) that make a surname-only line worth reading. Matched as word prefixes,
# so "ENDORS" covers endorse / endorsed / endorsement / endorsing.
# (2026-12-07: "ALDER" and "WARD" were tried and dropped: a candidate named WARD matched every "48th Ward".)
ENDORSEMENT_WORDS = ["ENDORS", "BACK", "SUPPORT", "RECOMMEND", "CHAMPION"]

# Which snapshot counts as "new". The fetcher saves a snapshot only when the page's text changed, so the
# newest file can be weeks old. A lead is new only if the source's latest fetch (manifest.json, before any
# --before cutoff) said changed = yes or first AND the line is not in the previous snapshot file.
MANIFEST_PATH = SNAPSHOT_DIR / "manifest.json"

# On a candidate's own site the new lines name the ENDORSERS, not candidates, so a name scan misses them
# (seen 2026-11-24: Gilsenan <- Better Streets). For sources of these registry tiers, every new line in a
# changed page is also listed (match_kind "new_line", no candidate). [] = names only.
REPORT_ALL_NEW_LINES_FOR_TIERS = ["campaign_site"]

# Lines longer than this are cut in the output (the full text stays in the snapshot file).
MAX_LINE_CHARS = 400

OUTPUT_COLUMNS = [
    "source_id", "org_name", "source_tier",
    "candidate_id", "candidate_ballot_name", "name_found", "match_kind",
    "page_changed_in_last_fetch",  # yes / first / no, from the source's latest manifest record
    "line_new",             # yes = this line (normalized) is not in the previous snapshot file; first = no previous file
    "already_in_rows",      # yes = endorsements.csv has a row from this source_id for this candidate
    "line_number", "line_text",
    "snapshot_file", "previous_snapshot_file",
]


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def normalize_text(text):
    """Normalize a line or a name the same way: names.py rules, then hyphens as spaces."""
    return re.sub(r"\s+", " ", normalize_name(text).replace("-", " ")).strip()


def equivalent_first_names(first_name):
    """Other first names in the same NICKNAME_GROUPS group (not the name itself)."""
    others = set()
    for group in NICKNAME_GROUPS:
        if first_name in group:
            others |= group
    others.discard(first_name)
    return others


def name_forms(ballot_name):
    """List of (normalized name form, match_kind) to look for, per the rules in the configuration above.

    Words are split BEFORE hyphens become spaces, so a hyphenated surname is one word here:
    SHEILA GUNN-WARD -> "SHEILA GUNN WARD" and surname "GUNN WARD", never "SHEILA WARD" or "WARD".
    """
    words = normalize_name(ballot_name).split()  # hyphens kept
    forms = []
    if len(words) < 2:
        # e.g. ballot 'S GRONKIEWICZ-DORAN': names.py drops the one-letter first name, leaving the surname.
        # OPEN QUESTION: such candidates are found by surname only (SURNAME_ONLY_MODE rules apply).
        if words and SURNAME_ONLY_MODE != "off":
            forms.append((normalize_text(words[0]), "surname_only"))
        return forms
    first_name, surname_words = words[0], words[1:]
    # W1 + each tail of the remaining words (W1 Wn, W1 Wn-1 Wn, ..., the full name).
    for start in range(len(surname_words)):
        forms.append((normalize_text(" ".join([first_name] + surname_words[start:])), "full_name"))
    last_word = normalize_text(surname_words[-1])
    if MATCH_NICKNAMES:
        nicknames = set(quoted_nicknames(ballot_name)) | equivalent_first_names(first_name)
        for nickname in sorted(nicknames):
            for nickname_word in nickname.split():
                forms.append((f"{nickname_word} {last_word}", "nickname"))
    if SURNAME_ONLY_MODE != "off" and len(last_word.replace(" ", "")) >= SURNAME_ONLY_MIN_LETTERS \
            and last_word not in SURNAME_ONLY_SKIP:
        forms.append((last_word, "surname_only"))
    return forms


def snapshot_lines(path):
    """Lines of one snapshot file as text (JSON pretty-printed first)."""
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix == ".json":
        try:
            text = json.dumps(json.loads(text), indent=1, ensure_ascii=False)
        except json.JSONDecodeError:
            pass  # scan the raw text if it isn't valid JSON
    return [line.strip() for line in text.splitlines()]


def has_endorsement_word(normalized_line):
    return any(re.search(rf"\b{word}", normalized_line) for word in ENDORSEMENT_WORDS)


def snapshots_by_source(cutoff):
    """{source_id: [snapshot paths, oldest first]}; files named after the cutoff timestamp are ignored."""
    result = {}
    for source_dir in sorted(path for path in SNAPSHOT_DIR.iterdir() if path.is_dir()):
        files = sorted(path for path in source_dir.iterdir() if path.suffix in SNAPSHOT_SUFFIXES)
        if cutoff:
            files = [path for path in files if path.stem < cutoff]
        if files:
            result[source_dir.name] = files
    return result


def latest_fetch_change_by_source(cutoff):
    """{source_id: 'changed' value of its latest manifest record before the cutoff}."""
    with open(MANIFEST_PATH, encoding="utf-8") as handle:
        records = json.load(handle)
    latest = {}
    for record in records:
        compact_time = record.get("retrieved_at", "").replace("-", "").replace(":", "")  # 20261207T185717Z
        if cutoff and compact_time >= cutoff:
            continue
        if record.get("result") == "ok":
            latest[record["source_id"]] = record.get("changed", "")
    return latest


def main():
    cutoff = sys.argv[sys.argv.index("--before") + 1] if "--before" in sys.argv else None
    change_by_source = latest_fetch_change_by_source(cutoff)

    registry = {row["source_id"]: row for row in read_csv(REGISTRY_PATH)}
    candidates = read_csv(CANDIDATES_PATH)
    # Name forms per candidate, compiled once. A longer form is tried first so that a line naming
    # "ROSSANA RODRIGUEZ SANCHEZ" reports that form rather than "ROSSANA SANCHEZ".
    candidate_patterns = []
    for candidate in candidates:
        forms = sorted(set(name_forms(candidate["ballot_name_raw"])), key=lambda form: -len(form[0]))
        compiled = [(form, kind, re.compile(rf"\b{re.escape(form)}\b")) for form, kind in forms]
        candidate_patterns.append((candidate, compiled))

    # (source_id, candidate_id) pairs that already have an endorsement row (entered or proposed match).
    rows_by_source = set()
    for row in read_csv(MATCHED_ENDORSEMENTS_PATH):
        candidate_id = row.get("candidate_id") or row.get("candidate_id_proposed")
        if candidate_id:
            rows_by_source.add((row["source_id"], candidate_id))

    leads = []
    for source_id, files in snapshots_by_source(cutoff).items():
        newest, previous = files[-1], (files[-2] if len(files) > 1 else None)
        previous_lines = {normalize_text(line) for line in snapshot_lines(previous)} if previous else set()
        registry_row = registry.get(source_id, {})
        page_changed = change_by_source.get(source_id, "")
        report_new_lines = registry_row.get("source_tier", "") in REPORT_ALL_NEW_LINES_FOR_TIERS
        for line_number, line in enumerate(snapshot_lines(newest), start=1):
            normalized_line = normalize_text(line)
            if not normalized_line:
                continue
            line_new = "first" if previous is None else "yes" if normalized_line not in previous_lines else "no"
            named_before = len(leads)
            for candidate, compiled in candidate_patterns:
                for form, kind, pattern in compiled:
                    if not pattern.search(normalized_line):
                        continue
                    if kind == "surname_only" and SURNAME_ONLY_MODE == "with_endorsement_word" \
                            and not has_endorsement_word(normalized_line):
                        break  # surname alone without an endorsement word: not reported
                    leads.append({
                        "source_id": source_id,
                        "org_name": registry_row.get("org_name", ""),
                        "source_tier": registry_row.get("source_tier", ""),
                        "candidate_id": candidate["candidate_id"],
                        "candidate_ballot_name": candidate["ballot_name_raw"],
                        "name_found": form,
                        "match_kind": kind,
                        "page_changed_in_last_fetch": page_changed,
                        "line_new": line_new,
                        "already_in_rows": "yes" if (source_id, candidate["candidate_id"]) in rows_by_source else "no",
                        "line_number": line_number,
                        "line_text": line[:MAX_LINE_CHARS],
                        "snapshot_file": str(newest.relative_to(REPO)),
                        "previous_snapshot_file": str(previous.relative_to(REPO)) if previous else "",
                    })
                    break  # one lead per candidate per line: the longest form that matched
            # Candidate-site lines that are new in a changed page, when no candidate was named on them.
            if report_new_lines and len(leads) == named_before and page_changed == "yes" and line_new == "yes":
                leads.append({
                    "source_id": source_id, "org_name": registry_row.get("org_name", ""),
                    "source_tier": registry_row.get("source_tier", ""),
                    "candidate_id": "", "candidate_ballot_name": "", "name_found": "", "match_kind": "new_line",
                    "page_changed_in_last_fetch": page_changed, "line_new": line_new, "already_in_rows": "",
                    "line_number": line_number, "line_text": line[:MAX_LINE_CHARS],
                    "snapshot_file": str(newest.relative_to(REPO)),
                    "previous_snapshot_file": str(previous.relative_to(REPO)) if previous else "",
                })

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(leads)

    # Summary: per source, leads on new lines of pages that changed in the latest fetch.
    print(f"{len(leads)} leads written to {OUTPUT_PATH.relative_to(REPO)}"
          f" (surname-only mode: {SURNAME_ONLY_MODE}{', before ' + cutoff if cutoff else ''})")
    print("Per source (changed in latest fetch): new name lines with no row yet / new name lines / "
          "other new lines (candidate sites) / all leads")
    by_source = {}
    for lead in leads:
        counts = by_source.setdefault(lead["source_id"], [0, 0, 0, 0])
        counts[3] += 1
        if lead["page_changed_in_last_fetch"] in ("yes", "first") and lead["line_new"] in ("yes", "first"):
            if lead["match_kind"] == "new_line":
                counts[2] += 1
            else:
                counts[1] += 1
                if lead["already_in_rows"] == "no":
                    counts[0] += 1
    for source_id, (new_no_row, new_named, new_other, total) in sorted(
            by_source.items(), key=lambda item: (-item[1][0], -item[1][2])):
        if new_named or new_other:
            print(f"  {source_id:45} {new_no_row:4} / {new_named:4} / {new_other:4} / {total:4}")


if __name__ == "__main__":
    main()
