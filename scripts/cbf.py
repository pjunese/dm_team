import csv
import json
from collections import defaultdict
from math import fsum, sqrt
from pathlib import Path

from metrics import score_user
from itertools import groupby
from statistics import mean

# 1. 영상 태그와 사용자의 Train 이력 읽기
def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def load_item_tags(path):
    return {
        int(row["video_id"]): tuple(sorted(set(json.loads(row["feat"]))))
        for row in read_rows(path)
    }


def positive_history(rows, threshold):
    first = {}
    for row in rows:
        video = int(row["video_id"])
        time = float(row["timestamp"])
        if video not in first or time < first[video][0]:
            first[video] = (time, float(row["watch_ratio"]))

    return {video for video, (_, ratio) in first.items() if ratio > threshold}


# 2. CBF 핵심 함수 

# 사용자가 어떤 태그를 선호하는지 계산
def build_profile(history, tags):
    parts = defaultdict(list)
    for video in history:
        video_tags = tags[video]
        for tag in video_tags:
            parts[tag].append(1 / sqrt(len(video_tags)))

    weights = {tag: fsum(values) for tag, values in parts.items()}
    norm = sqrt(fsum(w * w for w in weights.values()))
    return {tag: w / norm for tag, w in weights.items()} if norm else {}


# 후보 영상 하나가 얼마나 비슷한지
def content_score(profile, video_tags):
    if not video_tags:
        return 0.0
    return fsum(profile.get(tag, 0.0) for tag in video_tags) / sqrt(len(video_tags))


def rank_cbf(history ,candidates, tags , k):
    """사용자의 Train 시청 이력을 바탕으로 후보 영상 중 상위 k개를 반환"""
    profile = build_profile(history , tags)
    scores = {v: content_score(profile, tags[v])for v in candidates}
    return sorted(scores , key=lambda v: (-scores[v], v))[:k]

# 3. 후보에 점수를 매기고 채점하기

if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    threshold, k = config["threshold"], config["k"]
    tags = load_item_tags(root / "data/extracted/KuaiRec 2.0/data/item_categories.csv")

    # 1. 베이스라인과 같은 후보·정답을 사용자별로 읽는다.
    case_file = root / "runs" / f"popularity_gt{threshold:g}_validation" / "cases.csv"
    cases = defaultdict(dict)
    for row in read_rows(case_file):
        user, video = int(row["user_id"]), int(row["video_id"])
        cases[user][video] = row["is_positive"] == "1"

    # 2. Train 파일을 한 번 읽어 평가 사용자들의 이력을 만든다.
    histories = {}
    train = read_rows(root / "work/big_events.csv")
    for user, rows in groupby(train, key=lambda row: int(row["user_id"])):
        if user in cases:
            histories[user] = positive_history(rows, threshold)

    # 3. 각자의 이력으로 프로필을 만들고, 각자의 후보에서 Top-K를 고른다.
    results = {}
    hits = 0
    for user, labels in cases.items():
        top = rank_cbf(histories[user], labels.keys(), tags, k)

        truth = {v for v, positive in labels.items() if positive}
        results[user] = score_user(top, truth, k)
        hits += len(truth.intersection(top))

    # 4. 사용자별 지표의 평균을 베이스라인과 같은 열 순서로 저장한다.
    metrics = ("precision", "recall", "hit", "ndcg")
    averages = [mean(r[m] for r in results.values()) for m in metrics]

    output = root / "reports" / f"cbf_gt{threshold:g}_validation_at{k}.csv"
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["method", "users", "k", "precision", "recall", "hit_rate", "ndcg"])
        writer.writerow(["CBF", len(results), k, *averages])

    print(f"사용자 {len(results)}명 | 추천 {len(results) * k}건 | 적중 {hits}건")
    print("결과 저장:", output)