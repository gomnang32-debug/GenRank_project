# 자격증 레이더

**AI가 주목한 자격증, 사람들은 실제로 무엇을 땄을까?**

GenRank.com이 여러 AI에게 물어 모은 자격증 언급 순위와, 한국산업인력공단의 나이대별 국가기술자격 취득자 통계를 맞춰 보는 웹서비스입니다. 내 나이대가 실제로 많이 땄는데 AI 답변에는 잘 안 나오는 자격증을 찾고, 다음 원서접수일을 캘린더에 넣을 수 있습니다.

- **쓰는 사람:** 방학이나 졸업을 앞두고 "자격증 뭐 따지?" 하는 대학생·취준생, 재취업을 준비하는 중장년
- **지금은:** AI에게 물어보고 나온 답을 그대로 믿거나, 큐넷에서 일정을 따로 찾습니다.
- **나아지는 점:** AI 답변 속 자격증이 내 나이대의 실제 선택과 얼마나 겹치는지 숫자로 보고, 고른 자격증의 접수일을 바로 저장합니다.

> AI 언급 순위는 AI가 그 자격증을 '추천'했다는 뜻이 아니라, AI 답변에 자주, 앞쪽에 나온 순서입니다. GenRank.com의 '직장인' 질문과 '중장년 재취업' 질문을 나눠 비교하고, 어떤 질문인지 화면에 그대로 공개합니다.

## 화면
| 화면 | 하는 일 |
|---|---|
| 첫 화면 `index.html` | 나이대(전체, 10~70대) ·AI(6곳)·질문 고르기 → 겹친 수(예: 6/10)와 실제 취득 순위·AI 언급 순위를 잇는 선 → "또래는 많이 땄는데 AI는 말하지 않은 자격증"과 그 반대 → 나이대별·AI별 겹침 → 내 상황에 맞는 자격증 찾기 → AI 언급 순위 변화 → 많이 딴 자격증 (검색·정렬·목록 보기) → AI에게 던진 질문 → 데이터 기준 |
| 자격증 상세 `cert/종목코드.html` | 나이대별 취득자 막대, 나이대 안 순위, AI 언급 순위 변화, 다가오는 시험(구글 캘린더, .ics 3일 전 알림), 보관, 큐넷·GenRank 원본 링크, 자격증별 공유 그림(`og/종목코드.png`) |
| 두 자격증 비교 `compare.html?a=코드&b=코드` | 두 자격증의 나이대 분포, AI 언급 순위, 취득 순위, 다음 접수일을 나란히 |
| 보관함 `saved.html` | 보관한 자격증과 원서접수 D-day (브라우저에만 저장) |
| 나이대별 화면 `age/20.html` | 나이대마다 따로 열리는 주소. 첫 화면에서 나이대를 바꾸면 여기서 내용을 가져옴 |

AI 데이터가 나오는 곳마다 GenRank.com 원본 페이지(질문, 자격증, 분야) 링크와 측정 주를 함께 적습니다. 보관한 자격증이 있으면 다시 왔을 때 첫 화면 맨 위에 다음 접수일이나 이번 주 AI 언급 순위 변화를 보여 줍니다. 모든 자격증 화면에는 이름과 취득자 수를 넣은 제목, 설명, 공유 그림이 따로 있습니다.

## 디자인
| PC | 휴대폰 | 휴대폰 상세 |
|---|---|---|
| <img src="docs/pc.png" width="520" alt="PC 첫 화면"> | <img src="docs/mobile.png" width="200" alt="휴대폰 첫 화면"> | <img src="docs/mobile-cert.png" width="200" alt="휴대폰 자격증 화면"> |

- 색은 종이색 바탕, 녹색, 금색 세 가지입니다. 녹색은 첫 화면과 1위와 선택한 것에만 씁니다.
- 순위 두 개를 선으로 잇는 그림이 첫 화면의 중심입니다. 선이 끊긴 자격증이 AI가 말하지 않은 자격증입니다.
- 휴대폰에서는 메뉴를 엄지가 닿는 아래로 내리고, 연결선 오른쪽은 순위 숫자만 남깁니다. 360, 390, 820, 1440px 너비에서 확인했습니다.
- 그라데이션, 이모지, 유리 효과, 색 띠를 두른 카드는 쓰지 않습니다.

