# SCE331 · KuaiRec 숏폼 영상 추천

사용자가 아직 보지 않은 후보 중에서 영상 길이에 비해 오래 시청할 영상 10개를 추천한다. 같은 사용자와 후보에 콘텐츠 기반 추천(CBF), 아이템 기반 협업 필터링(Item-CF), 행렬 분해(MF)를 적용하고 인기순·짧은순과 비교한다.

네 가지 시청 기준의 결과는 [비교 그림](reports/figures/validation_by_ratio_ndcg_at10.png)에서 바로 볼 수 있다. 저장된 결과로 그림을 직접 만들려면 1절과 2절, 원본부터 학습·평가까지 다시 실행하려면 1절을 마친 뒤 3절부터 5절까지 차례로 실행한다.


## 1. 설치

실험에 사용한 환경은 macOS(Apple Silicon), Python 3.13.0, NumPy 2.1.3, Matplotlib 3.11.2다. 아래 명령은 Python 3.13이 설치된 macOS·Linux 계열 터미널 기준이다. 새로 프로젝트를 받는 경우 다음 두 줄부터 실행한다.

```bash
git clone https://github.com/pjunese/dm_team.git
cd dm_team
```

이미 프로젝트를 열었다면 `README.md`, `config.json`, `scripts/`가 보이는 폴더에서 시작한다. 최초 한 번 가상환경을 만들고 패키지를 설치한다.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install "numpy==2.1.3" "matplotlib==3.11.2"
python -m pip check
python scripts/metrics.py
```

마지막 줄은 작은 예시로 Precision, Recall, Hit, NDCG 계산을 검사한다. 정상이면 `채점 테스트 통과`가 출력된다. 다음에 새 터미널을 열면 루트에서 `source .venv/bin/activate`만 다시 실행한다.

## 2. 저장된 결과로 그림 보기

`reports/`에 있는 임계값별 집계 CSV 8개(개인화 4개, 기준선 4개)만으로 다섯 방법을 비교할 수 있다. 원본 다운로드와 학습을 생략할 수 있는 경로다.

```bash
python scripts/05_report.py
```

기본 화면에는 `watch_ratio`가 1, 1.5, 2, 2.5를 각각 초과하는 네 조건이 표시된다. `python scripts/05_report.py --view summary`는 개인화 방법의 추이와 `> 2`에서의 다섯 방법 비교를 한 창에 보여준다. 창 없이 파일만 생성하려면 `MPLBACKEND=Agg python scripts/05_report.py`를 실행한다. 결과는 `reports/figures/`의 PNG 3개와 [개인화 방법의 NDCG 요약 CSV](reports/validation_ndcg_at10.csv)에 저장된다.

## 3. 원본 데이터 준비

KuaiRec은 Kuaishou의 실제 숏폼 시청 기록이다. 프로젝트는 2026년 11월 11일 Zenodo 배포본에서 `KuaiRec.zip`을 받았다. 원본 ZIP 크기는 431,964,858바이트다. [원 논문](https://doi.org/10.1145/3511808.3557220) · [공식 배포본](https://doi.org/10.5281/zenodo.18164998) · [획득 및 해시 기록](reports/acquisition.json)

처음 받는 환경에서는 프로젝트 루트에서 아래 명령을 실행한다. ZIP과 세 CSV가 이미 아래 경로에 있다면 4절부터 진행한다. 4절의 입력 검사가 ZIP도 읽으므로 압축을 푼 뒤 원본 ZIP을 보관한다.

```bash
mkdir -p data/raw data/extracted
curl -fL --retry 2 -o data/raw/KuaiRec.zip https://zenodo.org/api/records/18164998/files/KuaiRec.zip/content
unzip -n data/raw/KuaiRec.zip -d data/extracted "KuaiRec 2.0/LICENSE" "KuaiRec 2.0/data/big_matrix.csv" "KuaiRec 2.0/data/small_matrix.csv" "KuaiRec 2.0/data/item_categories.csv"
```

세 CSV의 위치는 `data/extracted/KuaiRec 2.0/data/`이다.

| 파일 | 원본 규모 | 한 행과 실험에서의 역할 |
|---|---:|---|
| `big_matrix.csv` | 12,530,806행 | 사용자 한 명의 영상 시청 기록. 시청 시간·영상 길이·시청 비율·시각을 읽어 학습 이력을 구성한다. |
| `small_matrix.csv` | 4,676,570행 | 같은 형식의 시청 기록. 1,411명과 영상 3,327개 사이에서 실제로 관측된 쌍으로 평가 후보와 정답을 만든다. |
| `item_categories.csv` | 10,728행 | 영상 하나의 `video_id`와 카테고리 태그 목록 `feat`. CBF가 사용자의 시청 이력과 후보 영상의 태그를 비교할 때 쓴다. |

## 4. 원본 검사 → 전처리 → 후보 고정

```bash
python scripts/01_inspect.py
python scripts/02_preprocess.py
python scripts/03_build_eval.py
```

| 단계 | 수행하는 일 | 정상 실행 시 확인할 값 |
|---|---|---|
| `01_inspect.py` | ZIP과 세 CSV의 크기·SHA-256을 대조하고 행 수와 고유 ID 수를 집계한다. | `원본 일치` 4회. 첫 행에서 시청 시간 13,838ms ÷ 영상 길이 10,867ms = 1.2734. 집계는 `reports/raw_counts.csv`에 저장된다. |
| `02_preprocess.py` | 결측·길이·반복 쌍을 검사하고 big에서 모든 열이 같은 행을 제거한다. small과 겹치는 학습 쌍 및 태그 연결을 확인한다. | big에서 965,819행 제외 후 `work/big_events.csv`에 11,564,987행이 남는다. big·small 간 중복 쌍은 0개다. |
| `03_build_eval.py` | 시드 33111로 small의 사용자를 Validation 200명과 Test 1,211명으로 나누고, `> 2` 기준으로 Validation 후보 명단을 고정한다. | `work/validation_cases_gt2.csv`에 200명, 후보 662,681쌍, 정답 32,553쌍이 남는다. |

같은 사용자가 같은 영상을 여러 번 봤다면 학습에서는 가장 이른 관측 한 건을 사용한다. 그 결과 학습 단위는 10,300,969쌍이다. 평가 후보에서는 사용자가 학습에서 본 영상을 제외한다. 정답은 배포본의 `watch_ratio > 임계값`으로 정한다. 예를 들어 `> 2`에서는 정확히 2.0인 관측은 정답에서 제외된다.

## 5. Validation에서 다섯 방법 비교

처음에는 기본 기준인 `> 2` 하나를 실행한다. `04_run.py`가 `cbf.py`, `item_cf.py`, `mf.py`의 함수를 불러 세 방법을 함께 채점한다. `baselines.py`는 같은 후보와 정답으로 인기순·짧은순을 채점한다.

```bash
python scripts/04_run.py --threshold 2
python scripts/baselines.py --thresholds 2
```

결과는 `reports/compare_gt2_validation_at10.csv`와 `reports/baselines_gt2_validation_at10.csv`에 남는다. 이미 집계 CSV가 있으면 새로 계산한 지표와 기존 값을 대조한다. 나머지 세 기준까지 재현하려면 아래 명령을 이어서 실행한다.

```bash
python scripts/04_run.py --threshold 1
python scripts/04_run.py --threshold 1.5
python scripts/04_run.py --threshold 2.5
python scripts/baselines.py --thresholds 1 1.5 2.5
python scripts/05_report.py
```

`config.json`의 기본 임계값 2는 그대로 둔다. `--threshold`를 바꾸면 같은 200명·662,681쌍을 유지하면서 학습 라벨과 평가 정답을 해당 기준으로 다시 만든다. Item-CF는 이웃 최대 30개와 유사도 보정 상수 10, MF는 잠재 차원 8과 학습 4회를 사용한다. 평가는 사용자별 상위 10개의 Precision, Recall, Hit Rate, NDCG를 구한 뒤 200명 평균을 낸다. 이번 비교는 반복 사용한 Validation 결과다. 과거 실험에서 Test를 사용한 이력이 있으며 위 명령은 Test를 채점하지 않는다.

## 6. 결과 읽기

저장된 `watch_ratio > 2` 결과에서 MF는 세 개인화 방법 중 가장 높았다. 짧은순과 MF의 평균 NDCG@10 차이는 약 0.000012였다. 시청 비율은 영상 길이를 분모로 사용하므로, 영상 길이만 이용하는 기준선까지 함께 제시한다.

| 방법 | 후보의 순위를 정하는 기준 | Precision@10 | NDCG@10 |
|---|---|---:|---:|
| 짧은순 | Train에서 구한 영상별 중앙 길이가 짧은 순 | 0.6680 | 0.671494 |
| MF | 학습한 사용자·영상 편향과 두 잠재 벡터의 내적 | 0.6595 | 0.671482 |
| 인기순 | Train에서 해당 영상을 기준보다 오래 본 사용자 수 | 0.5985 | 0.617611 |
| Item-CF | 사용자가 오래 본 영상과 후보 영상의 공동 시청 유사도 | 0.5265 | 0.555018 |
| CBF | 사용자 태그 프로필과 후보 영상 태그의 코사인 유사도 | 0.0485 | 0.046463 |

지표의 전체 정밀도와 Recall·Hit Rate는 두 집계표에서 확인할 수 있다. [개인화 3개 방법](reports/compare_gt2_validation_at10.csv) · [기준선 2개](reports/baselines_gt2_validation_at10.csv)

## 파일과 공유 범위

| 경로 | 용도 |
|---|---|
| `scripts/`, `config.json` | 실험 코드와 공통 설정. 위 명령은 모두 저장소 루트에서 실행한다. |
| `reports/`, `reports/figures/` | 획득 기록, 전처리 통계, 집계 지표, 비교 그림. |
| `data/`, `work/`, `runs/`, `.venv/` | 원본, 로컬 중간 산출물, 과거 개별 실행 자료, 가상환경. 원본과 사용자별 후보·추천 내역은 Git 공유 대상에서 제외한다. |

## AI 사용 내역

2026년 11월 11일부터 12월 4일까지 OpenAI Codex를 사용했다. 11월 11일부터 14일까지의 예비 실험에서는 Codex가 KuaiRec 데이터를 받고 품질을 검사하는 코드와 추천 방법을 비교하는 코드를 작성해 실행했다. 이후에는 추천기를 파일별로 구현하면서 Codex의 예시를 참고했고, 함수 호출과 평가 코드를 점검할 때도 도움을 받았다. 11월 30일 보고서 검토에는 GPT-6 기반 Codex를 사용했다. 

| 단계와 관련 파일 | Codex의 기여 | 실험에 적용하고 확인한 내용 |
|---|---|---|
| 원본 검사·전처리 · [01_inspect.py](scripts/01_inspect.py), [02_preprocess.py](scripts/02_preprocess.py) | 세 CSV의 역할을 설명하고 중복 처리 코드를 검토했다. 원본 ZIP과 CSV 3개의 SHA-256을 획득 기록과 대조하고 정제 전후 건수를 다시 셌다. | 모든 열이 같은 행을 제거하니 11,564,987행이 남았다. 같은 사람이 같은 영상을 여러 번 본 경우에는 첫 시청 기록을 학습에 사용했다. 이렇게 얻은 학습 자료는 10,300,969쌍이다. |
| 검증 표본·지표 · [03_build_eval.py](scripts/03_build_eval.py), [metrics.py](scripts/metrics.py) | 학습 이력에서 이미 본 영상을 제외하는 방법을 설명하고, 추천 순위와 정답으로 네 지표를 계산하는 코드 예시를 제시했다. | 시청 비율 기준을 바꿔도 같은 대상을 비교할 수 있도록 검증 사용자 200명과 후보 662,681쌍을 고정했다. 지표는 정답 4개 중 2개를 1위와 3위에 추천한 예제로 확인했다. 이때 Precision은 2/3, Recall은 2/4, Hit는 1, NDCG는 0.7039였다. |
| 개인화 추천 · [cbf.py](scripts/cbf.py), [item_cf.py](scripts/item_cf.py), [mf.py](scripts/mf.py) | CBF의 태그 프로필, Item-CF의 유사도 보정, MF의 편향과 잠재 벡터를 설명했다. 순위 함수의 예시를 제공하고 함수 호출과 들여쓰기를 검토·수정했다. | 예시를 바탕으로 세 순위 함수를 수정하고 실행했다. Item-CF는 사용자 21이 길이의 두 배를 넘겨 시청한 영상 29개로 추천 10개를 먼저 확인한 뒤 200명으로 확장했다. MF는 같은 표본에서 학습 2회와 4회를 비교해 NDCG@10이 더 높은 4회를 사용했다. |
| 기준선·통합 평가 · [baselines.py](scripts/baselines.py), [validation_cases.py](scripts/validation_cases.py), [04_run.py](scripts/04_run.py) | 공통 후보를 읽는 함수를 분리하고 기준선의 임계값 옵션과 결과 저장·대조 코드를 작성하거나 수정했다. 인기순·짧은순의 지표 32개도 별도로 계산해 저장값과 대조했다. | 시청 비율이 1, 1.5, 2, 2.5를 각각 초과하는 네 조건을 비교했다. 각 조건에서 개인화 방법 세 개와 기준선 두 개에 같은 후보와 정답을 사용했다. |
| 시각화 · [05_report.py](scripts/05_report.py) | 임계값별 성능 비교 그림을 작성했다. 막대 20개의 길이와 표시값을 결과 CSV의 NDCG@10과 대조했다. | 네 임계값의 그래프를 한 화면에 배치해, 기준을 바꿀 때 다섯 방법의 순위가 어떻게 달라지는지 비교했다. |

보고서 초록과 본문 1절부터 6절까지의 초안, 참고문헌, README의 설치·재현 안내는 Codex가 작성했다. 짧은순의 성능을 해석할 때는 Codex가 원본 시청 기록에서 영상 길이별 양성률을 다시 계산하고 보고서 표를 결과 CSV와 대조했다. 보고서에는 같은 Validation 표본을 반복해 사용했다는 점과 시청 비율로 선호를 판단할 때의 한계를 함께 적었다.

12월 4일에는 Codex가 [검증에 사용한 커밋](https://github.com/pjunese/dm_team/commit/fd2db80528cbca3a51c9a7a873b0408253ddec3d)을 별도 폴더에 꺼내 원본 ZIP부터 전처리, 학습, Validation 평가를 다시 실행했다. 다섯 방법을 네 임계값에서 평가한 지표 80개가 모두 기존 값과 정확히 일치했다. 집계 CSV 8개와 비교 그림 PNG 3개도 기존 파일과 바이트 단위로 일치했다. 이번 재현에서 채점한 대상은 Validation 200명이다.
