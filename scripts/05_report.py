import argparse
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import matplotlib.pyplot as plt
from matplotlib.figure import Figure

METHOD_LABELS = {
    "CBF": "CBF", "ItemCF": "Item-CF", "MF": "MF",
    "Popularity": "Popularity (baseline)", "Shortest": "Shortest first (baseline)",
}
METHOD_COLORS = {
    "CBF": "C0", "ItemCF": "C1", "MF": "C2",
    "Popularity": "#64748b", "Shortest": "#64748b",
}


def read_ndcg(path, methods, users, k):
    """같은 평가 인원과 K로 계산한 방법별 NDCG를 읽는다."""
    scores = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            method = row["method"]
            if method in scores:
                raise ValueError(f"{path.name}: {method} 중복")
            if int(row["users"]) != users or int(row["k"]) != k:
                raise ValueError(f"{path.name}: 평가 인원 또는 K 불일치")
            score = float(row["ndcg"])
            if not 0 <= score <= 1:
                raise ValueError(f"{path.name}: {method}의 NDCG 범위 확인 필요")
            scores[method] = score
    if set(scores) != set(methods):
        raise ValueError(f"{path.name}: 알고리즘 목록 확인 필요")
    return scores


def plot_thresholds(ax, table, users, k):
    thresholds, cbf, item_cf, mf = zip(*table)
    ax.plot(thresholds, cbf, marker="o", label="CBF")
    ax.plot(thresholds, item_cf, marker="s", label="Item-CF")
    ax.plot(thresholds, mf, marker="^", label="MF")
    ax.set_xticks(thresholds, [f"> {t:g}" for t in thresholds])
    ax.set_ylim(0, 1)
    ax.set_xlabel("Watch-ratio cutoff for a positive label")
    ax.set_ylabel(f"Mean NDCG@{k}")
    ax.set_title(f"Validation ranking performance ({users} users)")
    ax.grid(axis="y", alpha=0.25)
    ax.legend()


def plot_method_comparison(ax, scores, users, k):
    """watch_ratio > 2에서 세 개인화 방법과 두 베이스라인을 비교한다."""
    order = sorted(scores, key=scores.get, reverse=True)
    bars = ax.barh([METHOD_LABELS[m] for m in order], [scores[m] for m in order],
                   color=[METHOD_COLORS[m] for m in order], height=0.6)
    ax.invert_yaxis()
    ax.bar_label(bars, fmt="%.6f", padding=5)
    ax.set_xlim(0, 1)
    ax.set_xlabel(f"Mean NDCG@{k}")
    ax.set_title(f"Validation ranking at watch_ratio > 2 ({users} users)")
    ax.set_axisbelow(True)
    ax.grid(axis="x", alpha=0.25)
    ax.spines[["right", "top"]].set_visible(False)


def plot_ratio_grid(fig, scores_by_threshold, users, k):
    """네 임계값을 같은 방법 순서와 점수축으로 그린다."""
    axes = fig.subplots(2, 2, sharex=True)
    fig.suptitle(f"Validation ranking by watch-ratio cutoff ({users} users)")
    for ax, (threshold, scores) in zip(axes.flat, scores_by_threshold.items(), strict=True):
        for y, method in enumerate(METHOD_LABELS):
            if method not in scores:
                ax.text(0.015, y, "No saved result", va="center", color="#697580", fontsize=9)
                continue
            score = scores[method]
            ax.barh(y, score, height=0.58, color=METHOD_COLORS[method])
            inside = score >= 0.8
            ax.text(score - 0.015 if inside else score + 0.015, y, f"{score:.6f}",
                    ha="right" if inside else "left", va="center",
                    color="white" if inside else "#20252b", fontsize=9)
        ax.set_yticks(range(len(METHOD_LABELS)), labels=list(METHOD_LABELS.values()))
        ax.set_ylim(len(METHOD_LABELS) - 0.5, -0.5)
        ax.set_xlim(0, 1)
        ax.set_xticks([0, 0.25, 0.5, 0.75, 1])
        ax.set_title(f"watch_ratio > {threshold:g}")
        ax.set_axisbelow(True)
        ax.grid(axis="x", alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)
    fig.supxlabel(f"Mean NDCG@{k}")


