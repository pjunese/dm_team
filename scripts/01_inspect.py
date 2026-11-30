"""
실험에 사용할 원본 데이터를 제대로 읽고 있는지 확인하는 단계
"""

import csv
import json
import hashlib
from pathlib import Path

# 1. 프로젝트 폴더(dm_team_final)와 설정 파일 찾기
root = Path(__file__).resolve().parents[1]
config = json.loads((root / "config.json").read_text(encoding="utf-8"))

# 2. 실제 시청 기록이 담긴 csv 경로
project = (root / config["data_project"]).resolve()
csv_path = project / "data" / "extracted" / "KuaiRec 2.0" / "data" / "big_matrix.csv"


# 원본 ZIP과 실험용 CSV 3개를 획득 기록과 대조
record = json.loads((project / "reports/acquisition.json").read_text(encoding="utf-8"))
entries = record["files"] + record["extracted"]
expected = {entry["path"]: entry for entry in entries}

paths = [
    project / "data/raw/KuaiRec.zip",
    csv_path,
    csv_path.with_name("small_matrix.csv"),
    csv_path.with_name("item_categories.csv"),
]

files = {}
for path in paths:
    key = path.relative_to(project).as_posix()
    size = path.stat().st_size

    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()

    if size != expected[key]["bytes"] or digest != expected[key]["sha256"]:
        raise ValueError(f"획득 기록과 다른 파일: {path.name}")

    files[path.name] = {"path": str(path), "bytes": size, "sha256": digest}
    print("원본 일치:", path.name)

manifest = {
    "doi": record["doi"],
    "acquired": record["download_completed_utc"],
    "files": files,
}
manifest_path = root / "work" / "input_manifest.json"
manifest_path.parent.mkdir(exist_ok=True)
manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

print("-"*20)
# 3. csv 열 이름과 첫 번째 시청 기록 읽기
with csv_path.open(encoding="utf-8-sig", newline="") as stream:
    reader = csv.DictReader(stream)
    first = next(reader)
    print("열 이름:", ", ".join(reader.fieldnames))

# 4. csv에서 읽은 값 계산 가능하게 숫자 변경
play_ms = int(first["play_duration"])
video_ms = int(first["video_duration"])
recorded_ratio = float(first["watch_ratio"])

print("읽은 파일:", csv_path)
print("시청 시간(ms):", play_ms)
print("영상 길이(ms):", video_ms)
print("직접 계산한 비율:", round(play_ms / video_ms, 4))
print("CSV에 기록된 비율:", round(recorded_ratio, 4))

print("-"*20)

# 5. 원본 csv별 행 수와 고유 ID 수 집계
data_dir = csv_path.parent
summary = []

for name in ("big_matrix.csv", "small_matrix.csv", "item_categories.csv"):
    print("집계 중:", name, flush=True)
    users = set()
    videos = set()
    row_count = 0

    with (data_dir / name).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        has_user = "user_id" in reader.fieldnames

        for row in reader:
            row_count += 1
            if row["video_id"]:
                videos.add(row["video_id"])
            if has_user and row["user_id"]:
                users.add(row["user_id"])

    user_count = len(users) if has_user else None
    summary.append((name, row_count, user_count, len(videos)))

output = root / "reports" / "raw_counts.csv"
output.parent.mkdir(exist_ok=True)

with output.open("w", encoding="utf-8-sig", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["file", "rows", "unique_users", "unique_videos"])
    writer.writerows(summary)

print("저장 완료:", output)



