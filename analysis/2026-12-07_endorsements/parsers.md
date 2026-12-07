# Endorsement parsers (PLAN.md §4), built 2026-12-07

Per-source parsers that turn endorsement-page snapshots into rows shaped like
`data/endorsements/endorsements_manual.csv`, plus a runner that compares them with the hand-entered rows.
Nothing was written to `endorsements_manual.csv`, the registry, or the Makefile. No web requests: the
parsers work only on snapshots already on disk in `data/raw/endorsements/`.

## What was built

| File | What it does |
|---|---|
| `scripts/run_endorsement_parsers.py` | Runner. `PARSERS` table (source_id -> module) is the source of truth for which sources have a parser until the registry's `parser` column is filled. Dry run by default. Writes `data/endorsements/endorsements_extracted.csv` (rebuilt every run) and prints the comparison per source. |
| `scripts/endorsement_parsers/common.py` | Shared helpers: snapshot paths, `seen_on` from the snapshot's timestamp, the quote check, `normalize_endorser`, the endorser-type table lookup, the cycle-evidence check, row building (fills `entered_by = parser:<source_id>`, `review_status = unreviewed`, blank `endorsement_row_id`). |
| `scripts/endorsement_parsers/candidate_site.py` | Shared row building for candidates' own pages (candidate_id, cycle, endorser_type from the module's table). |
| `scripts/endorsement_parsers/squarespace.py` | Squarespace "list section" layout (used by Yepez and Gilsenan). |
| `scripts/endorsement_parsers/bsc_action_fund_2027.py` | Better Streets Chicago Action Fund JSON API. |
| `scripts/endorsement_parsers/chicago_dsa_2027.py` | Chicago DSA 2027 announcement post. |
| `scripts/endorsement_parsers/one_peoples_campaign_2027_round1.py` | ONE People's Campaign round-1 post (reads the visible-text file). |
| `scripts/endorsement_parsers/blue_voter_guide.py` | One parser for all eight `bvg_*` / `ward47_dems_bvg` Blue Voter Guide endorser-org pages. |
| `scripts/endorsement_parsers/campaign_ald*.py` | 48 Manaa-Hoppenworth, 14 Gutiérrez, 01 Yepez, 34 Conway, 44 Lawson, 35 Quezada, 32 Gilsenan, 35 Tobón. |

Every module has its selectors, headings and fixed values (endorser_name, endorser_type, cycle,
cycle_evidence, office_raw, URL, candidate_id) as commented constants at the top, each saying what on the
page or in the hand rows justifies it.

### Rules the runner applies
- **Snapshot used.** Default: each source's newest snapshot file with the parser's extension
  (`.json`, `.html`, or `.txt` for ONE People's Campaign). `--snapshot-from-manual`: the snapshot(s) the
  source's manual rows cite (several for 48, 32, 44, where hand rows came from two dates; all are parsed
  and their rows merged, newest snapshot first).
- **Quote check.** A row is dropped and listed if its quote is not in the snapshot's visible text
  (`.txt`). The quote may skip text with ` ... `; each piece must appear in order. Only whitespace is
  normalized, so punctuation and apostrophes must match exactly. For the BSC JSON source the check is
  that the quoted JSON fields equal one candidate in the snapshot.
- **DEDUP_KEY** = `source_id | normalize_endorser(endorser_name) | candidate part`. `normalize_endorser`:
  strip accents, uppercase, drop all punctuation (straight and curly apostrophes, periods, commas, `&`,
  hyphens), drop JR/SR/II/III/IV, collapse spaces (one-letter words and numbers are kept, so "SEIU Local 1"
  and "SEIU Local 73" differ). Candidate part: `id:<candidate_id>` when the row has one (candidates' own
  sites); otherwise `names.normalize_name(candidate_name_raw)` with hyphens as spaces (as the matcher
  does) plus the race from `match_endorsements.race_of(office_raw, ward_raw)`.
- **Comparison per source:** (a) parser-only rows (would be appended), (b) manual-only rows (never
  deleted; listed), (c) matched rows, with any differences in `COMPARE_FIELDS` printed. The manual rows'
  own quotes are also checked against the snapshot each cites: failures are split into **FORMAT ONLY**
  (every word is on the page in order; punctuation, apostrophes or line joins differ) and **WORDS
  MISSING** (a word is not on the page).
