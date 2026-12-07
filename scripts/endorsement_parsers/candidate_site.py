"""Shared row building for candidates' own endorsement pages (campaign_ald* parsers).

Each campaign_ald* module finds its page's entries with its own selectors and passes a list of
(endorser_name, quote) here. Fixed values come from the module's constants:
  CANDIDATE_ID            the page's candidate (copied from the hand rows of that source)
  URL                     page URL (as in the hand rows)
  ENDORSEMENT_KIND        "endorsement"
  CYCLE, CYCLE_EVIDENCE   copied from the hand rows of that source
  CYCLE_EVIDENCE_ON_PAGE  words that must be on the page for CYCLE to stand ("" = no check)
  ENDORSER_TYPE_BY_NAME   endorser name -> (endorser_type, manual row id it was copied from)

OPEN QUESTION (user): endorser_type on these pages was chosen by hand per endorser (union vs
elected_official vs ...). Code cannot make that choice from the text, so each module carries a table
copied from the existing hand rows; an endorser not in the table gets a BLANK endorser_type and a note.
"""

from .common import cycle_fields, endorser_type_from_table, join_notes, new_row, source_id_of, text_file_for


def build_rows(module, snapshot_path, entries):
    """Rows for (endorser_name, quote) pairs found on a candidate's page."""
    source_id = source_id_of(snapshot_path)
    text_path = text_file_for(snapshot_path)
    cycle, cycle_evidence, cycle_note = cycle_fields(text_path, module.CYCLE, module.CYCLE_EVIDENCE,
                                                     module.CYCLE_EVIDENCE_ON_PAGE)
    rows = []
    for endorser_name, quote in entries:
        endorser_type, type_note = endorser_type_from_table(endorser_name, module.ENDORSER_TYPE_BY_NAME)
        rows.append(new_row(
            source_id, text_path,
            endorser_name=endorser_name,
            endorser_type=endorser_type,
            endorsement_kind=module.ENDORSEMENT_KIND,
            candidate_id=module.CANDIDATE_ID,
            cycle=cycle,
            cycle_evidence=cycle_evidence,
            quote=quote,
            url=module.URL,
            notes=join_notes(type_note, cycle_note),
        ))
    return rows
