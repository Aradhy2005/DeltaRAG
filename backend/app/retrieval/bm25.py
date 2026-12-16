from collections import Counter, defaultdict
from collections.abc import Mapping
from math import log1p

from app.retrieval.tokenizer import tokenize


class BM25Index:
    def __init__(self, documents: Mapping[str, str]) -> None:
        self.lengths: dict[str, int] = {}
        self.postings: dict[str, list[tuple[str, int]]] = defaultdict(list)
        for identifier, text in documents.items():
            tokens = tokenize(text)
            self.lengths[identifier] = len(tokens)
            for term, frequency in Counter(tokens).items():
                self.postings[term].append((identifier, frequency))
        self.average_length = sum(self.lengths.values()) / len(documents) if documents else 0

    def search(self, query: str, *, k1: float, b: float) -> dict[str, float]:
        scores: dict[str, float] = defaultdict(float)
        for term in dict.fromkeys(tokenize(query)):
            postings = self.postings.get(term, ())
            if not postings:
                continue
            df = len(postings)
            idf = log1p((len(self.lengths) - df + 0.5) / (df + 0.5))
            for identifier, tf in postings:
                length = self.lengths[identifier] / self.average_length
                scores[identifier] += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * length))
        return dict(scores)
