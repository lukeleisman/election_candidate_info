"""Keep only OUR committees' rows of the three big ISBE files, and update them without the full files.

Why (user, 2026-12-01): the page uses rows of the ~164 committees in data/crosswalk/candidate_committee.csv only
(build_finance_tables.py load_reports / load_receipts; build_donor_mix.py load_receipts). Those rows are ~33 MB of
the ~1.27 GB of Receipts.txt + FiledDocs.txt + D2Totals.txt (measured 2026-12-01). The automated refresh keeps just
those rows (committed, in SUBSET_DIR) and never needs the full files. The user does a full pull locally now and then.

Two commands:

  build   (local "full pull"; needs the full files in data/raw/isbe/ from scripts/fetch_isbe.py)
          For each file in SUBSET_FILES: write the header + every line whose CommitteeID is in the crosswalk,
          the byte offset of each kept line in ISBE's file, and FINGERPRINTS of the whole file (a short hash of
          SAMPLE_BYTES bytes every FINGERPRINT_INTERVAL_BYTES). The committee list used is saved in the state.

  update  (automated run; no full files needed)
          Same idea as fetch_isbe.py's incremental download (ISBE rewrites only the recent end of each file), but
          our previous bytes are replaced by the fingerprints:
            1. Ask the server for SAMPLE_BYTES at fingerprint points; find the last point that still matches
               (COMPARE_SAMPLE_COUNT spread-out points first, then a binary search, as in fetch_isbe.first_difference).
            2. Download from that point to the end of the file.
            3. Keep our lines that start before the first full line of the download; drop the rest; add the
               downloaded lines of the committees covered by the last build.
            4. Fingerprints before the point are kept; the ones after are computed from the download.
          Committees in the crosswalk that the last build did not cover are listed (not_covered_committees in
          LAST_UPDATE_PATH): their older rows are only in a full pull. See NEW_COMMITTEE_ROWS.

Outputs (SUBSET_DIR, committed):
  <file>                 header + kept lines, verbatim bytes (same format as ISBE's file)
  <file>.offsets         one line per kept line: its byte offset in ISBE's file
  state.json             per file: server size, Last-Modified, fingerprints, how/when last built or updated;
                         committee_ids covered; when the last full pull (build) was made
  last_update.json       what the last `update` did (requests, bytes, lines dropped/added, not covered committees)

Usage (from the repo root):
  python scripts/isbe_subset.py build
  python scripts/isbe_subset.py build --out DIR      write elsewhere (for comparing against an update)
  python scripts/isbe_subset.py update
"""

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
# Same server, User-Agent, range requests and politeness as the full download (mirror, don't re-derive).
from fetch_isbe import (  # noqa: E402
    COMPARE_SAMPLE_COUNT, ISBE_BASE_URL, RANGE_PIECE_BYTES, SECONDS_BETWEEN_REQUESTS,
    SECONDS_BETWEEN_SMALL_REQUESTS, USER_AGENT, get_range, server_facts)

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
REPO = Path(__file__).resolve().parent.parent
RAW_ISBE_DIR = REPO / "data" / "raw" / "isbe"            # full files (local only, gitignored)
RAW_MANIFEST_PATH = RAW_ISBE_DIR / "manifest.json"       # Last-Modified of the local full files (fetch_isbe.py)
SUBSET_DIR = REPO / "data" / "isbe_subset"               # committed
STATE_FILE_NAME = "state.json"
LAST_UPDATE_FILE_NAME = "last_update.json"
CROSSWALK_PATH = REPO / "data" / "crosswalk" / "candidate_committee.csv"

# The big files the page reads (build_finance_tables.py, build_donor_mix.py). The small ISBE files
# (Committees.txt, Candidates.txt, ...) are still downloaded whole by fetch_isbe.py.
SUBSET_FILES = ["Receipts.txt", "FiledDocs.txt", "D2Totals.txt"]
# Column holding the committee ID in each of SUBSET_FILES (checked in each header 2026-12-01).
COMMITTEE_ID_COLUMN = "CommitteeID"

# Which committees to keep: every committee_id in the crosswalk, INCLUDING counts_toward == "excluded"
# (finance leaves those out itself; keeping them costs little and avoids a full pull if one is un-excluded).
KEEP_EXCLUDED_COMMITTEES = True