def main():
    root = Path(__file__).resolve().parents[1]
    reports = root / "reports"
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    k = config["k"]
    users = config["validation_users"]
    methods = ("CBF", "ItemCF", "MF")
    model_scores = {}
    scores_by_threshold = {}
    parser = argparse.ArgumentParser(description="KuaiRec Validation 결과 시각화")
    parser.add_argument("--view", choices=("ratios", "summary"), default="ratios",
                        help="실행 화면 선택: 임계값별 네 그림 또는 기존 요약 화면")
    view = parser.parse_args().view

    # 임계값별 CSV에서 세 방법의 NDCG를 한 행으로 모은다.
    for threshold in (1, 1.5, 2, 2.5):
        source = reports / f"compare_gt{threshold:g}_validation_at{k}.csv"
        model_scores[threshold] = read_ndcg(source, methods, users, k)
        scores = model_scores[threshold].copy()
        baseline_path = reports / f"baselines_gt{threshold:g}_validation_at{k}.csv"
        if baseline_path.is_file():
            scores.update(read_ndcg(baseline_path, ("Popularity", "Shortest"), users, k))
        scores_by_threshold[threshold] = scores
    table = [(threshold, scores["CBF"], scores["ItemCF"], scores["MF"])
             for threshold, scores in model_scores.items()]

    # CSV에는 전체 정밀도로 저장하고 화면에서만 반올림한다.
    output = reports / f"validation_ndcg_at{k}.csv"
    with TemporaryDirectory(dir=reports) as temp:
        ready = Path(temp) / output.name
        with ready.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["watch_ratio_gt", *methods])
            writer.writerows(table)
        ready.replace(output)

    print(f"Validation {users}명 | NDCG@{k}")
    print("기준        CBF     ItemCF         MF")
    for threshold, cbf, item_cf, mf in table:
        print(f">{threshold:<4g} {cbf:9.5f} {item_cf:10.5f} {mf:10.5f}")
    print("저장:", output.name)

    # 개별 보고서 그림과 임계값별 비교 그림을 저장한다.
    figures = reports / "figures"
    figures.mkdir(exist_ok=True)
    line_figure = Figure(figsize=(7, 4), layout="constrained")
    plot_thresholds(line_figure.subplots(), table, users, k)
    charts = {figures / f"validation_ndcg_at{k}.png": line_figure}
    comparison = scores_by_threshold[2]
    if "Popularity" in comparison:
        bar_figure = Figure(figsize=(7.5, 3.8), layout="constrained")
        plot_method_comparison(bar_figure.subplots(), comparison, users, k)
        path = figures / f"validation_gt2_methods_ndcg_at{k}.png"
        charts[path] = bar_figure
    else:
        print(f"다섯 방법의 비교 그림에 필요한 입력: baselines_gt2_validation_at{k}.csv")
    grid_size = (11.5, 6.6)
    grid_figure = Figure(figsize=grid_size, layout="constrained")
    plot_ratio_grid(grid_figure, scores_by_threshold, users, k)
    charts[figures / f"validation_by_ratio_ndcg_at{k}.png"] = grid_figure

    with TemporaryDirectory(dir=figures) as temp:
        for path, chart in charts.items():
            chart.savefig(Path(temp) / path.name, dpi=200)
        for path in charts:
            (Path(temp) / path.name).replace(path)
            print("그림 저장:", path)

    # 한 번 실행할 때 터미널 창 또는 주피터 출력 하나만 연다.
    if plt.get_backend().lower() != "agg":
        if view == "ratios":
            screen = plt.figure(figsize=grid_size, layout="constrained")
            plot_ratio_grid(screen, scores_by_threshold, users, k)
        else:
            if "Popularity" in comparison:
                _, (left, right) = plt.subplots(1, 2, figsize=(12, 4.2), layout="constrained")
                plot_method_comparison(right, comparison, users, k)
            else:
                _, left = plt.subplots(figsize=(7, 4), layout="constrained")
            plot_thresholds(left, table, users, k)
        plt.show()


if __name__ == "__main__":
    main()
