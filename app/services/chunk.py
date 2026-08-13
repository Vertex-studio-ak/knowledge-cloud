"""Token-aware chunking with paragraph-boundary preference.

Why not a naive fixed character window: cutting mid-sentence produces fragments
that embed poorly and read badly when handed to an agent. We pack whole
paragraphs (splitting oversized ones on sentence boundaries) up to a token
budget, then carry an overlap so a fact spanning a boundary stays retrievable.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import re

from ..config import CHUNK_MIN_TOKENS, CHUNK_OVERLAP_TOKENS, CHUNK_TARGET_TOKENS
from .embed import count_tokens

_SENTENCE_RE = re.compile(r"(?<=[.!?…])\s+|(?<=[.!?…])$")


def _split_paragraphs(text: str) -> List[str]:
    parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    return parts or ([text.strip()] if text.strip() else [])


def _split_sentences(paragraph: str) -> List[str]:
    sentences = [s.strip() for s in _SENTENCE_RE.split(paragraph) if s and s.strip()]
    return sentences or [paragraph]


def _hard_split(unit: str, budget: int) -> List[str]:
    """Last resort for a single unit exceeding the budget (e.g. a wall of text
    with no punctuation): split on words by measured token count."""
    words = unit.split()
    out, current = [], []
    for word in words:
        current.append(word)
        if count_tokens(" ".join(current)) >= budget:
            out.append(" ".join(current))
            current = []
    if current:
        out.append(" ".join(current))
    return out or [unit]


def chunk_text(
    text: str,
    target_tokens: int = CHUNK_TARGET_TOKENS,
    overlap_tokens: int = CHUNK_OVERLAP_TOKENS,
) -> List[dict]:
    """Return [{'text': str, 'token_count': int, 'ordinal': int}, ...]."""
    text = (text or "").strip()
    if not text:
        return []

    # Build units that each fit inside the budget.
    units: List[str] = []
    for paragraph in _split_paragraphs(text):
        if count_tokens(paragraph) <= target_tokens:
            units.append(paragraph)
            continue
        for sentence in _split_sentences(paragraph):
            if count_tokens(sentence) <= target_tokens:
                units.append(sentence)
            else:
                units.extend(_hard_split(sentence, target_tokens))

    # Greedily pack units into chunks.
    chunks: List[dict] = []
    current: List[str] = []
    current_tokens = 0

    def flush():
        nonlocal current, current_tokens
        if not current:
            return
        body = "\n\n".join(current).strip()
        if body:
            chunks.append({
                "text": body,
                "token_count": count_tokens(body),
                "ordinal": len(chunks),
            })
        current, current_tokens = [], 0

    for unit in units:
        unit_tokens = count_tokens(unit)
        # Flush when adding this unit would overflow the budget, OR when the
        # current chunk is already substantial enough to stand alone. The second
        # condition keeps distinct paragraphs in separate chunks, which is what
        # makes retrieval precise on fact-dense reference material.
        overflow = current_tokens + unit_tokens > target_tokens
        standalone = current_tokens >= CHUNK_MIN_TOKENS
        if current and (overflow or standalone):
            # Overlap exists to protect a fact split across a *forced* boundary.
            # When we split at a natural paragraph boundary instead, copying the
            # previous paragraph forward would put two topics in one chunk and
            # blur its embedding - so we only carry overlap on real overflow.
            tail = current[-1] if (overflow and not standalone and overlap_tokens > 0) else None
            flush()
            if tail and count_tokens(tail) <= overlap_tokens:
                current, current_tokens = [tail], count_tokens(tail)
        current.append(unit)
        current_tokens += unit_tokens

    flush()
    return chunks
