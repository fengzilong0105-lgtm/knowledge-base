from __future__ import annotations

import re


def tokenize_query(query: str) -> list[str]:
    tokens = re.findall(r"[\w\u4e00-\u9fff]+", query.lower())
    deduped: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        if len(token) < 2 or token in seen:
            continue
        seen.add(token)
        deduped.append(token)
    return deduped


def score_keyword(query: str, text: str) -> float:
    tokens = tokenize_query(query)
    if not tokens:
        return 0.0

    lower_text = text.lower()
    hits = sum(1 for token in tokens if token in lower_text)
    phrase_bonus = 0.35 if query.strip().lower() in lower_text else 0.0
    return min(1.0, (hits / len(tokens)) + phrase_bonus)


def reciprocal_rank_fusion(
    *ranked_id_lists: list[int],
    k: int = 60,
) -> list[tuple[int, float]]:
    scores: dict[int, float] = {}
    for ranked_ids in ranked_id_lists:
        for rank, item_id in enumerate(ranked_ids, start=1):
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: item[1], reverse=True)
