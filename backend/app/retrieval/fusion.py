from collections import defaultdict
from collections.abc import Iterable


def reciprocal_rank_fusion(rankings: Iterable[Iterable[str]], k: int) -> dict[str, float]:
    scores: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, identifier in enumerate(dict.fromkeys(ranking), 1):
            scores[identifier] += 1 / (k + rank)
    return dict(scores)
