"""Vector maths used for semantic search.

An *embedding* is a list of floats that represents the meaning of a text. Two
texts with a similar meaning get vectors pointing in a similar direction, which
we measure with the cosine of the angle between them:

    cos(a, b) = (a . b) / (|a| * |b|)      -> 1.0 same direction, 0.0 unrelated

This is a brute-force (exact) search written in plain Python on purpose: it is
easy to read and fast enough for a few thousand chunks. For bigger corpora,
move the search into PostgreSQL with pgvector (see docs/ARCHITECTURE.md).
"""

import heapq
import math


def norm(vector):
    """Euclidean length of ``vector``."""
    return math.sqrt(sum(value * value for value in vector))


def cosine_similarity(vec_a, vec_b, norm_a=None, norm_b=None):
    """Cosine similarity between two vectors of the same dimension.

    ``norm_a`` / ``norm_b`` can be passed when they are already known, to avoid
    computing the norm of the query vector once per candidate.

    :return: a float in [-1, 1]; 0.0 when one of the vectors is all zeros
    :raises ValueError: when the dimensions differ
    """
    if len(vec_a) != len(vec_b):
        raise ValueError(
            "Vectors have different dimensions (%d != %d)" % (len(vec_a), len(vec_b))
        )
    norm_a = norm(vec_a) if norm_a is None else norm_a
    norm_b = norm(vec_b) if norm_b is None else norm_b
    if not norm_a or not norm_b:
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    return dot / (norm_a * norm_b)


def top_k(query_vector, candidates, k=4, min_score=None):
    """Rank ``candidates`` by cosine similarity to ``query_vector``.

    :param list[float] query_vector: embedding of the question
    :param iterable candidates: ``(key, vector)`` pairs; ``key`` is anything
        that identifies the candidate (e.g. a chunk id)
    :param int k: number of results to return
    :param float min_score: drop results scoring below this threshold
    :return: ``[(key, score), ...]`` sorted by descending score
    """
    if k <= 0:
        return []
    query_norm = norm(query_vector)
    scored = []
    for key, vector in candidates:
        if not vector or len(vector) != len(query_vector):
            continue  # embedded with another model, or not embedded at all
        score = cosine_similarity(query_vector, vector, norm_a=query_norm)
        if min_score is not None and score < min_score:
            continue
        scored.append((key, score))
    return heapq.nlargest(k, scored, key=lambda item: item[1])
