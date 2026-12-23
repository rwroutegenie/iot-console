"""Help pages: one Markdown source used by the desktop viewer and DOCS.md."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

HELP_DIR = Path(__file__).resolve().parent / "help"

DOCS_INTRO = (
    "# Device Web Console\n\n"
    "This document is generated from the help pages shipped with the app. "
    "Do not edit it by hand: edit `device_console/help/*.md` and run "
    "`python tools/build_docs.py`.\n"
)


@dataclass(frozen=True)
class HelpPage:
    slug: str
    title: str
    markdown: str


def load_pages(directory: Optional[Path] = None) -> List[HelpPage]:
    folder = directory or HELP_DIR
    pages: List[HelpPage] = []
    for file in sorted(folder.glob("*.md")):
        text = file.read_text(encoding="utf-8").replace("\r\n", "\n")
        title = file.stem
        for line in text.splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
                break
        slug = file.stem.split("-", 1)[-1]
        pages.append(HelpPage(slug=slug, title=title, markdown=text))
    return pages


def search(query: str, pages: Optional[List[HelpPage]] = None) -> List[HelpPage]:
    """Pages containing every search term, best matches first."""
    source = pages if pages is not None else load_pages()
    terms = [term for term in query.lower().split() if term]
    if not terms:
        return list(source)
    scored = []
    for page in source:
        haystack = page.markdown.lower()
        if not all(term in haystack for term in terms):
            continue
        score = sum(haystack.count(term) for term in terms)
        score += 20 * sum(1 for term in terms if term in page.title.lower())
        scored.append((score, page))
    scored.sort(key=lambda item: -item[0])
    return [page for _score, page in scored]


def build_docs(directory: Optional[Path] = None) -> str:
    parts = [DOCS_INTRO]
    for page in load_pages(directory):
        parts.append(page.markdown.strip() + "\n")
    return "\n".join(parts)
