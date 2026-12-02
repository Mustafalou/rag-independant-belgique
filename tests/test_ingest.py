from itertools import pairwise

from rag_be.ingest.chunking import chunk_document
from rag_be.ingest.extract import Document, Section, extract

HTML = """
<html><body>
<nav><ul><li>Menu principal</li></ul></nav>
<main>
  <ul class="menu"><li>Lien de menu avant le titre</li></ul>
  <h1>Cotisations</h1>
  <p>Introduction sur les cotisations.</p>
  <h2>Sur cette page :</h2>
  <ul><li>Taux</li></ul>
  <h2>Taux</h2>
  <ul><li>20,50 % jusqu'au premier plafond<ul><li>détail imbriqué</li></ul></li></ul>
  <h2>Contacts</h2>
  <h3>Service juridique</h3>
  <p>Tel: 02 000 00 00</p>
</main>
<footer><h2>Thèmes</h2><ul><li>Lien du pied de page</li></ul></footer>
</body></html>
"""


def test_extract_garde_le_contenu_et_ignore_le_menu():
    doc = extract(HTML)
    assert doc.title == "Cotisations"
    assert [s.heading for s in doc.sections] == ["Cotisations", "Taux"]
    texte = "\n".join(s.text for s in doc.sections)
    assert "Menu" not in texte and "menu" not in texte
    assert "Tel:" not in texte
    assert "pied de page" not in texte


def test_extract_ne_duplique_pas_les_listes_imbriquees():
    doc = extract(HTML)
    taux = doc.sections[1].paragraphs
    assert taux == ["- 20,50 % jusqu'au premier plafond", "- détail imbriqué"]


def test_extract_ignore_l_aide_du_cms():
    html = """<main><h1>Entreprise individuelle</h1><p>Texte utile.</p>
    <p class="bds-input__labelhelp">[CUSTOM STYLING ADDED]</p>
    <ul class="bds-input__labelhelp"><li>.buttonstyle for links</li></ul></main>"""
    texte = "\n".join(s.text for s in extract(html).sections)
    assert texte == "Texte utile."


def test_extract_garde_les_en_tetes_des_tableaux():
    html = """<main><h1>Montants</h1><table>
    <thead><tr><th> </th><th>Première année</th><th>Après un an</th></tr></thead>
    <tbody><tr><th>Isolé</th><td>65,56 euros</td><td>65,56 euros</td></tr>
    <tr><th>Cohabitant</th><td>50,28 euros</td><td>56,21 euros</td></tr></tbody>
    </table></main>"""
    assert extract(html).sections[0].paragraphs == [
        "- Isolé ; Première année : 65,56 euros ; Après un an : 65,56 euros",
        "- Cohabitant ; Première année : 50,28 euros ; Après un an : 56,21 euros",
    ]


def test_chunk_respecte_la_taille_et_le_chevauchement():
    paragraphs = [" ".join(f"mot{i}" for i in range(start, start + 100)) for start in (0, 100, 200)]
    doc = Document(title="Page", sections=[Section(heading="Partie", paragraphs=paragraphs)])
    chunks = chunk_document(doc, "src", "https://exemple.be", max_words=150, overlap_words=20)

    assert all(c.text.startswith("Page > Partie\n") for c in chunks)
    corps = [c.text.split("\n", 1)[1].split() for c in chunks]
    assert all(len(mots) <= 150 for mots in corps)
    # Le début de chaque morceau reprend la fin du précédent.
    for avant, apres in pairwise(corps):
        assert apres[:20] == avant[-20:]
    # Aucun mot du texte d'origine n'est perdu.
    vus = {m for mots in corps for m in mots}
    assert {f"mot{i}" for i in range(300)} <= vus


def test_extract_ignore_les_rubriques_neerlandaises():
    html = """<main><h1>Bijdragen</h1><p>Inleiding.</p>
    <h2>Op deze pagina :</h2><ul><li>Tarief</li></ul>
    <h2>Tarief</h2><p>20,50 %</p>
    <h2>Meer informatie</h2><p>Link</p></main>"""
    doc = extract(html)
    assert [s.heading for s in doc.sections] == ["Bijdragen", "Tarief"]


def test_chunk_garde_la_langue_de_la_page():
    doc = Document(title="Bijdragen", sections=[Section("Bijdragen", ["Tekst."])])
    chunks = chunk_document(doc, "x-nl", "https://example.be/nl", langue="nl")
    assert chunks[0].langue == "nl"
