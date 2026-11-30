from math import log2


def score_user(ranked, truth, k=10):
    """사용자 한 명의 추천 순위와 후보 안의 정답으로 Top-K 지표를 계산한다."""
    truth = set(truth)
    top = ranked[:k]

    if k < 1 or len(top) != k or not truth:
        raise ValueError("후보가 K개 이상이고 정답이 있는 사용자를 입력하세요.")
    if len(set(top)) != k:
        raise ValueError("추천 목록에 중복 영상이 있습니다.")

    hits = [video in truth for video in top]
    n_hits = sum(hits)

    dcg = sum(hit / log2(rank + 1) for rank, hit in enumerate(hits, start=1))
    ideal_dcg = sum(1 / log2(rank + 1) for rank in range(1, min(k, len(truth)) + 1))

    return {
        "precision": n_hits / k,
        "recall": n_hits / len(truth),
        "hit": int(n_hits > 0),
        "ndcg": dcg / ideal_dcg,
    }


if __name__ == "__main__":
    result = score_user([10, 20, 30], {10, 30, 40, 50}, k=3)
    assert result["precision"] == 2 / 3
    assert result["recall"] == 2 / 4
    assert result["hit"] == 1
    assert round(result["ndcg"], 4) == 0.7039

    print("채점 테스트 통과")