## 사용한 데이터와 API 경로
| 데이터 | 경로 | 언제 |
|---|---|---|
| GenRank.com 언급 순위 | `GET https://www.genrank.com/api/v2/categories/activities-learning/rankings?language=ko` | 매주 |
| GenRank.com 질문 목록 | `GET https://www.genrank.com/api/v2/categories/activities-learning/questions?language=ko` | 매주 |
| GenRank.com 질문별·AI별 집계 | `GET https://www.genrank.com/api/v2/questions/{slug}/results?language=ko` | 매주 |
| GenRank.com 지난 순위 | `GET https://www.genrank.com/api/v2/categories/activities-learning/history?language=ko` | 매주 |
| GenRank.com 원본 페이지 (링크) | `https://www.genrank.com/ko-kr/e/{slug}` (slug는 순위 API가 줌) | - |
| 국가자격 종목 목록 | `http://openapi.q-net.or.kr/api/service/rest/InquiryListNationalQualifcationSVC/getList` | 처음 한 번 (저장해 씀) |
| 나이대별 취득자 | `https://apis.data.go.kr/B490007/qualAcquPtcond/getQualAcquPtcond` (`acquYy`, `qualgbCd=T`, `jmCd`, 한 쪽 최대 50줄) | 해마다 한 번 (저장해 씀) |
| 시험일정 | `https://apis.data.go.kr/B490007/qualExamSchd/getQualExamSchdList` (올해·내년) | 매주 |

### 데이터 메모

- 질문별 순위는 `questions/{slug}/results`의 최근 4주 집계로 이 사이트가 계산합니다. 식은 GenRank.com이 공개한 `가중치 × 나온 비율 × 1/(1+log10(평균 순서))`이고, GenRank.com의 분야 전체 순위와는 다른 값입니다.
- 10~30대는 직장인 질문, 40대부터는 중장년 재취업 질문, 전체는 두 질문을 함께 씁니다. 코딩 언어를 묻는 질문은 자격증과 상관없어 뺐습니다.
- AI 한 곳은 질문마다 4주 동안 4번 답합니다. 표본이 작다는 점을 화면에도 적었습니다.
- 순위 변화는 측정 방법의 앞자리 버전이 같은 주끼리만 비교합니다.
- 나이대 통계는 종목마다 1년치 월·지역·나이·성별 취득자를 받아 나이대별로 더합니다. 나이는 자격을 딴 때 기준입니다.
- 가장 최근 해는 기능사만 먼저 올라오고 기사 등급이 늦게 채워져서, 기사(정보처리기사)와 기능사(지게차운전기능사)가 모두 있는 가장 최근 해를 씁니다.
- 옛 '접수 동향' API(`InquiryRecpTotPtcondSVC/getTrendList`)는 2026-12 기준 빈 응답만 돌려줘서 쓰지 않습니다. 그래서 합격률은 보여 주지 않습니다.
- 한 번 받은 종목은 `acqu_cache.json`과 Supabase `age_stats`에 남아 다시 부르지 않습니다. 하루 호출 한도에 걸리면 받은 데까지로 사이트를 만들고, 다음 실행 때 이어서 받습니다.
- 취득자 10명 미만은 순위·판단에서 빼고, 30명 미만은 '표본 적음'으로 표시합니다.

## 구조
```
collect.py   API를 불러 Supabase와 data/data.json에 저장 (실패하면 지난 데이터를 지킴)
db.py        Supabase(PostgREST) 읽기·쓰기
genrank.py   질문별·AI별 집계와 지난 순위를 data/genrank.json에 저장
build.py     두 JSON으로 site/ 아래 정적 페이지 생성
static/      화면 CSS, JS, 기본 공유 이미지
data/        data.json (collect.py가 만드는 이번 주 스냅숏)
site/        배포되는 결과물
.github/workflows/update.yml   매주 월요일 01:37(한국 시간) 자동 갱신과 GitHub Pages 배포
```

