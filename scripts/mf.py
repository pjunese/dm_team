import json
from itertools import groupby
from pathlib import Path

from cbf import read_rows
import numpy as np
import csv
from collections import defaultdict
from statistics import mean
from metrics import score_user

import argparse



# 사용자–영상별 최초 관측을 골라 MF 학습용 0/1 라벨을 만든다.
def observed_pairs(path, threshold):
    for user, rows in groupby(read_rows(path), key=lambda r: int(r["user_id"])):
        first = {}
        for row in rows:
            video = int(row["video_id"])
            time = float(row["timestamp"])
            if video not in first or time < first[video][0]:
                first[video] = (time, float(row["watch_ratio"]))

        for video in sorted(first):
            ratio = first[video][1]
            yield user, video, int(ratio > threshold)

def fit_mf(pairs, config, epochs):
    """Train에서 관측한 0/1 라벨로 사용자·영상 편향과 잠재 벡터를 학습한다."""
    users = pairs["user"]
    videos = pairs["video"]
    labels = pairs["label"]
    mu = float(labels.mean(dtype=np.float64))

    rng = np.random.default_rng(config["seed"])
    factors = config["factors"]
    n_users = int(users.max()) + 1
    n_videos = int(videos.max()) + 1

    user_vec = rng.normal(0, 0.03, (n_users, factors)).astype("float32")
    video_vec = rng.normal(0, 0.03, (n_videos, factors)).astype("float32")
    user_bias = np.zeros(n_users, dtype="float32")
    video_bias = np.zeros(n_videos, dtype="float32")

    rate = config["mf_rate"]
    reg = config["mf_reg"]
    batch = config["batch"]

    for epoch in range(epochs):
        order = rng.permutation(len(pairs))

        for start in range(0, len(order), batch):
            idx = order[start:start + batch]
            u, v = users[idx], videos[idx]
            p, q = user_vec[u], video_vec[v]

            prediction = mu + user_bias[u] + video_bias[v] + (p * q).sum(axis=1)
            error = labels[idx] - prediction

            # 같은 ID가 한 배치에 여러 번 나오면 각 관측의 수정량을 모두 더한다.
            np.add.at(user_bias, u, rate * (error - reg * user_bias[u]))
            np.add.at(video_bias, v, rate * (error - reg * video_bias[v]))
            np.add.at(user_vec, u, rate * (error[:, None] * q - reg * p))
            np.add.at(video_vec, v, rate * (error[:, None] * p - reg * q))

        if not all(np.isfinite(a).all() for a in (user_bias, video_bias, user_vec, video_vec)):
            raise FloatingPointError(f"{epoch + 1}번째 학습에서 비정상 값이 발생했습니다.")
        print(f"학습 {epoch + 1}/{epochs}회 완료", flush=True)

    return mu, user_bias, video_bias, user_vec, video_vec


def rank_mf(user, candidates, model, k, *, bias_only=False):
    """학습된 MF 모델로 사용자의 후보 영상 중 상위 k개를 반환한다."""
    mu, user_bias, video_bias, user_vec, video_vec = model
    videos = np.array(sorted(candidates), dtype=np.int32)

    scores = video_bias[videos].astype(np.float64)
    if not bias_only:
        interaction = (video_vec[videos] * user_vec[user]).sum(axis=1, dtype=np.float64)
        scores = mu + float(user_bias[user]) + scores + interaction

    order = np.lexsort((videos, -scores))[:k]
    return videos[order].tolist()


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--epochs",
        type=int,
        choices=config["grid"]["MF"],
        default=config["grid"]["MF"][0],
    )
    epochs = parser.parse_args().epochs

    path = root / "work/big_events.csv"

    dtype = [("user", "i4"), ("video", "i4"), ("label", "u1")]
    pairs = np.fromiter(observed_pairs(path, config["threshold"]), dtype=dtype)
    print(f"Train 관측 쌍 {len(pairs):,}개", flush=True)

    
    model = fit_mf(pairs, config, epochs)

    threshold, k = config["threshold"], config["k"]
    case_file = root / "runs" / f"popularity_gt{threshold:g}_validation" / "cases.csv"

    # 기존 방법들이 사용한 사용자별 후보와 정답을 읽는다.
    cases = defaultdict(dict)
    for row in read_rows(case_file):
        user, video = int(row["user_id"]), int(row["video_id"])
        cases[user][video] = row["is_positive"] == "1"

    if len(cases) != config["validation_users"]:
        raise ValueError("기존 Validation 사용자 수와 다릅니다.")

    results = {"MF": [], "MF_video_bias": []}

    for user, labels in sorted(cases.items()):
        candidates = labels.keys()
        truth = {v for v, positive in labels.items() if positive}

        rankings = {
            "MF": rank_mf(user, candidates, model, k),
            "MF_video_bias": rank_mf(user, candidates, model, k, bias_only=True),
        }

        for method, top in rankings.items():
            results[method].append(score_user(top, truth, k))

        if user == 21:
            top = rankings["MF"]
            hits = len(truth.intersection(top))
            print(f"21번 검산 | 후보 {len(candidates):,}개 | 1위 {top[0]} | 적중 {hits}/{k}")

    # 각 사용자의 지표를 먼저 구한 뒤, 200명 평균을 저장한다.
    output = root / "reports" / f"mf_epochs{epochs}_gt{threshold:g}_validation_at{k}.csv"
    with output.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["method", "users", "k", "precision", "recall", "hit_rate", "ndcg"])
        for method, rows in results.items():
            averages = [
                mean(row[m] for row in rows)
                for m in ("precision", "recall", "hit", "ndcg")
            ]
            writer.writerow([method, len(rows), k, *averages])

    print("결과 저장:", output)
