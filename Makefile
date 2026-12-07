# Rerun entry point. Each target runs one step; `make all` runs everything in order.
# Uses the conda env from environment.yml (override with: make PYTHON=/path/to/python ...).
PYTHON ?= conda run --no-capture-output -n election-candidate-info python

# Newest CBOE filing report on disk (file names carry a timestamp, so sort = newest last).
FILING_REPORT = $(shell ls data/raw/cboe/documents/*/"Candidate Filing Report_"*.pdf 2>/dev/null | sort | tail -1)

.PHONY: refresh fetch-isbe-small isbe-subset-update isbe-subset-build isbe-full-pull check-refresh all candidates fetch-cboe candidate-list-check parse-candidates compare-lists ballot-status fetch-isbe committee-proposals isbe-review isbe-rule candidate-committee finance donor-mix display-tables fetch-ward-offices incumbents candidate-links social-accounts follower-counts fetch-endorsements endorsement-leads endorsements dashboard

all: candidates fetch-isbe committee-proposals isbe-review isbe-rule candidate-committee finance donor-mix display-tables incumbents candidate-links dashboard

## Official candidate list (PLAN.md step 2)
# The candidate table (data/candidates/candidates_cboe.csv) is FROZEN since 2026-11-24 (user): IDs never change.
# A refresh downloads CBOE's documents and compares the newest Candidate List with the frozen table;
# candidates no longer listed are greyed out on the page, anything else is flagged
# (data/candidates/candidate_list_flags.csv). parse-candidates / compare-lists are kept for reference only:
# running parse-candidates would rebuild the table (and IDs) from the old Filing Report.
candidates: fetch-cboe candidate-list-check ballot-status

candidate-list-check:
	$(PYTHON) scripts/check_candidate_list.py

fetch-cboe:
	$(PYTHON) scripts/fetch_cboe.py

parse-candidates:
	$(PYTHON) scripts/parse_cboe_filing_report.py "$(FILING_REPORT)"

compare-lists:
	$(PYTHON) scripts/compare_candidate_lists.py

ballot-status:
	$(PYTHON) scripts/build_ballot_status.py

## ISBE campaign-finance bulk files + candidate -> committee evidence (PLAN.md step 3)
fetch-isbe:
	$(PYTHON) scripts/fetch_isbe.py

# Evidence only: ISBE records + linked committees + name matches (Police District Council left out).
committee-proposals:
	$(PYTHON) scripts/propose_committee_matches.py

# The one confirmation (PLAN.md §3a): CBOE candidate -> ISBE record. Reruns keep your marks.
isbe-review:
	$(PYTHON) scripts/build_isbe_record_review.py

# Mark clear cases by rule (reviewed_by = rule_v4); judgment calls stay blank.
# See docs/process_committee_review.md.
isbe-rule:
	$(PYTHON) scripts/apply_isbe_record_rule.py

# Committees of accepted records (as on Illinois Sunshine) + name matches + manual rows.
candidate-committee:
	$(PYTHON) scripts/build_candidate_committee.py

# Money per candidate (PLAN.md §3 finance decisions; settings in FINANCE_CHOICES).
finance:
	$(PYTHON) scripts/build_finance_tables.py

# Donor types, unique donors, concentration (PLAN.md §3). Needs `make finance` first.
donor-mix:
	$(PYTHON) scripts/build_donor_mix.py

# Ward-by-ward display tables (reshape only) + local dashboard (open dashboard/index.html).
display-tables:
	$(PYTHON) scripts/build_display_tables.py

# City data portal "Ward Offices" (one request), used only to cross-check the incumbents table.
fetch-ward-offices:
	mkdir -p data/raw/city
	curl -sSf --max-time 60 -o data/raw/city/ward_offices_htai-wnw4.json "https://data.cityofchicago.org/resource/htai-wnw4.json?\$$limit=100"

# Hand table of current officeholders -> (i) marker. Feb 2027 election only (see the script).
incumbents: display-tables
	$(PYTHON) scripts/check_incumbents.py

# Every website / social / fundraising link from the three website sources.
candidate-links:
	$(PYTHON) scripts/build_candidate_links.py

# Social accounts + follower counts parsed from saved Google results (data/raw/google_search/, gitignored).
# Not a dependency of `dashboard`: on a machine without the raw files it would write an empty table.
# Run after each Google-pass chunk, then `make dashboard`.
social-accounts:
	$(PYTHON) scripts/extract_social_from_google.py

# Follower counts for recorded social links (Bluesky API; TikTok, X, Facebook plugin, YouTube pages), one polite
# request at a time (~1.5 h, mostly Facebook). Not in `all`. Needs data/tables/social_recorded_links_added.csv (make dashboard).
follower-counts:
	$(PYTHON) scripts/social_counts/fetch_follower_counts.py

dashboard: display-tables incumbents candidate-links
	$(PYTHON) scripts/build_dashboard.py

## Endorsements (PLAN.md §4). Not in `all`: fetching sends one request per approved registry row.
# Snapshot every registry row with fetch_approved=yes; data/raw/endorsements/last_run.csv says what changed.
fetch-endorsements:
	$(PYTHON) scripts/fetch_endorsement_pages.py

# Reading list after a fetch: lines naming a candidate (and new lines on candidate sites) in pages that
# changed. Writes data/endorsements/snapshot_name_leads.csv; adds no endorsement rows. Run after `endorsements`.
endorsement-leads:
	$(PYTHON) scripts/scan_endorsement_snapshots.py

# Match endorsements_manual.csv rows to candidate_ids; build data/tables/endorsements_by_candidate.csv.
endorsements:
	$(PYTHON) scripts/match_endorsements.py

## Automated refresh (user, 2026-12-01). Run by .github/workflows/update-data.yml; works from committed files + network
## only (no data/raw/isbe full files, no Google raw files). Big ISBE files: only our committees' rows, kept up to date in
## data/isbe_subset/ (scripts/isbe_subset.py). Not included (local, occasional): isbe-full-pull, Google passes,
## social-accounts, follower-counts, fetch-endorsements.
REFRESH_STEPS = candidates fetch-isbe-small committee-proposals isbe-review isbe-rule candidate-committee \
                isbe-subset-update finance donor-mix endorsements dashboard check-refresh
refresh: $(REFRESH_STEPS)

# The small ISBE files (~16 MB together), downloaded whole. = fetch_isbe.py FILES_TO_FETCH minus the big three.
ISBE_SMALL_FILES = CampaignDisclosureDataDictionary.txt Candidates.txt CanElections.txt CmteCandidateLinks.txt Committees.txt
fetch-isbe-small:
	$(PYTHON) scripts/fetch_isbe.py $(ISBE_SMALL_FILES)

isbe-subset-update:
	$(PYTHON) scripts/isbe_subset.py update

# Hard / soft checks on the result (scripts/check_refresh.py); writes data/refresh/.
check-refresh:
	$(PYTHON) scripts/check_refresh.py

## Local full pull (user, now and then): full ISBE files, then rebuild data/isbe_subset/ from them. Covers committees
## new to the crosswalk (their older rows) and edits earlier in ISBE's files that an update can't see. Commit after.
isbe-subset-build:
	$(PYTHON) scripts/isbe_subset.py build

isbe-full-pull: fetch-isbe committee-proposals isbe-review isbe-rule candidate-committee isbe-subset-build finance donor-mix dashboard