### Supabase 표
| 표 | 내용 |
|---|---|
| `certs` | 자격증 이름, 종목코드 (코드가 없으면 큐넷 통계 없음) |
| `ai_ranks` | 측정 주별 GenRank.com 언급 순위 (매주 쌓여 순위 변화에 씀) |
| `age_stats` | 연도·종목·나이대별 취득자 수 |
| `schedules` | 종목별 원서접수일, 시험일, 발표일 |
| `runs` | 수집 실행 기록과 오류 |

모든 표에 RLS를 켜고 정책은 두지 않았습니다. 비밀 키를 가진 수집 스크립트만 읽고 씁니다. 브라우저는 API와 DB를 직접 부르지 않고, 빌드된 정적 파일만 읽습니다.

## 키 관리
API 키는 실행하는 컴퓨터의 환경변수나 GitHub Secrets에만 둡니다. 저장소, 화면, DB에는 없습니다.

| 이름 | 어디에 | 내용 |
|---|---|---|
| `GENRANK_API_KEY` | Secrets | GenRank.com API 키 |
| `DATA_GO_KR_KEY` | Secrets | 공공데이터포털 키 (종목 목록, 취득자 현황, 시험일정 활용 승인 필요) |
| `SUPABASE_SECRET_KEY` | Secrets | Supabase 비밀 키 (없으면 JSON 파일로만 동작) |
| `SUPABASE_URL` | Variables | Supabase 프로젝트 주소 |
| `SITE_URL` | Variables | 배포 주소 (canonical, sitemap, 공유 그림 주소에 씀) |

## 실행 방법
Python 3.10 이상. 자격증별 공유 그림을 만들려면 `pip install pillow` (없으면 기본 그림을 씀).

Windows PowerShell:
```
setx GENRANK_API_KEY "발급받은 키"
setx DATA_GO_KR_KEY "발급받은 키"
# 새 창을 열고
python collect.py
python build.py
python -m http.server 8000 --directory site
```
또는 `미리보기.bat`을 두 번 누르면 build와 미리보기 서버가 함께 실행됩니다. 브라우저에서 `http://localhost:8000`을 엽니다.

## 배포
GitHub Pages로 배포합니다: https://gomnang32-debug.github.io/GenRank_project/

`.github/workflows/update.yml`이 하는 일:
- 매주 월요일 01:37(한국 시간) 또는 Actions 탭에서 직접 실행: `collect.py`로 새 데이터를 받고, `data/`를 커밋한 뒤 사이트를 빌드해 배포
- `main`에 코드를 올릴 때: 데이터는 그대로 두고 다시 빌드해 배포
- 받은 통계 캐시(`acqu_cache.json`)는 Actions 캐시에 보관해 호출 한도를 아낌

처음 한 번 저장소 Settings → Pages → Source를 **GitHub Actions**로, Settings → Secrets and variables → Actions에 위 키를 넣어야 합니다.

## 오류와 빈 화면
| 상황 | 화면 |
|---|---|
| 데이터를 한 번도 받지 못함 | build.py가 '데이터를 준비하고 있습니다' 안내 한 장만 만듦 |
| 이번 주 갱신 실패 | 지난 데이터를 그대로 보여 주고, 실패 기록은 Supabase `runs` 표와 Actions 로그에 남김 |
| 시험일정을 못 받음 | 해당 자격증에 큐넷 링크 안내 |
| 나이대 자료 부족 | 취득자 10명 이상인 자격증이 없는 나이대(지금은 80대)는 화면에서 빼고 '데이터 기준'에 이유를 적음 |
| 응답이 느림 | 0.4초가 넘으면 "자료를 불러오는 중입니다" 안내 |
| 나이대·AI 답변을 못 읽음 | "불러오지 못했습니다" 안내 뒤 보던 화면으로 되돌림 |
| 조건·검색 결과가 없음 | 조건을 풀거나 다른 이름으로 찾으라는 안내 |
| 보관함·비교 데이터를 못 읽음 | "자격증 정보를 불러오지 못했습니다" 안내 |

## 만든 도구
Python 표준 라이브러리(urllib, json), Pillow(선택), Supabase, GitHub Actions, Pretendard·SUIT 글꼴. 이모지와 외부 차트 라이브러리는 쓰지 않았습니다.
