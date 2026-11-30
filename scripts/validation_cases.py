from collections import defaultdict

from cbf import read_rows


def load_fixed_cases(root, threshold):
    """기존 Validation 후보 명단에 지정한 시청 비율 기준으로 정답을 붙인다."""
    ratios = defaultdict(dict)
    for row in read_rows(root / "work/validation_observations.csv"):
        user = int(row["user_id"])
        video = int(row["video_id"])
        if video in ratios[user]:
            raise ValueError(f"Validation 관측 중복: 사용자 {user}, 영상 {video}")
        ratios[user][video] = float(row["watch_ratio"])

    cases = defaultdict(dict)
    base_file = root / "work" / "validation_cases_gt2.csv"
    for row in read_rows(base_file):
        user = int(row["user_id"])
        video = int(row["video_id"])
        ratio = ratios[user][video]

        if video in cases[user]:
            raise ValueError(f"기존 후보 중복: 사용자 {user}, 영상 {video}")
        if (ratio > 2.0) != (row["is_positive"] == "1"):
            raise ValueError(f"기존 > 2 정답과 불일치: 사용자 {user}, 영상 {video}")

        cases[user][video] = ratio > threshold

    return cases
