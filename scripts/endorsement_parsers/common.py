"""Helpers shared by every endorsement parser (row building, snapshot paths, quote check, name keys).

Nothing here decides anything about a page: page-specific choices live as constants at the top of
each parser module. The few general choices made here are the named constants below.
"""

import re
import sys
import unicodedata
from pathlib import Path

from bs4 import BeautifulSoup

REPO = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
from match_endorsements import MANUAL_COLUMNS, ENDORSER_TYPES, CYCLE_VALUES, ENDORSEMENT_KINDS  # noqa: E402
from names import NAME_SUFFIXES  # noqa: E402

# ---------------------------------------------------------------------------
# Configuration: every judgment call lives here.
# ---------------------------------------------------------------------------
SNAPSHOT_ROOT = REPO / "data" / "raw" / "endorsements"

# Tags whose text a reader does not see. Mirrors NON_VISIBLE_TAGS in scripts/fetch_endorsement_pages.py
# (copied, not imported, because that script imports `requests` and is being edited in parallel).
NON_VISIBLE_TAGS = ["script", "style", "noscript", "template", "svg"]

# Quotes may skip text with this marker, as the hand-entered rows do ("Heading ... endorser line").
# The quote check splits on it and requires each piece to appear in the page text, in order.
QUOTE_ELISION = " ... "

# Parser rows carry these fixed values (docs/process_endorsement_research.md §3).
ENTERED_BY_PREFIX = "parser:"          # entered_by = parser:<source_id>
NEW_ROW_REVIEW_STATUS = "unreviewed"

# When a parser's cycle depends on words seen on the page (CYCLE_EVIDENCE_ON_PAGE in the module) and
# those words are missing from a snapshot, the row gets this cycle and a note instead of the module's
# usual cycle. "unclear" is the conservative choice (the user decides; see docs §3 on cycle).
CYCLE_IF_EVIDENCE_MISSING = "unclear"

# Snapshot file names are UTC timestamps: 20261124T175053Z.html
SNAPSHOT_NAME_PATTERN = re.compile(r"^(\d{4})(\d{2})(\d{2})T\d{6}Z$")


# ---------------------------------------------------------------------------
# Snapshot files
# ---------------------------------------------------------------------------
def source_id_of(snapshot_path):
    """The source_id is the snapshot's folder name: data/raw/endorsements/<source_id>/<timestamp>.<ext>."""
    return Path(snapshot_path).parent.name


def text_file_for(snapshot_path):
    """The fetcher's visible-text file saved next to an HTML snapshot (same timestamp, .txt)."""
    return Path(snapshot_path).with_suffix(".txt")


def snapshot_date(snapshot_path):
    """YYYY-MM-DD (UTC) from the snapshot's file name; used as seen_on."""
    match = SNAPSHOT_NAME_PATTERN.match(Path(snapshot_path).stem)
    if not match:
        raise ValueError(f"snapshot file name is not a UTC timestamp: {snapshot_path}")
    return "-".join(match.groups())


def repo_relative(path):
    """Path as written in the CSVs (relative to the repo root)."""
    return str(Path(path).resolve().relative_to(REPO))


def load_html(snapshot_path):
    """BeautifulSoup of an HTML snapshot with non-visible tags removed (as the fetcher's text file)."""
    soup = BeautifulSoup(Path(snapshot_path).read_bytes(), "html.parser")
    for tag in soup(NON_VISIBLE_TAGS):
        tag.decompose()
    return soup


def element_lines(element):
    """Visible text lines of one element, the same way the fetcher splits text (one line per text block)."""
    lines = (line.strip() for line in element.get_text("\n").splitlines())
    return [line for line in lines if line]


# ---------------------------------------------------------------------------
# Quote check
# ---------------------------------------------------------------------------
def collapse_whitespace(text):
    """Every run of spaces, tabs and line breaks becomes one space (lines of a list join with a space)."""
    return re.sub(r"\s+", " ", text).strip()


def quote_found_in_text(quote, text_path):
    """True if every QUOTE_ELISION-separated piece of the quote appears, in order, in the page text.

    Only whitespace is normalized (collapse_whitespace). Punctuation, accents and apostrophes must match
    exactly, so a quote typed with ' where the page has ’ fails (reported by the runner).
    """
    page_text = collapse_whitespace(Path(text_path).read_text(encoding="utf-8"))
    position = 0
    for piece in quote.split(QUOTE_ELISION):
        piece = collapse_whitespace(piece)
        if not piece:
            continue
        found_at = page_text.find(piece, position)
        if found_at < 0:
            return False
        position = found_at + len(piece)
    return True


def quote_words(text):
    """Lowercase accent-free words (letters and digits only) of a text, for quote_words_in_order."""
    text = "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))
    return re.findall(r"[a-z0-9]+", text.lower())


