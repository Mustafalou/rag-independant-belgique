from rag_be.ingest.chunking import chunk_document
from rag_be.ingest.pdf_extract import Line, _attach_amount, structure_lines, table_rows_to_document


def line(top, text, x0=128, size=9, bold=False, green=False, amount="", page=2):
    return Line(page, x0, top, text, size, bold, green, amount)


BAREME = [
    line(80, "Cotisations 2026", page=1, size=26, bold=True),  # sommaire, ignoré
    line(80, "1 Indépendant en activité principale", x0=85, size=14, bold=True, green=True),
    line(134, "A. Cotisations trimestrielles provisoires", x0=105, size=10, bold=True, green=True),
    line(309, "3. cotisation réduite pour primostarters (8", x0=112, green=True),
    line(320, "trimestres pour les artistes)", x0=130, green=True),
    line(337, "- revenu estimé n'excédant pas 8.972,07", amount="459,82"),
    line(348, "EUR", x0=142),
    line(359, "- 20,50 % sur la partie supérieure à 8.972,07 EUR"),
    line(381, "les primostarters bénéficient d'une réduction de 118,52 EUR pour leur premier"),
    line(392, "trimestre"),
    line(415, "4. cotisation majorée : sans demande", x0=112, green=True),
    line(440, "B. Cotisations définitives", x0=105, size=10, bold=True, green=True),
    line(460, "cotisation trimestrielle minimum", amount="890,42"),
]


def test_bareme_chemin_des_titres_et_montants_rattaches():
    doc = structure_lines(BAREME, "Cotisations 2026")
    first = doc.sections[0]
    assert first.heading == (
        "1 Indépendant en activité principale > A. Cotisations trimestrielles provisoires"
    )
    assert first.page == 2
    assert first.paragraphs[0] == (
        "3. cotisation réduite pour primostarters (8 trimestres pour les artistes)"
    )
    assert first.paragraphs[1] == "- revenu estimé n'excédant pas 8.972,07 EUR : 459,82 EUR"
    assert first.paragraphs[3].endswith("pour leur premier trimestre")
    # le point 4, trop court, rejoint le point 3
    assert first.paragraphs[-1] == "4. cotisation majorée : sans demande"
    assert doc.sections[1].heading.endswith("> B. Cotisations définitives")
    assert doc.sections[1].paragraphs == ["cotisation trimestrielle minimum : 890,42 EUR"]


def test_montant_rattache_a_la_ligne_la_plus_proche():
    lines = [line(375, "1. en début d'activité"), line(400, "2. après le début")]
    _attach_amount(lines, 372, "391,16")
    assert lines[0].amount == "391,16"
    _attach_amount(lines, 420, "ou 920,15**")  # seul sur sa ligne : complète la précédente
    assert lines[1].amount == "ou 920,15**"


def test_tableau_rubrique_sujet_et_suite_sur_la_page_suivante():
    rows = [
        (1, ["VOTRE SANTÉ", "", ""]),
        (1, ["Maladie ou\naccident", "Indemnité dès le\npremier jour", "Votre mutualité"]),
        (2, ["", "- suite de l'explication", ""]),
    ]
    doc = table_rows_to_document("Vos droits", rows)
    assert len(doc.sections) == 1
    section = doc.sections[0]
    assert section.heading == "VOTRE SANTÉ > Maladie ou accident"
    assert section.paragraphs == [
        "Indemnité dès le premier jour",
        "Contact : Votre mutualité",
        "- suite de l'explication",
    ]


def test_lien_pdf_vers_la_bonne_page():
    doc = structure_lines(BAREME, "Cotisations 2026")
    chunks = chunk_document(doc, "brochure", "https://example.be/b.pdf")
    assert chunks[0].url == "https://example.be/b.pdf#page=2"
    assert chunks[0].text.startswith("Cotisations 2026 > 1 Indépendant en activité principale")
