"""Extraction du texte utile d'un document PDF officiel.

Un PDF n'a pas de balises h1/h2 comme une page web : il n'a que du texte placé sur la page,
avec une police, une taille et une couleur. On retrouve la structure avec ces indices.

Deux sortes de documents :
- les barèmes (brochure INASTI « Cotisations 2026 ») : des titres de couleur sur plusieurs
  niveaux, et une colonne de montants à droite. Chaque montant est rattaché à la ligne de
  texte à la même hauteur, sinon « 459,82 » ne veut plus rien dire ;
- les tableaux (fiche SPF « Vos droits en tant qu'indépendant ») : une ligne du tableau
  devient une section « Rubrique > Sujet », avec l'explication et le contact.

pdfplumber n'est importé que dans les fonctions qui lisent un fichier : les fonctions de
structure travaillent sur des lignes déjà lues, ce qui permet de les tester sans PDF.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from rag_be.ingest.extract import Document, Section

AMOUNT_X = 455  # début de la colonne des montants (en points, page A4 = 595 de large)
FOOTER_TOP = 790  # pied de page (adresse de l'INASTI, numéro de page)
LINE_GAP = 12.5  # écart vertical maximum entre deux lignes d'un même paragraphe
# Un mot de la colonne de droite est un montant s'il ressemble à « 613,43* », « 0 » ou
# « ou » (« 613,43* ou 920,15** »). Un nombre sans virgule (« 11 décembre ») n'en est pas un.
AMOUNT_WORD = re.compile(r"^(ou|of|0|[\d.]+,\d+\**)$")


@dataclass
class Line:
    page: int
    x0: float
    top: float
    text: str
    size: float = 9
    bold: bool = False
    green: bool = False
    amount: str = ""


def _is_green(color) -> bool:
    return isinstance(color, (tuple, list)) and len(color) == 3 and color[1] > 0.4


def read_lines(path: Path) -> list[Line]:
    """Lit les lignes d'un barème. Les mots de la colonne de droite deviennent des montants."""
    import pdfplumber

    lines: list[Line] = []
    with pdfplumber.open(path) as pdf:
        for page_no, page in enumerate(pdf.pages, start=1):
            words = page.extract_words(extra_attrs=["fontname", "size", "non_stroking_color"])
            texts, amounts = [], []
            for w in words:
                if w["top"] > FOOTER_TOP:
                    continue
                is_amount = w["x0"] >= AMOUNT_X and AMOUNT_WORD.match(w["text"])
                (amounts if is_amount else texts).append(w)
            page_lines = _group_words(texts, page_no)
            for top, value in _group_amounts(amounts):
                _attach_amount(page_lines, top, value)
            lines += page_lines
    return lines


def _group_words(words: list[dict], page_no: int) -> list[Line]:
    rows: list[list[dict]] = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if rows and abs(rows[-1][0]["top"] - w["top"]) < 3:
            rows[-1].append(w)
        else:
            rows.append([w])
    lines = []
    for row in rows:
        row.sort(key=lambda w: w["x0"])
        first = row[0]
        lines.append(
            Line(
                page=page_no,
                x0=first["x0"],
                top=first["top"],
                text=" ".join(w["text"] for w in row),
                size=first["size"],
                bold="Bold" in first["fontname"],
                green=_is_green(first["non_stroking_color"]),
            )
        )
    return lines


def _group_amounts(words: list[dict]) -> list[tuple[float, str]]:
    groups: list[tuple[float, str]] = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if groups and abs(groups[-1][0] - w["top"]) < 3:
            groups[-1] = (groups[-1][0], f"{groups[-1][1]} {w['text']}")
        else:
            groups.append((w["top"], w["text"]))
    return [(top, text) for top, text in groups if text != "EURO"]