- **`--append` (in the code, NOT RUN).** Appends only rows with a new key to `endorsements_manual.csv`,
  never touching existing rows. Ids continue the source's numbering (`<prefix>-NNN`, prefix read from the
  source's existing ids; never reused). Sources with no manual rows (the bvg_* pages) need a prefix in
  `NEW_SOURCE_ROW_ID_PREFIXES` first, else they are skipped. Tested only on a scratch copy of the CSV
  (`tobon-005` came out next after `tobon-004`; a bvg source without a prefix was skipped). The user
  decides when to run it.

### Quote format (differs slightly from the hand rows on purpose)
Parser quotes put ` ... ` between parts that are not next to each other on the page and join an entry's
own lines with a space (exactly as the page text reads). Hand rows often joined lines with ", " (e.g.
"Theresa Mah, IL State Representative, 24th District") or joined a list heading straight to a line further
down. Quotes are not part of the key, so this does not affect matching.

## How to re-run
From the repo root, with the project's conda env:

```
/opt/anaconda3/envs/election-candidate-info/bin/python scripts/run_endorsement_parsers.py                         # newest snapshots (dry run)
/opt/anaconda3/envs/election-candidate-info/bin/python scripts/run_endorsement_parsers.py --snapshot-from-manual  # reproduce check
/opt/anaconda3/envs/election-candidate-info/bin/python scripts/run_endorsement_parsers.py --only campaign_ald32_gilsenan
```
`--only` rebuilds `endorsements_extracted.csv` with just those sources; run without it for the full file.
New snapshots come from `make fetch-endorsements`.

## Verification 1: reproduce the hand rows (`--snapshot-from-manual`)

All 214 hand rows of these 11 sources are reproduced; no parser-only or manual-only rows; no parsed row
dropped by the quote check.

| source | parsed | matched | parser-only | manual-only |
|---|---|---|---|---|
| bsc_action_fund_2027 | 11 | 11 | 0 | 0 |
| chicago_dsa_2027 | 6 | 6 | 0 | 0 |
| one_peoples_campaign_2027_round1 | 17 | 17 | 0 | 0 |
| campaign_ald48_manaa_hoppenworth | 41 | 41 | 0 | 0 |
| campaign_ald14_gutierrez | 37 | 37 | 0 | 0 |
| campaign_ald01_yepez | 36 | 36 | 0 | 0 |
| campaign_ald34_conway | 34 | 34 | 0 | 0 |
| campaign_ald44_lawson | 12 | 12 | 0 | 0 |
| campaign_ald35_quezada | 9 | 9 | 0 | 0 |
| campaign_ald32_gilsenan | 7 | 7 | 0 | 0 |
| campaign_ald35_tobon | 4 | 4 | 0 | 0 |
| 8 Blue Voter Guide pages | 0 | 0 | 0 | 0 (no hand rows; nothing in scope) |

The first ONE People's Campaign run found only 4 of 17 because the parser copied the hand rows' quote
format, which fails the strict quote check (see the OPC item below); fixed by changing the parser's quote
format, not the check.

### Every difference, explained
Matched rows with a field that differs (key is the same after normalization):
- **gutierrez-013** endorser_name: hand `Democratic Party of IL's 4CD`, page `Democratic Party of IL’s 4CD`
  (curly apostrophe). Hand row retyped the apostrophe; its quote is therefore not verbatim.
- **conway-026** endorser_name: hand `LiUNA Chicago Laborers' District Council`, page uses `’`. Same as above.
- **conway-012** endorser_name: hand `Alderman Walter Burnett`, page `Alderman Walter Burnett, Jr.`
  The hand row dropped ", Jr." from the name (its quote keeps it). Matched because normalize_endorser
  drops JR.
- **gilsenan-006**: the page item title is "The People's 32nd" with the description "32nd Ward
  Independent Political Organization"; the hand row joined both as the endorser name. A real judgment the
  parser cannot make from layout, so it is copied as a constant (`ENDORSER_NAME_FROM_HAND_ROWS` in
  campaign_ald32_gilsenan.py).

Hand-row quotes that are not verbatim:
- **WORDS MISSING, a real error: dsa2027-002** quotes "Rossana Rodriguez-Sanchez (33th Ward)"; the page
  says "(33rd Ward)". The row's data (ward 33) is right; only the quote is mistyped.
