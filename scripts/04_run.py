import json
from math import isclose
from pathlib import Path
from statistics import mean

import numpy as np

from cbf import load_item_tags, rank_cbf, read_rows
from item_cf import build_item_users, item_neighbors, rank_item_cf
from metrics import score_user
from mf import fit_mf, observed_pairs, rank_mf
from validation_cases import load_fixed_cases

import argparse
import csv
from tempfile import TemporaryDirectory



def main():
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))

    parser = argparse.ArgumentParser()
    parser.add_argument("--threshold", type=float, choices=[1.0,1.5, 2.0,2.5],default=config["threshold"],)
    threshold = parser.parse_args().threshold

    k = config["k"]                  # 현재 10
    limit = 30                      # 비교할 기존 Item-CF 설정
    epochs = 4                      # 비교할 기존 MF 설정
    train_path = root / "work" / "big_events.csv"

    # 1. 세 방법이 공유할 사용자별 후보와 정답을 한 번만 읽는다.
    
    cases = load_fixed_cases(root, threshold)
    candidate_count = sum(len(labels) for labels in cases.values())
    positive_count = sum(sum(labels.values()) for labels in cases.values()) 
    print(f"평가 사용자 {len(cases)}명 | 후보 쌍 {candidate_count:,}개 | 정답 {positive_count:,}개")   
   

    if len(cases) != config["validation_users"]:
        raise ValueError(f"Validation 사용자 수를 확인하세요. 읽은 인원은 {len(cases)}명입니다.")

    print(f"Validation {len(cases)}명 | watch_ratio > {threshold:g} | Top {k}", flush=True)

    # 2. CBF용 태그와 Item-CF용 이웃을 준비한다.
    tags = load_item_tags(root / "data/extracted/KuaiRec 2.0/data/item_categories.csv")
    item_users = build_item_users(train_path, threshold)

    print("Item-CF 후보 영상별 이웃 계산 중...", flush=True)
    candidate_videos = {video for labels in cases.values() for video in labels}
    neighbors = {
        video: item_neighbors(video, item_users, config["shrink"], limit)
        for video in candidate_videos
    }

    # 3. 전체 Train으로 MF를 한 번 학습한다.
    print(f"MF 학습 준비 중 ({epochs}회)...", flush=True)
    dtype = [("user", "i4"), ("video", "i4"), ("label", "u1")]
    pairs = np.fromiter(observed_pairs(train_path, threshold), dtype=dtype)
    model = fit_mf(pairs, config, epochs)

    # 4. 각 사용자에게 세 방법을 적용하고 같은 정답으로 채점한다.
    results = {"CBF": [], "ItemCF": [], "MF": []}

    for user, labels in sorted(cases.items()):
        candidates = labels.keys()
        truth = {video for video, positive in labels.items() if positive}

        # item_users[video]는 그 영상을 Train에서 양성으로 본 사용자 집합이다.
        history = {video for video, users in item_users.items() if user in users}

        rankings = {
            "CBF": rank_cbf(history, candidates, tags, k),
            "ItemCF": rank_item_cf(history, candidates, neighbors, k),
            "MF": rank_mf(user, candidates, model, k),
        }

        for method, top in rankings.items():
            results[method].append(score_user(top, truth, k))

    # 5. 사용자별 지표의 평균을 구하고 기존 개별 실행 CSV와 대조한다.
    suffix = f"gt{threshold:g}_validation_at{k}.csv"
    reference_files = {
        "CBF": root / "reports" / f"cbf_{suffix}",
        "ItemCF": root / "reports" / f"itemcf_neighbors{limit}_{suffix}",
        "MF": root / "reports" / f"mf_epochs{epochs}_{suffix}",
    }

    # 왼쪽은 score_user()의 키, 오른쪽은 기존 CSV의 열 이름이다.
    metrics = {
        "precision": "precision",
        "recall": "recall",
        "hit": "hit_rate",
        "ndcg": "ndcg",
    }
    summary = []
    for method, rows in results.items():
        row = {"method": method, "users": len(rows), "k": k}
        for metric, column in metrics.items():
            row[column] = mean(result[metric] for result in rows)

        if threshold == 2.0 and reference_files[method].is_file():
            reference = next(
                r for r in read_rows(reference_files[method])
                if r["method"] == method
            )
            if int(reference["users"]) != len(rows) or int(reference["k"]) != k:
                raise ValueError(f"{method}: 기존 평가 인원 또는 K와 다릅니다.")
            for column in metrics.values():
                if not isclose(row[column], float(reference[column]),
                               rel_tol=0, abs_tol=1e-12):
                    raise ValueError(f"{method}: 기존 {column}과 다릅니다.")
            print(f"{method}: 기존 4개 지표 모두 일치")

        summary.append(row)
        print(f"{method}: Precision@{k}={row['precision']:.4f}, "
              f"NDCG@{k}={row['ndcg']:.6f}")

    output = root / "reports" / f"compare_{suffix}"
    output.parent.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(dir=output.parent) as temp:
        ready = Path(temp) / output.name
        with ready.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(summary[0]))
            writer.writeheader()
            writer.writerows(summary)

        try:
            output.hardlink_to(ready)
        except FileExistsError:
            old_rows = sorted(read_rows(output), key=lambda row: row["method"])
            new_rows = sorted(summary, key=lambda row: row["method"])
            if len(old_rows) != len(new_rows):
                raise ValueError(f"{output.name}: 방법 수가 다릅니다.")

            for old, new in zip(old_rows, new_rows):
                for key in ("method", "users", "k"):
                    if old[key] != str(new[key]):
                        raise ValueError(f"{output.name}: {key}가 다릅니다.")
                for key in metrics.values():
                    if not isclose(float(old[key]), new[key], rel_tol=0, abs_tol=1e-12):
                        raise ValueError(f"{output.name}: {new['method']}의 {key}가 다릅니다.")

            print("기존 결과와 일치:", output.name)
        else:
            print("새 결과 저장:", output.name)
   


if __name__ == "__main__":
    main()
