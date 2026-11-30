"""전처리 1단계: 세 원본 CSV의 열별 결측값을 집계"""
import csv
import json
from pathlib import Path

from array import array
from collections import Counter, defaultdict

import math

from itertools import groupby
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
manifest = json.loads((root / "work/input_manifest.json").read_text(encoding="utf-8"))
missing_tokens = {"", "na", "n/a", "nan", "null"}
summary = []

for name in ("big_matrix.csv", "small_matrix.csv", "item_categories.csv"):
    path = Path(manifest["files"][name]["path"])
    print("검사 중:", name, flush=True)

    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        counts = dict.fromkeys(reader.fieldnames, 0)
        total_rows = 0
        affected_rows = 0

        for row in reader:
            total_rows += 1
            has_missing = False

            for column in counts:
                value = row[column]
                if value is None or value.strip().lower() in missing_tokens:
                    counts[column] += 1
                    has_missing = True

            if has_missing:
                affected_rows += 1

    print(f"  전체 {total_rows:,}행 중 결측이 있는 행 {affected_rows:,}개")
    for column, count in counts.items():
        summary.append((name, column, total_rows, count, affected_rows))

output = root / "reports/missing_values.csv"
output.parent.mkdir(exist_ok=True)
with output.open("w", encoding="utf-8-sig", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["file", "column", "total_rows", "missing_cells", "rows_with_any_missing"])
    writer.writerows(summary)

print("저장 완료:", output)
print("-"*20)

""" 전처리 2단계: 파일 안에서 반복된 사용자-영상 조합 확인 
    초과행 = 전체 시청기록 - 조합
"""



def duration_status(row):
    try:
        length = float(row["video_duration"])
        play = float(row["play_duration"])
        ratio = float(row["watch_ratio"])
    except (TypeError, ValueError):
        return "invalid_number"

    if not all(math.isfinite(x) for x in (length, play, ratio)):
        return "invalid_number"
    if length <= 0:
        return "invalid_length"
    if play < 0:
        return "negative_play"
    if not math.isclose(play / length, ratio, rel_tol=1e-6, abs_tol=1e-8):
        return "ratio_mismatch"
    return "valid"


duration_counts = defaultdict(Counter)

pair_summary = []

for name in ("big_matrix.csv", "small_matrix.csv"):
    print("중복 검사 중:", name, flush=True)
    path = Path(manifest["files"][name]["path"])
    videos_by_user = defaultdict(lambda: array("I"))

    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            videos_by_user[row["user_id"]].append(int(row["video_id"]))
            duration_counts[name][duration_status(row)] += 1

    total_rows = 0
    unique_pairs = 0
    repeated_pairs = 0

    for videos in videos_by_user.values():
        counts = Counter(videos)
        total_rows += len(videos)
        unique_pairs += len(counts)
        repeated_pairs += sum(1 for count in counts.values() if count > 1)

    extra_rows = total_rows - unique_pairs
    pair_summary.append((name, total_rows, unique_pairs, repeated_pairs, extra_rows))

output = root / "reports/duplicate_pairs.csv"
with output.open("w", encoding="utf-8-sig", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["file", "total_rows", "unique_pairs", "repeated_pairs", "extra_rows"])
    writer.writerows(pair_summary)

print("저장 완료:", output)

print("-"*20)


columns = ["valid", "invalid_number", "invalid_length", "negative_play", "ratio_mismatch"]
output = root / "reports/duration_checks.csv"

with output.open("w", encoding="utf-8-sig", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["file", *columns])
    for name, counts in duration_counts.items():
        writer.writerow([name, *(counts[column] for column in columns)])

print("저장 완료:", output)


# big에서 모든 열이 같은 행은 하나씩 남기기
print("-"*20)
source = Path(manifest["files"]["big_matrix.csv"]["path"])
clean_path = root / "work" / "big_events.csv"
before = 0
after = 0
finished_users = set()

with TemporaryDirectory(dir=clean_path.parent) as temp_dir:
    temp_path = Path(temp_dir) / "big_events.csv"
    with source.open(encoding="utf-8-sig", newline="") as src, temp_path.open(
        "w", encoding="utf-8", newline=""
    ) as dst:
        reader = csv.reader(src)
        writer = csv.writer(dst)
        header = next(reader)
        writer.writerow(header)
        user_col = header.index("user_id")

        for user_id, rows in groupby(reader, key=lambda row: row[user_col]):
            if user_id in finished_users:
                raise ValueError("같은 사용자의 행이 떨어져 있습니다. 원본 순서를 확인하세요.")
            finished_users.add(user_id)
            seen = set()

            for row in rows:
                before += 1
                key = tuple(row)
                if key in seen:
                    continue
                seen.add(key)
                writer.writerow(row)
                after += 1

    temp_path.replace(clean_path)

removed = before - after
print(f"big 전체 {before:,}행 → 완전 중복 제외 {removed:,}행 → 유지 {after:,}행")
print("정제본:", clean_path)

with (root / "reports/preprocessing_counts.csv").open(
    "w", encoding="utf-8-sig", newline=""
) as stream:
    writer = csv.writer(stream)
    writer.writerow(["file", "rule", "before", "excluded", "after"])
    writer.writerow(["big_matrix.csv", "exact_duplicate", before, removed, after])

    small_rows = duration_counts["small_matrix.csv"].total()
    writer.writerow(["small_matrix.csv", "keep_missing_time", small_rows, 0, small_rows])



print("-"*20)

# 학습·평가 쌍 겹침과 영상별 태그 연결 확인
files = manifest["files"]
with Path(files["item_categories.csv"]["path"]).open(encoding="utf-8-sig", newline="") as stream:
    tagged = {int(row["video_id"]) for row in csv.DictReader(stream) if json.loads(row["feat"])}

small_by_user = defaultdict(set)
videos = {"small": set(), "big": set()}
overlap = set()
inputs = [("small", Path(files["small_matrix.csv"]["path"])), ("big", clean_path)]

for name, path in inputs:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            user = row["user_id"]
            video = int(row["video_id"])
            videos[name].add(video)
            if name == "small":
                small_by_user[user].add(video)
            elif video in small_by_user.get(user, ()):
                overlap.add((user, video))

checks = {"overlap_pairs": len(overlap)}
for name, ids in videos.items():
    checks[f"{name}_videos"] = len(ids)
    checks[f"{name}_without_tags"] = len(ids - tagged)

output = root / "reports/link_checks.json"
output.write_text(json.dumps(checks, indent=2), encoding="utf-8")
print(checks)