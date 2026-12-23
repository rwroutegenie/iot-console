from pathlib import Path

from device_console import helpdocs

ROOT = Path(__file__).resolve().parents[1]


def test_pages_present():
    titles = [page.title for page in helpdocs.load_pages()]
    assert len(titles) >= 9
    assert any("proxy" in title.lower() for title in titles)


def test_search():
    pages = helpdocs.load_pages()
    assert helpdocs.search("", pages) == pages
    hits = helpdocs.search("mixed content", pages)
    assert hits
    assert helpdocs.search("zzzz-not-there", pages) == []


def test_docs_md_matches_help_pages():
    docs = (ROOT / "device-console" / "DOCS.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert docs == helpdocs.build_docs(), "run: python tools/build_docs.py"


def test_version_matches_addon_config():
    from device_console import __version__

    config = (ROOT / "device-console" / "config.yaml").read_text(encoding="utf-8")
    assert 'version: "{}"'.format(__version__) in config
