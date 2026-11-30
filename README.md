# SCE331 · KuaiRec 숏폼 영상 추천

사용자가 아직 보지 않은 후보 중에서 영상 길이에 비해 오래 시청할 영상 10개를 추천한다. 같은 사용자와 후보에 콘텐츠 기반 추천(CBF), 아이템 기반 협업 필터링(Item-CF), 행렬 분해(MF)를 적용하고 인기순·짧은순과 비교한다.

네 가지 시청 기준의 결과는 [비교 그림](reports/figures/validation_by_ratio_ndcg_at10.png)에서 바로 볼 수 있다. 저장된 결과로 그림을 직접 만들려면 1~2절, 원본부터 학습·평가까지 다시 실행하려면 1절과 3~5절을 따른다.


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

2026년 11월 KuaiRec 실험에 OpenAI Codex를 사용했다. 11월 11~14일 예비 실험에서는 담당자가 실제 데이터의 품질을 먼저 확인하도록 요청했고, Codex가 획득·품질 검사와 추천기 비교 코드를 작성해 실행했다. 아래는 이후 최종 폴더에서 단계별로 다시 구현한 과정이다. 11월 30일 보고서 검토에는 GPT-6 기반 Codex를 사용했으며, 이전 작업의 호출별 모델 버전은 기록에 남아 있지 않다.

| 단계 | 구현 담당자가 직접 한 일 | Codex가 도운 일 |
|---|---|---|
| 데이터와 평가 기준 | 반복된 사용자–영상 쌍의 의미를 확인하고, 시청 비율 2만으로 정답을 정하면 너무 엄격할 수 있다는 문제를 제기했다. 같은 200명·같은 후보로 1, 1.5, 2, 2.5를 비교하기로 했다. | 세 원본 CSV의 역할과 최초 관측 선택의 영향을 설명했다. 원본 경로와 획득 기록을 정리하고 ZIP·CSV의 크기와 SHA-256을 대조했다. |
| 추천기 구현 | 코드 예시를 바탕으로 세 방법의 순위 함수를 단계별로 수정하고 실행했다. Item-CF는 21번 사용자의 이력에서 출발해 상위 10개를 확인한 뒤 200명으로 확장했다. MF는 학습 2회와 4회를 실행해 결과를 비교했다. | CBF의 태그 프로필, Item-CF의 공통 사용자 수에 따른 유사도 보정, MF의 편향과 잠재 벡터를 설명하고 구현 예시를 제시했다. 담당자가 수정한 세 파일의 함수 호출과 들여쓰기를 검토했다. |
| 공통 평가와 시각화 | 개별 파일에서 얻은 결과를 통합 실행으로 재현하는지 확인했다. 세 개인화 방법과 두 기준선을 네 임계값에서 한 화면으로 비교하도록 요청했다. | 통합 실행기 코드 예시를 제시하고 저장·비교 블록을 수정했다. 공통 후보 로더와 기준선의 임계값 옵션, 비교 그림을 구현하고 나머지 세 임계값의 기준선을 실행했다. |
| 결과 해석과 보고서 | 짧은순이 MF에 앞서는 이유와 이 결과로 개인화의 효과를 주장할 수 있는지 검토를 요청했다. | 초록과 본문 1~6절의 초안을 작성했다. 영상 길이별 양성률과 MF의 영상 편향만 사용한 점수를 확인하고, 반복 사용한 Validation에서 관측한 범위로 결론을 한정했다. |

관련 코드는 `scripts/cbf.py`, `scripts/item_cf.py`, `scripts/mf.py`, `scripts/metrics.py`, `scripts/04_run.py`, `scripts/validation_cases.py`, `scripts/baselines.py`, `scripts/05_report.py`다. 수치 검증에는 지표 함수의 손계산 예제와 원본 시청 기록, 저장한 실험 CSV를 사용했다. Codex가 원본에서 재계산한 기준선 지표 32개(기준선 2개 × 임계값 4개 × 지표 4개)는 저장값과 절대 오차 10⁻¹² 미만으로 일치했다.
