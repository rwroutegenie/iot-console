from device_console import helpdocs


def test_pages_present():
    titles = [page.title for page in helpdocs.load_pages()]
    assert len(titles) >= 7


def test_search():
    pages = helpdocs.load_pages()
    assert helpdocs.search("", pages) == pages
    hits = helpdocs.search("firewall", pages)
    assert hits
    assert helpdocs.search("zzzz-not-there", pages) == []