# Fingerprints: hash SAMPLE_BYTES bytes starting every FINGERPRINT_INTERVAL_BYTES bytes.
# Receipts.txt (~1.07 GB) -> ~1,070 fingerprints. Finer spacing = less re-downloaded, more fingerprints stored.
# SAMPLE_BYTES = fetch_isbe.COMPARE_CHUNK_BYTES (2,000), and must be longer than any line (Receipts lines are
# ~150-400 bytes) so the first full line after a matching point can be found inside the matched sample.
FINGERPRINT_INTERVAL_BYTES = 1_000_000
SAMPLE_BYTES = 2_000
FINGERPRINT_HEX_CHARS = 16          # first 16 hex characters of sha256 per sample (64 bits: enough to compare)

# When the crosswalk has committees the last build did not cover (their older rows are only in a full pull):
#   "skip_until_full_pull"  keep none of their rows; they show no money until the user's next full pull
#   "add_recent_rows"       add their rows from the downloaded end only (partial money until the full pull)
# User, 2026-12-02: "add_recent_rows", with a flag that they might be incomplete. The committees are saved as
# partial_committee_ids in state.json (build_finance_tables.py -> page flag) and listed in last_update.json
# (warnings issue). A full pull (build) clears the list.
NEW_COMMITTEE_ROWS = "add_recent_rows"

# If the very start of a file differs (fingerprint 0), an update can't be done: the subset of that file is left
# as it was (older data) and the file is listed in last_update.json as needing a full pull.

# ---------------------------------------------------------------------------


def utc_now_text():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fingerprint(sample):
    return hashlib.sha256(sample).hexdigest()[:FINGERPRINT_HEX_CHARS]


def fingerprint_offsets(file_size):
    """Offsets of every fingerprint sample that fits inside a file of file_size bytes."""
    return list(range(0, file_size - SAMPLE_BYTES + 1, FINGERPRINT_INTERVAL_BYTES))


def crosswalk_committee_ids():
    """Committee IDs to keep (strings), from the crosswalk."""
    crosswalk = pd.read_csv(CROSSWALK_PATH, dtype=str, keep_default_na=False)
    if not KEEP_EXCLUDED_COMMITTEES:
        crosswalk = crosswalk[crosswalk["counts_toward"] != "excluded"]
    return sorted(set(crosswalk["committee_id"]) - {""}, key=int)


def committee_column_index(header_line):
    columns = header_line.decode("cp1252").rstrip("\r\n").split("\t")
    return columns.index(COMMITTEE_ID_COLUMN)


def line_committee(line, column_index):
    """CommitteeID field of one raw line (bytes), or b'' if the line is too short."""
    fields = line.split(b"\t", column_index + 1)
    return fields[column_index] if len(fields) > column_index else b""


def split_lines(data):
    """Lines of data, each ending with b"\n" (the last one may not), as `for line in binary_file` gives them."""
    lines = data.split(b"\n")
    result = [line + b"\n" for line in lines[:-1]]
    if lines[-1]:
        result.append(lines[-1])
    return result


def write_subset(out_dir, file_name, header_line, kept_lines, kept_offsets):
    (out_dir / file_name).write_bytes(header_line + b"".join(kept_lines))
    (out_dir / f"{file_name}.offsets").write_text("".join(f"{offset}\n" for offset in kept_offsets))


def read_subset(directory, file_name):
    """(header line, [lines], [offsets]) of a subset file."""
    with open(directory / file_name, "rb") as handle:
        header_line = handle.readline()
        lines = handle.readlines()
    offsets = [int(text) for text in (directory / f"{file_name}.offsets").read_text().split()]
    if len(offsets) != len(lines):
        raise SystemExit(f"{file_name}: {len(lines)} lines but {len(offsets)} offsets")
    return header_line, lines, offsets


# ----- build (local full pull) ---------------------------------------------------------------------------------

def last_modified_of_local_copy(file_name):
    """Last-Modified recorded by fetch_isbe.py for the local full copy of file_name."""
    manifest = json.loads(RAW_MANIFEST_PATH.read_text())
    records = [record for record in manifest if record["file"] == file_name]
    return records[-1]["last_modified"], records[-1]["retrieved_at"]


