"""Découpage d'un document en morceaux (chunks) pour la recherche.

Règles :
- on ne mélange jamais deux sections : un morceau appartient à un seul intertitre ;
- une section trop longue est coupée en morceaux d'environ `max_words` mots,
  en respectant les paragraphes, avec `overlap_words` mots repris du morceau précédent
  pour ne pas perdre le contexte à la coupure ;
- chaque morceau commence par « titre de la page > intertitre », ce qui aide
  la recherche à savoir de quoi parle un passage isolé.
"""

from dataclasses import dataclass

from rag_be.ingest.extract import Document


@dataclass
class Chunk:
    chunk_id: str
    source_id: str
    url: str
    title: str
    section: str
    text: str
    langue: str = "fr"  # langue de la page : fr, nl ou en

    @property
    def n_words(self) -> int:
        return len(self.text.split())


def _split_paragraphs(paragraphs: list[str], max_words: int, overlap_words: int) -> list[str]:
    pieces: list[str] = []
    current: list[str] = []
    for para in paragraphs:
        words = para.split()
        # Un paragraphe plus long que la limite est coupé net en tranches.
        while len(words) > max_words:
            if current:
                pieces.append(" ".join(current))
                current = current[-overlap_words:] if overlap_words else []
            room = max_words - len(current)
            current += words[:room]
            words = words[room:]
            pieces.append(" ".join(current))
            current = current[-overlap_words:] if overlap_words else []
        if current and len(current) + len(words) > max_words:
            pieces.append(" ".join(current))
            current = current[-overlap_words:] if overlap_words else []
        current += words
    if current:
        pieces.append(" ".join(current))
    # Évite un dernier morceau qui ne contiendrait que le chevauchement.
    if len(pieces) > 1 and len(pieces[-1].split()) <= overlap_words:
        pieces.pop()
    return pieces


def chunk_document(
    doc: Document,
    source_id: str,
    url: str,
    max_words: int = 300,
    overlap_words: int = 50,
    langue: str = "fr",
) -> list[Chunk]:
    chunks = []
    for section in doc.sections:
        context = doc.title if section.heading == doc.title else f"{doc.title} > {section.heading}"
        # Pour un PDF, le lien ouvre directement la bonne page (#page=6).
        link = f"{url}#page={section.page}" if section.page else url
        for piece in _split_paragraphs(section.paragraphs, max_words, overlap_words):
            chunks.append(
                Chunk(
                    chunk_id=f"{source_id}-{len(chunks):03d}",
                    source_id=source_id,
                    url=link,
                    title=doc.title,
                    section=section.heading,
                    text=f"{context}\n{piece}",
                    langue=langue,
                )
            )
    return chunks
