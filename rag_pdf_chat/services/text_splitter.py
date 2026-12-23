"""Recursive character text splitter.

RAG works on *chunks*, not whole documents: an embedding of a 50 page PDF is
too vague to match a precise question, and the whole text would not fit in the
LLM context window anyway.

The algorithm below is a small, dependency-free version of the "recursive
character splitter" popularised by LangChain:

1. Try to split on the "biggest" natural boundary first (blank lines =
   paragraphs), then fall back to lines, sentences, words and finally raw
   characters for pathological input.
2. Greedily merge the small pieces back together until ``chunk_size`` would be
   exceeded.
3. Start each new chunk with the tail (``chunk_overlap`` characters) of the
   previous one, so that a sentence cut at a boundary is still found intact in
   at least one chunk.
"""

import re

DEFAULT_SEPARATORS = ("\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " ", "")


def normalize_whitespace(text):
    """Collapse the noisy whitespace PDF extraction typically produces."""
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split_keep_separator(text, separator):
    """Split ``text`` on ``separator`` but keep the separator at the end of
    each piece, so that joining the pieces gives back the original text."""
    if separator == "":
        return list(text)
    parts = text.split(separator)
    pieces = [part + separator for part in parts[:-1]]
    pieces.append(parts[-1])
    return [piece for piece in pieces if piece]


def _recursive_pieces(text, chunk_size, separators):
    """Return pieces of ``text`` that are each at most ``chunk_size`` long."""
    if len(text) <= chunk_size:
        return [text]
    separator = separators[-1]
    remaining = ()
    for index, candidate in enumerate(separators):
        if candidate == "" or candidate in text:
            separator = candidate
            remaining = separators[index + 1:]
            break

    pieces = []
    for piece in _split_keep_separator(text, separator):
        if len(piece) <= chunk_size:
            pieces.append(piece)
        elif remaining:
            pieces.extend(_recursive_pieces(piece, chunk_size, remaining))
        else:
            # No separator left: hard cut.
            pieces.extend(piece[i:i + chunk_size] for i in range(0, len(piece), chunk_size))
    return pieces


def _overlap_tail(text, chunk_overlap):
    """Return the last ``chunk_overlap`` characters of ``text``, moved forward
    to the next word boundary so the overlap does not start mid-word."""
    if chunk_overlap <= 0 or not text:
        return ""
    tail = text[-chunk_overlap:]
    if len(text) > chunk_overlap and not text[-chunk_overlap - 1].isspace():
        space = tail.find(" ")
        if space != -1:
            tail = tail[space + 1:]
    return tail


def split_text(text, chunk_size=1000, chunk_overlap=150, separators=DEFAULT_SEPARATORS):
    """Split ``text`` into chunks of at most ``chunk_size`` characters.

    :param str text: the text to split
    :param int chunk_size: maximum length of a chunk (in characters)
    :param int chunk_overlap: number of characters repeated between two
        consecutive chunks; must be smaller than ``chunk_size``
    :param tuple separators: boundaries to try, from the coarsest to the finest
    :return: list of non-empty, stripped chunks
    :rtype: list[str]
    """
    if chunk_size <= 0:
        raise ValueError("chunk_size must be a positive integer")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be >= 0 and smaller than chunk_size")

    text = normalize_whitespace(text)
    if not text:
        return []

    chunks = []
    current = ""
    for piece in _recursive_pieces(text, chunk_size, tuple(separators)):
        if len(current) + len(piece) <= chunk_size:
            current += piece
            continue
        if current.strip():
            chunks.append(current.strip())
        overlap = _overlap_tail(current, chunk_overlap)
        # Only keep the overlap if the new piece still fits next to it.
        current = overlap + piece if len(overlap) + len(piece) <= chunk_size else piece
    if current.strip():
        chunks.append(current.strip())
    return chunks
