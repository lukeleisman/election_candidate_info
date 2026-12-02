# Test of scripts/isbe_subset.py, 2026-12-01

Question (user, 2026-12-01): can the automated refresh keep only our committees' rows of the big ISBE files
(~33 MB instead of ~1.3 GB) and still update them from the changed end of ISBE's files?

Steps and results (logs in this folder):
1. `python scripts/isbe_subset.py build` from the local full files (ISBE version of Tue 24 Nov 2026).
   Then `make finance donor-mix` reading the subset (build_finance_tables.py BIG_FILES_SOURCE = "subset"):
   `git diff data/tables` empty, i.e. same tables as from the full files (commit aa85616).
2. `python scripts/isbe_subset.py update` against the live server (ISBE version of Tue 01 Dec 2026):
   17 + 14 + 13 small comparison requests; downloaded 33.6 MB + 6.1 MB + 1.2 MB (update_run.log).
3. `python scripts/fetch_isbe.py Receipts.txt FiledDocs.txt D2Totals.txt` brought the local full files to the same
   Dec 1 version (fetch_isbe_full_files.log), then `isbe_subset.py build --out .../build_from_full_files`
   (build_from_full_files.log).
4. Compared (2) with (3): all three subset files, their .offsets files, and the fingerprints, sizes and
   Last-Modified in state.json are identical (cmp, byte for byte).
   The comparison copy (3) was deleted afterwards (33 MB); rerun step 3 to rebuild it.

Not tested: a same-length edit earlier in a file (same OPEN QUESTION as fetch_isbe.py; covered by the user's
occasional local full pull), and NEW_COMMITTEE_ROWS (no new committees on Dec 1).