def _attach_amount(lines: list[Line], top: float, value: str) -> None:
    """Rattache un montant à la ligne de texte la plus proche en hauteur.

    « ou 920,15** » seul sur sa ligne complète le montant de la ligne précédente.
    """
    if not lines:
        return
    nearest = min(lines, key=lambda line: abs(line.top - top))
    if abs(nearest.top - top) > 8:
        above = [line for line in lines if line.top < top]
        if not above:
            return
        nearest = above[-1]
    nearest.amount = f"{nearest.amount} {value}".strip()


def _level(line: Line) -> str:
    """Niveau d'une ligne : chapitre, paragraphe (§), sous-titre, lettre, numéro ou texte."""
    text = line.text
    if line.size >= 13:
        return "paragraphe" if text.startswith("§") or not line.bold else "chapitre"
    if line.bold and line.size >= 11:
        return "sous-titre"  # « 1. Règle générale », « 2. Opt-out »
    if line.bold and line.green and re.match(r"^[A-Z]\.", text):
        return "lettre"  # « A. Cotisations trimestrielles provisoires »
    if line.green and re.match(r"^\d+\.", text):
        return "numero"  # « 3. cotisation réduite pour primostarters ... »
    if line.green and not text.startswith("-"):
        return "suite"  # deuxième ligne d'un titre vert
    return "texte"


LEVELS = ["chapitre", "paragraphe", "sous-titre", "lettre"]


def structure_lines(lines: list[Line], title: str) -> Document:
    """Transforme les lignes d'un barème en sections.

    Le titre d'une section est le chemin complet (« 1 Indépendant en activité principale >
    A. Cotisations trimestrielles provisoires »). Chaque point numéroté commence une
    nouvelle section : son texte est le premier paragraphe, suivi de ses lignes.
    """
    path: dict[str, str] = {}
    sections: list[Section] = []
    paragraphs: list[dict] = []  # paragraphes de la section en cours
    last: Line | None = None
    last_level = ""

    def new_section(page: int) -> None:
        heading = " > ".join(path[k] for k in LEVELS if path.get(k))
        sections.append(Section(heading=heading, page=page))
        paragraphs.clear()

    def flush() -> None:
        if sections:
            sections[-1].paragraphs = [_render(p) for p in paragraphs]

    for line in lines:
        if line.text in {"EURO"} or line.page == 1:
            continue  # page 1 = sommaire
        level = _level(line)
        if level in LEVELS:
            if last_level == level and last and line.top - last.top < 25:
                path[level] += " " + line.text  # titre sur deux lignes
            else:
                flush()
                path[level] = line.text
                for lower in LEVELS[LEVELS.index(level) + 1 :]:
                    path.pop(lower, None)
                new_section(line.page)
        elif level == "numero":
            flush()
            new_section(line.page)
            paragraphs.append(_paragraph(line))
        elif level == "suite" and last_level in {"numero", "suite"}:
            paragraphs[-1]["text"] += " " + line.text
            paragraphs[-1]["amount"] = paragraphs[-1]["amount"] or line.amount
            paragraphs[-1]["last"] = line
        else:
            if not sections:
                new_section(line.page)
            prev = paragraphs[-1] if paragraphs else None
            # Une ligne continue le paragraphe précédent si elle suit de près, n'est pas une
            # puce, et (si le paragraphe a déjà son montant) est plus en retrait que lui.
            continues = (
                prev is not None
                and not line.text.startswith("-")
                and prev["last"].page == line.page
                and 0 < line.top - prev["last"].top <= LINE_GAP
                and (not prev["amount"] or line.x0 > prev["x0"] + 5)
            )
            if continues:
                prev["text"] += " " + line.text
                prev["amount"] = " ".join(x for x in [prev["amount"], line.amount] if x)
                prev["last"] = line
            else:
                paragraphs.append(_paragraph(line))
        if level in LEVELS or level == "numero":
            last_level = level
        elif level == "suite" and last_level in {"numero", "suite"}:
            last_level = "suite"
        else:
            last_level = "texte"
        last = line
    flush()
    return Document(title=title, sections=_merge_small([s for s in sections if s.paragraphs]))