def build(out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    committee_ids = crosswalk_committee_ids()
    wanted = {committee_id.encode() for committee_id in committee_ids}
    state = {"built_at": utc_now_text(), "committee_ids": committee_ids, "partial_committee_ids": [],
             "fingerprint_interval_bytes": FINGERPRINT_INTERVAL_BYTES, "sample_bytes": SAMPLE_BYTES, "files": {}}
    for file_name in SUBSET_FILES:
        path = RAW_ISBE_DIR / file_name
        kept_lines, kept_offsets, total_lines = [], [], 0
        with open(path, "rb") as handle:
            header_line = handle.readline()
            column_index = committee_column_index(header_line)
            offset = len(header_line)
            for line in handle:
                total_lines += 1
                if line_committee(line, column_index) in wanted:
                    kept_lines.append(line)
                    kept_offsets.append(offset)
                offset += len(line)
        file_size = path.stat().st_size
        with open(path, "rb") as handle:
            fingerprints = []
            for sample_offset in fingerprint_offsets(file_size):
                handle.seek(sample_offset)
                fingerprints.append(fingerprint(handle.read(SAMPLE_BYTES)))
        write_subset(out_dir, file_name, header_line, kept_lines, kept_offsets)
        last_modified, retrieved_at = last_modified_of_local_copy(file_name)
        state["files"][file_name] = {
            "server_bytes": file_size, "last_modified": last_modified, "fingerprints": fingerprints,
            "method": "build_from_full_copy", "full_copy_retrieved_at": retrieved_at, "updated_at": state["built_at"],
            "kept_lines": len(kept_lines),
        }
        print(f"{file_name}: {total_lines:,} lines, kept {len(kept_lines):,} "
              f"({sum(map(len, kept_lines)) / 1e6:.1f} MB); {len(fingerprints):,} fingerprints; "
              f"Last-Modified {last_modified}")
    (out_dir / STATE_FILE_NAME).write_text(json.dumps(state, indent=1) + "\n")
    print(f"{len(committee_ids)} committees; written to {out_dir}")


# ----- update (automated run) ----------------------------------------------------------------------------------

def last_matching_fingerprint(session, url, fingerprints, server_size):
    """Index of the last fingerprint the server still matches (None = the first one differs).

    Like fetch_isbe.first_difference: COMPARE_SAMPLE_COUNT spread-out fingerprints, then a binary search between
    the last matching one and the first differing one. Assumes (as fetch_isbe.py does) that everything before the
    first difference is unchanged. Returns (index or None, requests made).
    """
    requests_made = 0
    usable = [index for index in range(len(fingerprints))
              if index * FINGERPRINT_INTERVAL_BYTES + SAMPLE_BYTES <= server_size]

    def same_at(index):
        nonlocal requests_made
        start = index * FINGERPRINT_INTERVAL_BYTES
        sample, _ = get_range(session, url, start, start + SAMPLE_BYTES - 1)
        requests_made += 1
        time.sleep(SECONDS_BETWEEN_SMALL_REQUESTS)
        return fingerprint(sample) == fingerprints[index]

    if not usable:
        return None, requests_made
    last = usable[-1]
    spread = sorted({round(step * last / (COMPARE_SAMPLE_COUNT - 1)) for step in range(COMPARE_SAMPLE_COUNT)})
    results = {index: same_at(index) for index in spread}
    differing = [index for index in spread if not results[index]]
    if not differing:
        return last, requests_made
    if differing[0] == spread[0]:
        return None, requests_made
    low = max(index for index in spread if index < differing[0])
    high = differing[0]
    while high - low > 1:
        middle = (low + high) // 2
        if same_at(middle):
            low = middle
        else:
            high = middle
    return low, requests_made


def download_from(session, url, start, server_size, last_modified_at_start):
    """Bytes start..end of the server file, in RANGE_PIECE_BYTES pieces; stops if the file is replaced."""
    pieces, offset = [], start
    while offset < server_size:
        piece, headers = get_range(session, url, offset, offset + RANGE_PIECE_BYTES - 1)
        if headers.get("Last-Modified") != last_modified_at_start:
            raise SystemExit(f"{url}: ISBE replaced the file while we downloaded it. Run again.")
        pieces.append(piece)
        offset += len(piece)
        if offset < server_size:
            time.sleep(SECONDS_BETWEEN_REQUESTS)
    return b"".join(pieces)


def update_file(session, file_name, file_state, covered_ids, crosswalk_ids):
    """Update one subset file in SUBSET_DIR; return (new file_state, report row)."""
    url = ISBE_BASE_URL + file_name
    report = {"file": file_name, "url": url}
    server_size, last_modified = server_facts(session, url)
    report.update(server_bytes=server_size, last_modified=last_modified)
    if last_modified == file_state["last_modified"] and server_size == file_state["server_bytes"]:
        report["result"] = "unchanged"
        return file_state, report

    fingerprints = file_state["fingerprints"]
    match_index, requests_made = last_matching_fingerprint(session, url, fingerprints, server_size)
    report["compare_requests"] = requests_made
    if match_index is None:
        report["result"] = "start_differs_needs_full_pull"
        return file_state, report

    start = match_index * FINGERPRINT_INTERVAL_BYTES
    downloaded = download_from(session, url, start, server_size, last_modified)
    if start + len(downloaded) != server_size:
        raise SystemExit(f"{file_name}: downloaded to byte {start + len(downloaded):,}, server has {server_size:,}")
    # The first full line of the download starts after the first newline inside the matched sample; that line
    # started at the same offset in our previous version too (the bytes before it are unchanged).
    newline_at = downloaded.find(b"\n", 0, SAMPLE_BYTES)
    if newline_at < 0:
        raise SystemExit(f"{file_name}: no line end within {SAMPLE_BYTES} bytes of offset {start}; raise SAMPLE_BYTES")
    first_new_line_offset = start + newline_at + 1

    header_line, lines, offsets = read_subset(SUBSET_DIR, file_name)
    column_index = committee_column_index(header_line)
    keep_count = sum(1 for offset in offsets if offset < first_new_line_offset)   # offsets are in file order
    dropped = len(lines) - keep_count
    lines, offsets = lines[:keep_count], offsets[:keep_count]

    # NEW_COMMITTEE_ROWS: which committees' downloaded rows are added.
    add_ids = set(covered_ids)
    if NEW_COMMITTEE_ROWS == "add_recent_rows":
        add_ids |= set(crosswalk_ids)
    wanted = {committee_id.encode() for committee_id in add_ids}
    added = 0
    position = newline_at + 1
    # Split on b"\n" only, exactly like reading the full file line by line in build() (splitlines() would also
    # split on a lone b"\r").
    for line in split_lines(downloaded[position:]):
        if line_committee(line, column_index) in wanted:
            lines.append(line)
            offsets.append(start + position)
            added += 1
        position += len(line)
    write_subset(SUBSET_DIR, file_name, header_line, lines, offsets)

    new_fingerprints = fingerprints[:match_index + 1]
    for sample_offset in fingerprint_offsets(server_size)[match_index + 1:]:
        new_fingerprints.append(fingerprint(downloaded[sample_offset - start:sample_offset - start + SAMPLE_BYTES]))
    new_state = dict(file_state, server_bytes=server_size, last_modified=last_modified, fingerprints=new_fingerprints,
                     method="update", updated_at=utc_now_text(), kept_lines=len(lines))
    report.update(result="updated", kept_from_offset=start, downloaded_bytes=len(downloaded),
                  lines_dropped=dropped, lines_added=added, kept_lines=len(lines))
    return new_state, report


def update():
    state = json.loads((SUBSET_DIR / STATE_FILE_NAME).read_text())
    if (state["fingerprint_interval_bytes"], state["sample_bytes"]) != (FINGERPRINT_INTERVAL_BYTES, SAMPLE_BYTES):
        raise SystemExit("fingerprint settings changed since the last build: run `build` (full pull) first")
    covered_ids = state["committee_ids"]
    crosswalk_ids = crosswalk_committee_ids()
    not_covered = sorted(set(crosswalk_ids) - set(covered_ids), key=int)

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    state["partial_committee_ids"] = not_covered if NEW_COMMITTEE_ROWS == "add_recent_rows" else []
    run = {"started_at": utc_now_text(), "new_committee_rows": NEW_COMMITTEE_ROWS,
           "not_covered_committees": not_covered, "last_full_pull_at": state["built_at"], "files": []}
    for file_name in SUBSET_FILES:
        print(f"{file_name} ...", flush=True)
        state["files"][file_name], report = update_file(session, file_name, state["files"][file_name],
                                                        covered_ids, crosswalk_ids)
        run["files"].append(report)
        print("  " + ", ".join(f"{key}={value}" for key, value in report.items() if key not in ("file", "url")))
        # Save after each file so a later failure doesn't leave the state out of step with the subset files.
        (SUBSET_DIR / STATE_FILE_NAME).write_text(json.dumps(state, indent=1) + "\n")
        time.sleep(SECONDS_BETWEEN_REQUESTS)
    run["finished_at"] = utc_now_text()
    (SUBSET_DIR / LAST_UPDATE_FILE_NAME).write_text(json.dumps(run, indent=1) + "\n")
    if not_covered:
        print(f"NOTE: {len(not_covered)} crosswalk committees not in the last full pull ({NEW_COMMITTEE_ROWS}): "
              f"{not_covered}")


def main():
    arguments = sys.argv[1:]
    if not arguments or arguments[0] not in ("build", "update"):
        raise SystemExit(__doc__)
    if arguments[0] == "build":
        out_dir = Path(arguments[arguments.index("--out") + 1]).resolve() if "--out" in arguments else SUBSET_DIR
        build(out_dir)
    else:
        update()


if __name__ == "__main__":
    main()
