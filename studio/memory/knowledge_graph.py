"""Lightweight topic and vocabulary similarity helpers."""

from __future__ import annotations

import re
from collections import Counter
from typing import Iterable, List, Sequence, Tuple

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = {"a", "an", "and", "for", "in", "of", "on", "the", "to", "with"}


class KnowledgeGraph:
    """Provider-independent graph-like index based on normalized token overlap."""

    @staticmethod
    def normalize(text: str) -> str:
        return " ".join(KnowledgeGraph.tokens(text))

    @staticmethod
    def tokens(text: str) -> List[str]:
        return [
            token
            for token in _TOKEN_RE.findall(text.lower())
            if token not in _STOPWORDS
        ]

    @staticmethod
    def similarity(left: str, right: str) -> float:
        left_tokens = set(KnowledgeGraph.tokens(left))
        right_tokens = set(KnowledgeGraph.tokens(right))
        if not left_tokens or not right_tokens:
            return 0.0
        return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)

    @staticmethod
    def similar_topics(
        topic: str, candidates: Iterable[str], threshold: float = 0.2
    ) -> List[Tuple[str, float]]:
        scored = [
            (candidate, KnowledgeGraph.similarity(topic, candidate))
            for candidate in candidates
        ]
        return sorted(
            (item for item in scored if item[1] >= threshold),
            key=lambda item: item[1],
            reverse=True,
        )

    @staticmethod
    def repeated(items: Sequence[str]) -> List[str]:
        counts = Counter(
            KnowledgeGraph.normalize(item)
            for item in items
            if KnowledgeGraph.normalize(item)
        )
        return [item for item, count in counts.items() if count > 1]
