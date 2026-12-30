"""Small hybrid search over the curated notes."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from importlib import resources
from typing import Final

import httpx
import numpy as np
import structlog
import yaml

log = structlog.get_logger(__name__)

Embedder = Callable[[Sequence[str]], list[list[float]]]

K1: Final = 1.5
B: Final = 0.75
FUSION: Final = 20
STOP_WORDS: Final = """
a an and are as at be by can do does for from how i in is it its me my of on or should that the
this to was we what when which why will with you
"""
STOP: Final = frozenset(STOP_WORDS.split())


@dataclass(frozen=True, slots=True)
class Note:
    """One citable note of the knowledge base."""

    id: str
    title: str
    source: str
    text: str


def load_notes() -> list[Note]:
    """Load the notes shipped with the package."""
    path = resources.files("bearingsense.copilot") / "knowledge" / "bearings.yaml"
    return [
        Note(item["id"], item["title"], item["source"], " ".join(item["text"].split()))
        for item in yaml.safe_load(path.read_text(encoding="utf-8"))
    ]


def tokenize(text: str) -> list[str]:
    """Lowercase words without stop words, with a light plural rule."""
    words = re.findall(r"[a-z]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if w not in STOP]  # noqa: PLR2004 - short words keep their s


class NoteIndex:
    """BM25 ranking, fused with embeddings when an embedder is available."""

    def __init__(self, notes: Sequence[Note], embedder: Embedder | None = None) -> None:
        """Index the notes."""
        self.notes = list(notes)
        self.embedder = embedder
        self._documents = [Counter(tokenize(f"{n.title} {n.title} {n.text}")) for n in self.notes]
        self._lengths = [sum(document.values()) for document in self._documents]
        self._mean = sum(self._lengths) / len(self._lengths)
        self._frequency = Counter(word for document in self._documents for word in document)
        self._vectors = (
            self._unit(embedder([f"{n.title}. {n.text}" for n in self.notes])) if embedder else None
        )

    @staticmethod
    def _unit(vectors: list[list[float]]) -> np.ndarray[tuple[int, ...], np.dtype[np.float64]]:
        array = np.asarray(vectors, dtype=np.float64)
        result: np.ndarray[tuple[int, ...], np.dtype[np.float64]] = array / np.linalg.norm(
            array, axis=1, keepdims=True
        )
        return result

    def _lexical(self, query: str) -> list[float]:
        words, total = tokenize(query), len(self.notes)
        scores = []
        for document, length in zip(self._documents, self._lengths, strict=True):
            score = 0.0
            for word in words:
                count = document[word]
                if count:
                    seen = self._frequency[word]
                    rarity = math.log(1 + (total - seen + 0.5) / (seen + 0.5))
                    norm = count + K1 * (1 - B + B * length / self._mean)
                    score += rarity * count * (K1 + 1) / norm
            scores.append(score)
        return scores

    def search(self, query: str, limit: int = 3) -> list[Note]:
        """Return the best notes for a question."""
        rankings = [self._lexical(query)]
        if self.embedder and self._vectors is not None:
            try:
                vector = self._unit(self.embedder([query]))[0]
                rankings.append((self._vectors @ vector).tolist())
            except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
                log.warning("embeddings_unavailable", error=type(error).__name__)
        fused = np.zeros(len(self.notes))
        for scores in rankings:
            for rank, position in enumerate(np.argsort(-np.asarray(scores), kind="stable")):
                if scores[position] > 0:
                    fused[position] += 1 / (FUSION + rank)
        best = np.argsort(-fused, kind="stable")[:limit]
        return [self.notes[position] for position in best if fused[position] > 0]
