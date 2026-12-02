"""Hybrid retrieval: keyword search (BM25) and semantic search combined with Reciprocal Rank Fusion.

RRF looks only at positions, not at scores, so the two methods do not need comparable scales:
    score(doc) = sum over the two rankings of 1 / (k + position), position starting at 1.
k = 60 is the usual value from the RRF literature; it is not tuned on our queries.
A document missing from one ranking (filtered out) just gets no contribution from it.

Same interface as SemanticIndex and BM25Index: search(query, top_k, where) -> [(doc, score)], best first.
The fused score only orders documents: it says nothing about how similar they are, so it cannot be used
for the relevance zone (that stays on the embedding score).
"""
RRF_K = 60


class HybridIndex:
    def __init__(self, keyword_index, semantic_index, k=RRF_K):
        self.keyword, self.semantic, self.k = keyword_index, semantic_index, k
        self.documents = semantic_index.documents
        self.model_key = f"hybrid-{semantic_index.model_key}"

    def search(self, query, top_k=5, where=None):
        n = len(self.documents)
        fused = {}
        for index in (self.keyword, self.semantic):
            for position, (doc, _) in enumerate(index.search(query, top_k=n, where=where), start=1):
                entry = fused.setdefault(doc["doc_id"], [doc, 0.0])
                entry[1] += 1 / (self.k + position)
        ranked = sorted(fused.values(), key=lambda pair: -pair[1])
        return [(doc, score) for doc, score in ranked[:top_k]]
