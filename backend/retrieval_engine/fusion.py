"""Reciprocal Rank Fusion for vector and keyword retrieval."""

from retrieval_engine.models import RetrievalPassage


def rrf_fuse(
    vector_results: list[RetrievalPassage],
    keyword_results: list[RetrievalPassage],
    k: int = 60,
    top_k: int = 20,
) -> list[RetrievalPassage]:
    """Fuse ranked passage lists and return the highest-scoring unique passages."""
    passages: dict[str, RetrievalPassage] = {}
    vector_ranks: dict[str, int] = {}
    keyword_ranks: dict[str, int] = {}

    for rank, passage in enumerate(vector_results, start=1):
        chunk_id = str(passage.chunk_id)
        passages.setdefault(chunk_id, passage.model_copy(deep=True))
        vector_ranks.setdefault(chunk_id, rank)

    for rank, passage in enumerate(keyword_results, start=1):
        chunk_id = str(passage.chunk_id)
        if chunk_id not in passages:
            passages[chunk_id] = passage.model_copy(deep=True)
        keyword_ranks.setdefault(chunk_id, rank)

    fused: list[RetrievalPassage] = []
    for chunk_id, passage in passages.items():
        vector_rank = vector_ranks.get(chunk_id)
        keyword_rank = keyword_ranks.get(chunk_id)
        vector_score = next(
            (
                item.vector_score
                for item in vector_results
                if str(item.chunk_id) == chunk_id
            ),
            None,
        )
        keyword_score = next(
            (
                item.keyword_score
                for item in keyword_results
                if str(item.chunk_id) == chunk_id
            ),
            None,
        )
        rrf_score = 0.0
        if vector_rank is not None:
            rrf_score += 1.0 / (k + vector_rank)
        if keyword_rank is not None:
            rrf_score += 1.0 / (k + keyword_rank)

        passage.vector_score = vector_score
        passage.keyword_score = keyword_score
        passage.rrf_score = rrf_score
        fused.append(passage)

    fused.sort(
        key=lambda passage: (
            passage.rrf_score if passage.rrf_score is not None else 0.0,
            -next(
                (
                    rank
                    for chunk_id, rank in vector_ranks.items()
                    if str(passage.chunk_id) == chunk_id
                ),
                10**9,
            ),
        ),
        reverse=True,
    )
    return fused[:top_k]