- FORMAT ONLY (all words present, joins/punctuation differ): opc2027-002..005 and 009..017 (heading
  joined to a later line), leni-001..030 and leni-039 (lines joined with commas), quezada-001..009
  (commas), gilsenan-001..004 and 006 (commas), gutierrez-013 and conway-026 (apostrophe).

Hand-row choices worth a second look (not errors the parser can judge; listed for review):
- endorser_type `elected_official` for people the page shows as not yet in office: gilsenan-001 Drake
  Warren ("Democratic Nominee for Cook County Commissioner"), lawson-011 ("IL State Rep Nominee Paul
  Kendrick"), leni-003 Demi Palecek ("Representative-elect"), yepez-001..003 ("... Elect").
- gutierrez-001..003 (Chuy Garcia, Aaron Ortiz, Alma Anaya) come from hidden share text
  (`#default-share-text`, `display:none`) plus three photos, not from the visible list. The parser copies
  this (switchable, see OPEN QUESTIONS).

## Verification 2: newest snapshots (real new data)

Run after the other session's refresh of 2026-12-07 (~19:05Z) had finished. Snapshots that changed today
and are used here: OPC (20261207T185605Z), Yepez (20261207T190435Z), Gilsenan (20261207T190456Z), Lawson
(20261207T190513Z), Manaa-Hoppenworth (20261207T190517Z). The others were unchanged, so their newest
snapshot is the one the hand rows cite.

| source | parsed | matched | parser-only (NEW) | manual-only |
|---|---|---|---|---|
| bsc_action_fund_2027 | 11 | 11 | 0 | 0 |
| chicago_dsa_2027 | 6 | 6 | 0 | 0 |
| one_peoples_campaign_2027_round1 | 17 | 17 | 0 | 0 (page changed only in the social-media footer) |
| 8 Blue Voter Guide pages | 0 | 0 | 0 | 0 (unchanged; all listings out of scope) |
| campaign_ald48_manaa_hoppenworth | 42 | 41 | **1** | 0 |
| campaign_ald14_gutierrez | 37 | 37 | 0 | 0 |
| campaign_ald01_yepez | 39 | 36 | **3** | 0 |
| campaign_ald34_conway | 34 | 34 | 0 | 0 |
| campaign_ald44_lawson | 13 | 12 | **1** | 0 |
| campaign_ald35_quezada | 9 | 9 | 0 | 0 |
| campaign_ald32_gilsenan | 8 | 7 | **1** | 0 |
| campaign_ald35_tobon | 4 | 4 | 0 | 0 |

**New rows (6), all with blank endorser_type (not in the hand-row tables; choose by hand):**

| source | endorser | candidate | quote |
|---|---|---|---|
| campaign_ald48_manaa_hoppenworth | 48th Ward Neighbors for Justice | ALD-48-001 | Leni has received the following endorsements for reelection in 2027 from these individuals and organizations: ... 48th Ward Neighbors for Justice |
| campaign_ald01_yepez | Beth McElroy Kirkwood | ALD-01-003 | Elected Leaders ... Beth McElroy Kirkwood - MWRD Commissioner |
| campaign_ald01_yepez | Marcelino Garcia | ALD-01-003 | Elected Leaders ... Marcelino Garcia - MWRD Commissioner |
| campaign_ald01_yepez | Theresa Flynn | ALD-01-003 | Elected Leaders ... Theresa Flynn - MWRD Commissioner |
| campaign_ald44_lawson | Chicago Federation of Labor | ALD-44-003 | Endorsements ... Chicago Federation of Labor |
| campaign_ald32_gilsenan | JCUA Votes | ALD-32-002 | Endorsements ... JCUA Votes |

I checked the text diffs of the changed pages by eye: on 48 and 44 the only change is the one added line;
on Yepez the three MWRD commissioners (with testimonials) are the only additions; on Gilsenan the
endorsement list gained "JCUA Votes" and Drake Warren's description changed from "Democratic Nominee for
Cook County Commissioner 10th District" to "Cook County Commissioner-Elect 10th District" (relevant to the
gilsenan-001 endorser_type question above). Gilsenan's cycle evidence ("February 23, 2027") is still on
the page.