def _merge_small(sections: list[Section], min_words: int = 12) -> list[Section]:
    """Un point très court (« 4. cotisation majorée : sans demande ») rejoint le point
    précédent de la même partie, pour ne pas créer de morceaux presque vides."""
    merged: list[Section] = []
    for section in sections:
        words = sum(len(p.split()) for p in section.paragraphs)
        if merged and words < min_words and merged[-1].heading == section.heading:
            merged[-1].paragraphs += section.paragraphs
        else:
            merged.append(section)
    return merged


def _paragraph(line: Line) -> dict:
    return {"text": line.text, "amount": line.amount, "last": line, "x0": line.x0}


def _render(paragraph: dict) -> str:
    text = paragraph["text"]
    amount = paragraph["amount"]
    if not amount:
        return text
    return f"{text.rstrip(' :')} : {amount} EUR"


def table_rows_to_document(title: str, rows: list[tuple[int, list[str]]]) -> Document:
    """Une ligne de tableau (rubrique, sujet, explication, contact) devient une section.

    - une ligne avec seulement la première case remplie est une rubrique (« VOTRE FAMILLE ») ;
    - une ligne sans sujet continue la ligne précédente (tableau coupé entre deux pages).
    """
    sections: list[Section] = []
    rubrique = ""
    for page, cells in rows:
        cells = [(c or "").strip() for c in cells] + ["", "", ""]
        subject, text, contact = cells[0], cells[1], cells[2]
        if subject and not text and not contact:
            rubrique = _one_line(subject)
            continue
        if not subject and sections:
            section = sections[-1]
        else:
            heading = " > ".join(x for x in [rubrique, _one_line(subject)] if x)
            section = Section(heading=heading, page=page)
            sections.append(section)
        section.paragraphs += _cell_paragraphs(text)
        if contact:
            section.paragraphs.append("Contact : " + _contact(contact))
    return Document(title=title, sections=[s for s in sections if s.paragraphs])


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _cell_paragraphs(text: str) -> list[str]:
    """Les retours à la ligne d'une case sont des coupures, sauf avant une puce."""
    parts = re.split(r"\n(?=\s*[•\-])", text)
    return [_one_line(p) for p in parts if p.strip()]


def _contact(text: str) -> str:
    blocks = re.split(r"\n\s*\n", text)
    return " ; ".join(", ".join(x.strip() for x in b.splitlines() if x.strip()) for b in blocks)


def read_table_document(path: Path) -> Document:
    import pdfplumber

    rows: list[tuple[int, list[str]]] = []
    with pdfplumber.open(path) as pdf:
        first = pdf.pages[0]
        table_top = first.find_tables()[0].bbox[1]
        intro = first.crop((0, 0, first.width, table_top)).extract_text() or ""
        intro_lines = [line.strip() for line in intro.splitlines() if line.strip()]
        # « VOS DROITS ... - À conserver! » : on retire la mention finale « - ...! ».
        first_line = re.sub(r"\s+[-–]\s+[^-–]{0,25}!$", "", intro_lines[0]) if intro_lines else ""
        title = " - ".join([first_line, *intro_lines[1:2]]) if first_line else path.stem
        for page_no, page in enumerate(pdf.pages, start=1):
            for table in page.extract_tables():
                rows += [(page_no, row) for row in table]
    return table_rows_to_document(title, rows)


def read_title(path: Path) -> str:
    """Le titre d'un barème : le plus grand texte de la première page, avec sa date."""
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        words = pdf.pages[0].extract_words(extra_attrs=["size"])
    biggest = max(w["size"] for w in words)
    return " ".join(w["text"] for w in words if w["size"] == biggest)


def extract_pdf(path: Path) -> Document:
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        has_table = bool(pdf.pages[0].find_tables())
    if has_table:
        return read_table_document(path)
    return structure_lines(read_lines(path), read_title(path))
