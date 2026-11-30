import json
from collections import defaultdict
from itertools import groupby
from heapq import nsmallest
from math import sqrt, fsum
from metrics import score_user
from pathlib import Path

from cbf import positive_history, read_rows

import csv
from statistics import mean
from baselines import video_lengths



# Train에서 최초 시청의 watch_ratio 기준을 넘은 사용자를 영상별로 모은다.
def build_item_users(path, threshold):
    item_users = defaultdict(set)
    for user, rows in groupby(read_rows(path), key=lambda row: int(row["user_id"])):
        for video in positive_history(rows, threshold):
            item_users[video].add(user)
    return item_users


# 두 영상의 코사인 유사도를 구하고, 공통 사용자가 적을수록 점수를 낮춘다.
def item_similarity(users_a, users_b, shrink):
    common = len(users_a & users_b)
    if common == 0:
        return 0.0

    cosine = common / sqrt(len(users_a) * len(users_b))
    return cosine * common / (common + shrink)

# 후보 영상과 유사한 Train 영상을 최대 limit개 고른다.
def item_neighbors(candidate, item_users, shrink, limit):
    users_a = item_users[candidate]
    similarities = []

    for video, users_b in item_users.items():
        if video == candidate:
            continue
        weight = item_similarity(users_a, users_b, shrink)
        if weight > 0:
            similarities.append((video, weight))

    return nsmallest(limit, similarities, key=lambda pair: (-pair[1], pair[0]))

def rank_item_cf(history, candidates, neighbors, k):
    """사용자가 오래 본 영상과 비슷한 후보를 점수순으로 최대 k개 반환한다."""
    scores = {}
    for video in candidates:
        scores[video] = fsum(
            weight for other, weight in neighbors[video] if other in history
        )

    return sorted(scores, key=lambda video: (-scores[video], video))[:k]



if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    item_users = build_item_users(root / "work/big_events.csv", config["threshold"])

    k = config["k"]
    threshold = config["threshold"]
    limit = config["grid"]["ItemCF"][0]  # 이번 실험은 이웃 30개
    case_file = root / "runs" / f"popularity_gt{threshold:g}_validation" / "cases.csv"

    # 1. 세 방법이 공유할 사용자별 후보와 정답을 읽는다.
    cases = defaultdict(dict)
    for row in read_rows(case_file):
        user, video = int(row["user_id"]), int(row["video_id"])
        cases[user][video] = row["is_positive"] == "1"

    # 2. 여러 사용자에게 등장하는 후보라도 이웃은 한 번만 계산한다.
    candidates = {v for labels in cases.values() for v in labels}
    neighbors = {
        v: item_neighbors(v, item_users, config["shrink"], limit)
        for v in candidates
    }
    lengths = video_lengths(root / "work/big_events.csv")

    # 3. 사용자마다 같은 후보에서 세 방법의 Top-K를 뽑고 채점한다.
    results = {"Popularity": {}, "Shortest": {}, "ItemCF": {}}
    for user, labels in cases.items():
        history = {v for v, users in item_users.items() if user in users}
       

        top = {
            "Popularity": sorted(labels, key=lambda v: (-len(item_users[v]), v))[:k],
            "Shortest": sorted(labels, key=lambda v: (lengths[v], v))[:k],
            "ItemCF": rank_item_cf(history, labels.keys(), neighbors,k),
        }
        
        truth = {v for v, positive in labels.items() if positive}
        for method, ranked in top.items():
            results[method][user] = score_user(ranked, truth, k)

    # 4. 사용자별 지표의 평균을 세 줄짜리 비교표로 저장한다.
    output = root / "reports" / f"itemcf_neighbors{limit}_gt{threshold:g}_validation_at{k}.csv"
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["method", "users", "k", "precision", "recall", "hit_rate", "ndcg"])
        for method, by_user in results.items():
            averages = [
                mean(r[m] for r in by_user.values())
                for m in ("precision", "recall", "hit", "ndcg")
            ]
            writer.writerow([method, len(by_user), k, *averages])

    # 5. 사용자별로 Item-CF가 각 기준선보다 더 많이 맞혔는지 센다.
    for baseline in ("Popularity", "Shortest"):
        win = tie = 0
        for user, result in results["ItemCF"].items():
            previous = results[baseline][user]["precision"]
            win += result["precision"] > previous
            tie += result["precision"] == previous
        print(f"ItemCF vs {baseline}: {win}승 {tie}무 {len(cases) - win - tie}패")

    print("결과 저장:", output)