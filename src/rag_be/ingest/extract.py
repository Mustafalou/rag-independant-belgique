"""Extraction du texte utile d'une page HTML officielle.

On garde le titre (h1) et, pour chaque intertitre (h2, h3, h4), le texte qui le suit.
Le menu, l'en-tête et le pied de page sont ignorés.
"""

from dataclasses import dataclass, field

from bs4 import BeautifulSoup, NavigableString, Tag

BLOCKS = {"p", "li", "td", "th", "dt", "dd", "h2", "h3", "h4", "blockquote"}
HEADINGS = {"h2", "h3", "h4"}
SKIP_SECTIONS = {
    "sur cette page :",
    "sur cette page",
    "contacts",
    "informations supplémentaires",
    "plus d'informations",
    "related information",
    "informations connexes",
    # mêmes rubriques sur les pages en néerlandais
    "op deze pagina :",
    "op deze pagina",
    "contact",
    "contacten",
    "meer informatie",
    "gerelateerde informatie",
}
NOISE = ["script", "style", "nav", "aside", "form", "button", "noscript"]
# Aide interne du CMS de business.belgium.be, publiée par erreur dans la page
# (« [CUSTOM STYLING ADDED] Available styles: ... »). Ce n'est pas du contenu.
NOISE_CLASSES = ["bds-input__labelhelp"]


@dataclass
class Section:
    heading: str
    paragraphs: list[str] = field(default_factory=list)
    page: int | None = None  # numéro de page, pour les PDF

    @property
    def text(self) -> str:
        return "\n".join(self.paragraphs)


@dataclass
class Document:
    title: str
    sections: list[Section]


def _own_text(el: Tag) -> str:
    """Texte d'un bloc sans celui des blocs imbriqués (évite les doublons dans les listes)."""
    parts = []
    for s in el.descendants:
        if not isinstance(s, NavigableString):
            continue
        parent = s.parent
        while parent is not el and parent.name not in BLOCKS:
            parent = parent.parent
        if parent is el:
            parts.append(str(s))
    return " ".join(" ".join(parts).split())


def _cell(el: Tag) -> str:
    return " ".join(el.get_text(" ", strip=True).split())


def _table_rows(table: Tag) -> list[str]:
    """Une ligne de texte par ligne du tableau, chaque valeur avec son en-tête de colonne.

    Sans ça, un tableau devient « Isolé - 65,56 euros 65,56 euros 65,56 euros » et
    on ne sait plus quelle valeur correspond à quelle colonne.
    """
    rows = [tr.find_all(["th", "td"]) for tr in table.find_all("tr")]
    rows = [r for r in rows if r]
    if not rows:
        return []
    headers = [_cell(c) for c in rows[0]] if all(c.name == "th" for c in rows[0]) else []
    body = rows[1:] if headers else rows
    lines = []
    for row in body:
        parts = []
        for i, cell in enumerate(row):
            value = _cell(cell)
            header = headers[i] if i < len(headers) else ""
            if not value:
                continue
            if cell.name == "th" or not header:
                parts.append(value)  # étiquette de ligne, ex. « Isolé »
            else:
                parts.append(f"{header} : {value}")
        if parts:
            lines.append(" ; ".join(parts))
    return lines


def _flatten_tables(soup: BeautifulSoup, root: Tag) -> None:
    """Remplace chaque tableau par une liste à puces lisible."""
    for table in root.find_all("table"):
        ul = soup.new_tag("ul")
        for line in _table_rows(table):
            li = soup.new_tag("li")
            li.string = line
            ul.append(li)
        table.replace_with(ul)


def extract(html: str) -> Document:
    soup = BeautifulSoup(html, "html.parser")
    root = soup.find("main") or soup.body or soup
    for tag in root.find_all(NOISE):
        tag.decompose()
    for tag in root.find_all(class_=NOISE_CLASSES):
        tag.decompose()
    _flatten_tables(soup, root)

    h1 = root.find("h1")
    title = h1.get_text(" ", strip=True) if h1 else ""
    # Tout ce qui précède le h1 (menus latéraux, fil d'Ariane) est ignoré.
    # On reste dans <main> : le pied de page qui suit n'est pas du contenu.
    elements = h1.find_all_next(BLOCKS) if h1 else root.find_all(BLOCKS)
    elements = [el for el in elements if root in el.parents]

    sections = [Section(heading=title)]
    skip_level = None  # niveau de l'intertitre ignoré en cours (2 pour h2, etc.)
    for el in elements:
        text = _own_text(el)
        if not text:
            continue
        if el.name in HEADINGS:
            level = int(el.name[1])
            if skip_level is not None and level > skip_level:
                continue  # sous-titre d'une section ignorée
            skip_level = level if text.lower() in SKIP_SECTIONS else None
            if skip_level is None:
                sections.append(Section(heading=text))
            continue
        if skip_level is None:
            prefix = "- " if el.name == "li" else ""
            sections[-1].paragraphs.append(prefix + text)

    return Document(title=title, sections=[s for s in sections if s.paragraphs])
