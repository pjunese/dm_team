import argparse
import csv
import json
from array import array
from collections import Counter, defaultdict
from statistics import median, mean
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory

from metrics import score_user
from validation_cases import load_fixed_cases


def popularity_scores(events_path, threshold):
    scores = Counter()
    with events_path.open(encoding="utf-8", newline="") as stream:
        rows = csv.DictReader(stream)
        for user, events in groupby(rows, key=lambda row: row["user_id"]):
            first = {}
            for row in events:
                video = int(row["video_id"])
                time = float(row["timestamp"])
                if video not in first or time < first[video][0]:
                    first[video] = (time, float(row["watch_ratio"]))

            for video, (_, ratio) in first.items():
                scores[video] += int(ratio > threshold)
    return scores


def video_lengths(events_path):
    lengths = defaultdict(lambda: array("I"))

    with events_path.open(encoding="utf-8", newline="") as stream:
        rows = csv.DictReader(stream)

        for _, events in groupby(rows, key=lambda row: row["user_id"]):
            first = {}
            for row in events:
                video = int(row["video_id"])
                time = float(row["timestamp"])
                if video not in first or time < first[video][0]:
                    first[video] = (time, int(row["video_duration"]))

            for video, (_, duration) in first.items():
                lengths[video].append(duration)

    return {video: median(values) for video, values in lengths.items()}



def write_verified_csv(path, header, rows):
    """최초 실행은 저장하고, 재실행은 기존 CSV의 내용과 대조한다."""
    with TemporaryDirectory(dir=path.parent) as temp:
        ready = Path(temp) / path.name
        with ready.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows)
        try:
            path.hardlink_to(ready)
        except FileExistsError:
            with path.open(encoding="utf-8-sig", newline="") as old, ready.open(
                encoding="utf-8", newline=""
            ) as new:
                if list(csv.reader(old)) != list(csv.reader(new)):
                    raise ValueError(f"{path.name}: 기존 결과와 다릅니다.")


def evaluate_rankings(cases, rankings, k):
    results = []
    for method, order in rankings.items():
        by_user = []
        for labels in cases.values():
            truth = {video for video, positive in labels.items() if positive}
            top = [video for video in order if video in labels][:k]
            by_user.append(score_user(top, truth, k))
        averages = [mean(row[m] for row in by_user) for m in ("precision", "recall", "hit", "ndcg")]
        results.append([method, len(by_user), k, *averages])
    return results


def main():
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description="고정 Validation 후보에서 두 베이스라인 평가")
    parser.add_argument("--thresholds", nargs="+", type=float, choices=(1, 1.5, 2, 2.5),
                        default=[config["threshold"]])
    thresholds = parser.parse_args().thresholds
    k = config["k"]
    train = root / "work/big_events.csv"

    # 영상 길이순은 네 임계값에서 동일하며, 정답만 임계값마다 달라진다.
    lengths = video_lengths(train)
    shortest = sorted(lengths, key=lambda video: (lengths[video], video))
    print("짧은순 상위 3개 (영상 ID, ms):", [(v, lengths[v]) for v in shortest[:3]])

    for threshold in dict.fromkeys(thresholds):
        cases = load_fixed_cases(root, threshold)
        if len(cases) != config["validation_users"]:
            raise ValueError("Validation 사용자 수가 설정과 다릅니다.")
        pairs = sum(len(labels) for labels in cases.values())
        positives = sum(sum(labels.values()) for labels in cases.values())
        print(f"> {threshold:g} | {len(cases)}명 | 후보 {pairs:,}쌍 | 정답 {positives:,}쌍", flush=True)

        # 인기순은 해당 임계값을 넘은 Train 사용자 수로 다시 정렬한다.
        scores = popularity_scores(train, threshold)
        ranking = sorted(scores, key=lambda video: (-scores[video], video))
        if threshold == config["threshold"]:
            path = root / "work" / f"popularity_gt{threshold:g}.csv"
            write_verified_csv(path, ["video_id", "positive_users"], ((v, scores[v]) for v in ranking))
        print("인기순 상위 3개:", [(v, scores[v]) for v in ranking[:3]])

        results = evaluate_rankings(cases, {"Popularity": ranking, "Shortest": shortest}, k)
        output = root / "reports" / f"baselines_gt{threshold:g}_validation_at{k}.csv"
        write_verified_csv(output, ["method", "users", "k", "precision", "recall", "hit_rate", "ndcg"], results)
        print("Validation 결과:", output.name, flush=True)


if __name__ == "__main__":
    main()
