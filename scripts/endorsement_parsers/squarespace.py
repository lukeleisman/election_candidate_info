"""Squarespace "list section" layout, used by campaign_ald01_yepez and campaign_ald32_gilsenan.

Layout read on the 2026-11-24 snapshots of both sites: each list is a <section> holding
  .list-section-title                  the list's heading (e.g. "Elected Leaders", "Endorsements")
  h2.list-item-content__title          one per item (the endorser line)
  .list-item-content__description      optional text under the title (a testimonial, or a role)
"""

from .common import collapse_whitespace, element_lines

# ---------------------------------------------------------------------------
# Configuration: the layout's selectors.
# ---------------------------------------------------------------------------
LIST_TITLE_SELECTOR = ".list-section-title"
ITEM_TITLE_SELECTOR = "h2.list-item-content__title"
ITEM_DESCRIPTION_SELECTOR = ".list-item-content__description"
ITEM_CONTAINER_SELECTOR = ".list-item-content"
SECTION_TAG = "section"


def list_items(soup, wanted_list_titles):
    """[(list title, item title, [description lines]), ...] in page order, for the sections whose
    .list-section-title text is in wanted_list_titles. Returns (items, titles found on the page)."""
    items, titles_found = [], []
    for title_tag in soup.select(LIST_TITLE_SELECTOR):
        list_title = collapse_whitespace(title_tag.get_text())
        titles_found.append(list_title)
        if list_title not in wanted_list_titles:
            continue
        section = title_tag.find_parent(SECTION_TAG)
        for item_title_tag in section.select(ITEM_TITLE_SELECTOR):
            container = item_title_tag.find_parent(class_=ITEM_CONTAINER_SELECTOR.lstrip("."))
            description_tag = container.select_one(ITEM_DESCRIPTION_SELECTOR) if container else None
            description_lines = element_lines(description_tag) if description_tag else []
            items.append((list_title, collapse_whitespace(item_title_tag.get_text()), description_lines))
    return items, titles_found
