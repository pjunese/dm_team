import csv
import hashlib
import json
from pathlib import Path

from tempfile import TemporaryDirectory

from cbf import load_item_tags, read_rows
from mf import observed_pairs

root = Path(__file__).resolve().parents[1]
work = root / "work"
config = json.loads((root / "config.json").read_text(encoding="utf-8"))
manifest = json.loads((work / "input_manifest.json").read_text(encoding="utf-8"))

# 1. small에서 사용자 ID를 한 번씩만 모은다.
small = Path(manifest["files"]["small_matrix.csv"]["path"])
with small.open(encoding="utf-8-sig", newline="") as stream:
    users = {int(row["user_id"]) for row in csv.DictReader(stream)}

# 2. seed와 사용자 ID로 순서를 고정한다.
def split_key(user):
    key = f"{config['seed']}:{user}".encode("utf-8")
    return hashlib.sha256(key).digest(), user

ordered = sorted(users, key=split_key)
n_val = config["validation_users"]
if not 0 < n_val < len(ordered):
    raise ValueError("Validation 인원을 확인하세요.")

val = ordered[:n_val]
test = ordered[n_val:]

# 3. 사용자별 소속을 저장한다.
output = work / "split_users.csv"
with output.open("w", encoding="utf-8", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["user_id", "split"])
    for group, members in [("validation", val), ("test", test)]:
        writer.writerows((user, group) for user in members)

print(f"Validation {len(val):,}명 / Test {len(test):,}명 / 겹침 {len(set(val) & set(test))}명")

# 4. Validation 사용자들의 시청 기록을 저장한다.
val_users = set(val)
output = work / "validation_observations.csv"
count = 0

with small.open(encoding="utf-8-sig", newline="") as src, output.open(
    "w", encoding="utf-8", newline=""
) as dst:
    writer = csv.writer(dst)
    writer.writerow(["user_id", "video_id", "watch_ratio"])

    for row in csv.DictReader(src):
        user = int(row["user_id"])
        if user in val_users:
            writer.writerow([user, row["video_id"], row["watch_ratio"]])
            count += 1

print(f"Validation 시청 기록: {count:,}행")

print("-"*20)
# 5. 현재 기준(watich_ratio = 2)을 넘은 Validation 사용자–영상 쌍을 저장한다.
threshold = config["threshold"]
source = work / "validation_observations.csv"
output = work / f"validation_positives_gt{threshold:g}.csv"
positive_count = 0

with source.open(encoding="utf-8", newline="") as src, output.open(
    "w", encoding="utf-8", newline=""
) as dst:
    writer = csv.writer(dst)
    writer.writerow(["user_id", "video_id"])
    for row in csv.DictReader(src):
        if float(row["watch_ratio"]) > threshold:
            writer.writerow([row["user_id"], row["video_id"]])
            positive_count += 1

print(f"watch_ratio > {threshold:g}: {positive_count:,}건")

# 6. > 2 실험에서 사용할 공통 Validation 후보를 고정한다.
base_threshold = 2.0
seen = {user: set() for user in val_users}
history_size = {user: 0 for user in val_users}
positive_videos = set()

for user, video, positive in observed_pairs(work / "big_events.csv", base_threshold):
    if positive:
        positive_videos.add(video)
    if user in val_users:
        seen[user].add(video)
        history_size[user] += positive

tag_path = Path(manifest["files"]["item_categories.csv"]["path"])
tags = load_item_tags(tag_path)
catalog = {video for video in positive_videos if tags.get(video)}

cases = {user: {} for user in val_users}
for row in read_rows(work / "validation_observations.csv"):
    user = int(row["user_id"])
    video = int(row["video_id"])
    if video in seen[user] or video not in catalog:
        continue
    if video in cases[user]:
        raise ValueError(f"Validation 후보 중복: 사용자 {user}, 영상 {video}")
    cases[user][video] = int(float(row["watch_ratio"]) > base_threshold)

case_path = work / "validation_cases_gt2.csv"
n_users = n_pairs = n_positives = 0

with TemporaryDirectory(dir=work) as temp:
    temp_path = Path(temp) / case_path.name
    with temp_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["user_id", "video_id", "is_positive"])
        for user in sorted(val_users):
            labels = cases[user]
            positives = sum(labels.values())
            if history_size[user] < config["min_history"]:
                continue
            if len(labels) < config["min_candidates"] or positives == 0:
                continue
            writer.writerows((user, video, labels[video]) for video in sorted(labels))
            n_users += 1
            n_pairs += len(labels)
            n_positives += positives
    temp_path.replace(case_path)

print(f"공통 후보 | 사용자 {n_users:,}명 | 후보 {n_pairs:,}쌍 | 정답 {n_positives:,}쌍")