## Determinism
Ran the default (newest) mode twice: printed output and `endorsements_extracted.csv` were byte-identical
(checked with `cmp` on the final run, 2026-12-07 after the refresh; 220 rows in the file). The last run
left in place is the default newest-snapshot run.

## Blue Voter Guide: what was excluded
In-scope rule (`blue_voter_guide.py`): the shown election label must match `IN_SCOPE_ELECTION_PATTERN`
(`February 23, 2027`) AND the office must match one of `IN_SCOPE_OFFICE_RULES` (Chicago Mayor, Clerk,
Treasurer, alderperson/ward, Police District Council). Every other listing is printed as `EXCLUDED` with
the reason. On the current snapshots **all 64 listings are excluded**; none is a Chicago municipal race:

| source | election shown | listings | examples |
|---|---|---|---|
| bvg_chicago_growth_project | General on November 3, 2026 | 3 | IL House 8; Cook County Board 10 and 8 |
| bvg_il_veterans_for_change | General on November 3, 2026 | 4 | IL Senate 11; IL House 13; Lake and Sangamon County boards |
| bvg_votevets | General on November 3, 2026 | 7 | Lt. Governor; IL Senate 11; McHenry County offices |
| bvg_grassroots_il_action | General on November 5, 2024 | 3 | U.S. House 3; IL House 4; IL Senate 20 |
| bvg_ward48_dems | General on November 3, 2026 | 2 | Cook County Board 10; Circuit Court 20th Subcircuit |
| ward47_dems_bvg | General on November 3, 2026 | 28 | U.S. Senate, Governor, statewide, county, MWRD, judges |
| bvg_northside_dfa | General on November 3, 2026 | 7 | U.S. House 9; IL House 13; Cook County Board; MWRD |
| bvg_young_dems_chicago | General on November 3, 2026 | 10 | U.S. House 6 and 9; IL Comptroller; IL House; Cook County |

(The full per-listing list prints on every run.)

## OPEN QUESTIONS
1. **Registry `parser` column.** `PARSERS` in the runner is the source of truth for now; fill the
   registry column from it once approved.
2. **Candidate pages: endorser_type.** Chosen by hand per endorser in the hand rows; each module copies
   those choices into `ENDORSER_TYPE_BY_NAME` (with the row id each came from). Any endorser not in the
   table gets a **blank** endorser_type and the note "endorser_type left blank ... choose by hand". The
   new rows found below all have blank types.
3. **Candidate pages: cycle.** Copied from the hand rows as a fixed constant per page. Where the hand
   row's reason is words on the page (48: "for reelection in 2027"; 32: "February 23, 2027"; 01: "State
   Comptroller Elect"), the parser checks those words are still there and otherwise sets cycle to
   `unclear` with a note (`CYCLE_IF_EVIDENCE_MISSING`). Yepez's evidence ("... Elect" titles) will likely
   disappear once those officials take office; the user then re-decides. Pages marked `unclear` (14, 34,
   35 Quezada, 35 Tobón, 44) stay `unclear` until someone decides otherwise.
4. **Gutiérrez hidden share text.** Count the three names that appear only as photos plus hidden share
   text? Hand rows did; `USE_HIDDEN_SHARE_TEXT = True` copies that. Set False to stop.
5. **BSC revoked endorsements.** A candidate with `endorsed: true` and a non-null `revokedInBallot` is
   kept with a note. None exist today.
6. **Blue Voter Guide.** (a) endorser_type for the eight orgs is *proposed* (no hand rows exist): the
   comments in `SOURCES` say why; confirm. (b) No BVG page shows a 2027 election yet, so the election label
   and the office wording BVG will use are unknown; the in-scope patterns are guesses and must be checked
   against the EXCLUDED list when a 2027 election appears. (c) The fetched URL shows only BVG's default
   election; if Feb 2027 is not the default, the registry may need the `?electionId=` URL for it.
7. **Quote format.** Parser quotes use ` ... ` and spaces (verbatim) rather than the hand rows' comma
   joins. OK, or should the hand-row format be mimicked (which fails the strict quote check)?
8. **DEDUP_KEY caveat.** A row with candidate_id and a row without one never share a key, even for the
   same person (does not occur in these sources today).
9. **seen_on** for parser rows is the snapshot's UTC date, not the run date.