def quote_words_in_order(quote, text_path):
    """LOOSE check, used only to sort failed MANUAL quotes into two kinds in the runner's report:
    True if every word of the quote appears in the page's words, in order (gaps allowed). A quote that
    fails the strict check but passes this one differs only in punctuation, apostrophes or how lines
    were joined; one that fails this too has a word that is not on the page (e.g. a typo)."""
    page_words = quote_words(Path(text_path).read_text(encoding="utf-8"))
    position = 0
    for word in quote_words(quote):
        try:
            position = page_words.index(word, position) + 1
        except ValueError:
            return False
    return True


# ---------------------------------------------------------------------------
# Endorser names
# ---------------------------------------------------------------------------
def normalize_endorser(name):
    """Comparison form of an endorser name (for DEDUP_KEY and the endorser-type tables).

    Steps, in order:
      1. strip accents                    'Jeylú Gutiérrez' -> 'Jeylu Gutierrez'
      2. uppercase
      3. drop every character that is not a letter, digit or space (apostrophes straight or curly,
         periods, commas, '&', hyphens become a space)   "IL’s 4CD" and "IL's 4CD" -> 'IL S 4CD'
      4. drop generational suffix words (names.NAME_SUFFIXES: JR SR II III IV)
                                          'Walter Burnett, Jr.' -> 'WALTER BURNETT'
      5. collapse spaces
    Unlike names.normalize_name, one-letter words and digits are kept, so 'SEIU Local 1' and
    'SEIU Local 73' stay different.
    """
    text = "".join(ch for ch in unicodedata.normalize("NFKD", name) if not unicodedata.combining(ch))
    text = text.upper()
    text = re.sub(r"[^A-Z0-9 ]", " ", text)
    words = [word for word in text.split() if word not in NAME_SUFFIXES]
    return " ".join(words)


def endorser_type_from_table(endorser_name, type_table):
    """(endorser_type, note) from a module's hand-filled table keyed by endorser name.

    The table maps endorser name -> (endorser_type, manual row id the choice was copied from).
    Lookup compares normalize_endorser forms. Not in the table -> blank type and a note asking the
    user to choose (the type is never guessed from the name).
    """
    by_normalized = {normalize_endorser(name): value for name, value in type_table.items()}
    found = by_normalized.get(normalize_endorser(endorser_name))
    if found is None:
        return "", "endorser_type left blank: endorser not in the parser's type table; choose by hand"
    endorser_type, copied_from = found
    return endorser_type, f"endorser_type copied from manual row {copied_from}"


# ---------------------------------------------------------------------------
# Rows
# ---------------------------------------------------------------------------
def cycle_fields(text_path, cycle, cycle_evidence, evidence_on_page):
    """(cycle, cycle_evidence, note). If evidence_on_page is given and not in the page text, the cycle
    falls back to CYCLE_IF_EVIDENCE_MISSING with a note."""
    if evidence_on_page and not quote_found_in_text(evidence_on_page, text_path):
        return (CYCLE_IF_EVIDENCE_MISSING, "",
                f"cycle evidence '{evidence_on_page}' not found in this snapshot; was '{cycle}'")
    return cycle, cycle_evidence, ""


def new_row(source_id, snapshot_file, **fields):
    """One output row with every MANUAL_COLUMNS key; unknown keys are an error (catches typos)."""
    unknown = set(fields) - set(MANUAL_COLUMNS)
    if unknown:
        raise KeyError(f"not a MANUAL_COLUMNS field: {sorted(unknown)}")
    row = {column: "" for column in MANUAL_COLUMNS}
    row.update({
        "source_id": source_id,
        "snapshot_file": repo_relative(snapshot_file),
        "seen_on": snapshot_date(snapshot_file),
        "entered_by": ENTERED_BY_PREFIX + source_id,
        "review_status": NEW_ROW_REVIEW_STATUS,
    })
    row.update(fields)
    # endorsement_row_id stays blank: the runner assigns ids only when appending (--append).
    row["endorsement_row_id"] = ""
    check_row_values(row)
    return row


def check_row_values(row):
    """Fail loudly if a fixed value is outside the lists in scripts/match_endorsements.py."""
    if row["endorser_type"] and row["endorser_type"] not in ENDORSER_TYPES:
        raise ValueError(f"endorser_type {row['endorser_type']!r} not in ENDORSER_TYPES")
    if row["cycle"] not in CYCLE_VALUES:
        raise ValueError(f"cycle {row['cycle']!r} not in CYCLE_VALUES")
    if row["endorsement_kind"] not in ENDORSEMENT_KINDS:
        raise ValueError(f"endorsement_kind {row['endorsement_kind']!r} not in ENDORSEMENT_KINDS")


def join_notes(*notes):
    """Non-empty notes joined with '; '."""
    return "; ".join(note for note in notes if note)
