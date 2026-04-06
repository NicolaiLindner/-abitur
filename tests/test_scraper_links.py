import abitur_mathe.scraper as sc


def test_discover_pdf_links_mocked(monkeypatch):
    html = """
    <html><body>
    <a href="https://isb.example/fileadmin/x/Gymnasium/Leistungserhebungen/Abiturpruefung/Mathematik/2025/abiturpruefung_mathematik_2025_pruefungsteil_a.pdf">A</a>
    <a href="https://other.example/doc.pdf">skip</a>
    </body></html>
    """

    class R:
        text = html

        def raise_for_status(self):
            return None

    class Sess:
        headers = {}

        def get(self, url, timeout=60):
            return R()

    monkeypatch.setattr(sc, "_session", lambda: Sess())
    links = sc.discover_pdf_links("https://example.test/page")
    assert links
    assert any("2025" in x.url and "pruefungsteil_a" in x.url for x in links)
    assert all("Mathematik" in x.url for x in links)
