import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import db
from datetime import date, datetime, timezone

#설정 관련
CATEGORY = "activities-learning"                  #젠랭크 '학습 및 스킬 개발' 분야
AGE_GROUPS = [10, 20, 30, 40, 50, 60, 70, 80]     #화면에 보여줄 나이대 (20 = 20대)
EXTRA = [                                         #AI 순위와 별도로 확인할 종목 (직접 추가 가능)
    "제빵기능사", "제과기능사", "미용사(일반)", "사회조사분석사2급", "임상심리사2급",
    "정보처리기사", "정보처리산업기사", "정보처리기능사", "웹디자인개발기능사", "컴퓨터그래픽기능사",
    "위험물산업기사", "위험물기능사", "화학분석기능사", "일반기계기사", "건축기사",
    "토목기사", "식품안전기사", "대기환경기사", "수질환경기사", "산업안전산업기사",
    "조경기능사", "품질경영기사",
    #해마다 취득자가 많은 종목 (AI 순위와 상관없이 비교에 넣음)
    "지게차운전기능사", "굴착기운전기능사", "전기기능사", "전기기사", "전기산업기사", "한식조리기능사",
    "양식조리기능사", "산업안전기사", "건설안전기사", "소방설비기사(전기분야)", "소방설비기사(기계분야)",
    "공조냉동기계기능사", "에너지관리기능사", "용접기능사", "특수용접기능사", "자동차정비기능사",
    "네일미용사", "미용사(피부)", "컴퓨터응용선반기능사", "직업상담사2급", "빅데이터분석기사", "정보보안기사",
]

#경로 관련
GENRANK = os.environ.get("GENRANK_URL", "https://www.genrank.com/api/v2")
QNET = os.environ.get("QNET_URL", "http://openapi.q-net.or.kr/api/service/rest")
SCHEDULE = os.environ.get("SCHEDULE_URL", "https://apis.data.go.kr/B490007/qualExamSchd/getQualExamSchdList")
OUT = "data/data.json"                            #build.py가 읽는 파일 (Supabase 내용의 이번 주 스냅숏)
HISTORY = "data/history.json"                     #주차별 AI 순위 기록 (순위 변화 표시용)
CACHE = "qnet_cache.json"                         #큐넷 응답 저장 (한 달 1,000회 한도 절약, 저장소에 올리지 않음)


def need(name):
    value = os.environ.get(name, "").strip()      #키는 환경변수로만 받음
    if not value:
        sys.exit(f"환경변수 {name}가 없습니다. README의 실행 방법을 확인하세요.")
    return value


def fetch(url, headers=None):
    place = url.split("?")[0]                     #오류 문구에서 키가 든 부분은 빼고 표시
    for attempt in range(3):
        req = urllib.request.Request(url, headers={"User-Agent": "cert-radar/1.0", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=40) as res:
                return res.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            raise RuntimeError(f"요청 실패 {e.code}: {place}")
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:  #서버가 말없이 끊는 경우까지
            if attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            raise RuntimeError(f"연결 실패: {place} ({getattr(e, 'reason', e)})")


def tidy(name):
    return re.sub(r"\s+", "", name)               #띄어쓰기 차이 무시


def load(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def save(path, value):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=1)


#젠랭크 관련
def get_genrank(key):
    head, items, week, offset = {"Authorization": f"Bearer {key}"}, {}, "", 0
    while True:
        url = f"{GENRANK}/categories/{CATEGORY}/rankings?language=ko&limit=100&offset={offset}"
        res = json.loads(fetch(url, head))
        week = res.get("week_start", week)
        for r in res.get("rankings", []):
            items.setdefault(tidy(r["name"]), {"rank": r["rank"], "slug": r.get("slug"), "name": r["name"]})
        offset += 100
        if not res.get("rankings") or offset >= res.get("total", 0):
            break
    questions = []
    try:                                          #질문 목록은 없어도 사이트는 만들어짐
        res = json.loads(fetch(f"{GENRANK}/categories/{CATEGORY}/questions?language=ko", head))
        for q in res.get("questions", []):
            text = q.get("text") or q.get("question") or q.get("title")
            if text and q.get("status", "active") == "active":
                questions.append(text)
    except (RuntimeError, ValueError) as e:
        print(f"  질문 목록을 못 받음: {e}")
    return items, week, questions


#큐넷 관련
class Qnet:
    def __init__(self, key):
        self.key = key if "%" in key else urllib.parse.quote(key, safe="")  #인코딩 키와 디코딩 키 모두 허용
        self.cache = load(CACHE, {})

    def rows(self, path, **params):
        query = urllib.parse.urlencode(params)
        name = f"{path}?{query}"
        if name in self.cache:
            return self.cache[name]
        text = fetch(f"{QNET}/{path}?serviceKey={self.key}&ServiceKey={self.key}&{query}")
        root = ET.fromstring(text)
        error = root.findtext(".//returnAuthMsg") or root.findtext(".//errMsg")
        code = (root.findtext(".//resultCode") or "00").strip()
        if error or code not in ("00", "0", "0000", "03"):    #03은 자료 없음
            raise RuntimeError(f"큐넷 오류 ({path}): {error or root.findtext('.//resultMsg') or code}")
        found = [{c.tag: (c.text or "").strip() for c in item} for item in root.iter("item")]
        if found:
            self.cache[name] = found
            save(CACHE, self.cache)
        time.sleep(0.2)
        return found

    def codes(self):
        items = self.rows("InquiryListNationalQualifcationSVC/getList")
        #직무분야(중분류)가 있으면 같이 저장 (내 상황 필터에 씀)
        return {tidy(x["jmfldnm"]): (x["jmcd"], x["jmfldnm"], x.get("mdobligfldnm") or x.get("obligfldnm") or "")
                for x in items if x.get("jmcd")}

    def tech(self):
        #국가기술자격(기사·기능사 등) 종목 이름만, 취득자 통계가 있는 종류
        items = self.rows("InquiryListNationalQualifcationSVC/getList")
        order = {"기능사": 0, "기사": 1, "기능장": 2, "기술사": 3}
        items = sorted((x for x in items if x.get("qualgbcd") == "T" and x.get("jmcd")),
                       key=lambda x: order.get(x.get("seriesnm"), 9))
        return [tidy(x["jmfldnm"]) for x in items]

    def ages(self, code, year):
        return self.rows("InquiryRecpTotPtcondSVC/getTrendList",
                         baseYY=year, jmCD=code, trendDiv="02", pageNo=1, numOfRows=1000)


def decade(label):
    first = re.search(r"\d+", label)
    if not first:
        return None
    n = int(first.group())
    if re.search(r"이하|미만", label):           #'19세이하', '20세미만'은 10대로 봄
        return 10 if n <= 20 else None
    return min(n // 10 * 10, 80)                  #'20세~24세', '20대' 모두 20, 80세 넘으면 80대


OPEN_TOP = {}                                     #'60세이상'처럼 위가 열린 구간 (화면에 합산 안내)


def count(rows):
    groups = {}
    for r in rows:                                #같은 사람이 성별, 학력 등으로 반복 집계됨
        groups.setdefault(r.get("dtlTrendClsifNm", ""), []).append(r)
    if not groups:
        return None
    picked = groups.get("성별") or next(iter(groups.values()))  #한 가지 분류만 더해 중복 방지

    def num(r, key):
        return int((r.get(key) or "0").replace(",", "") or 0)

    ages, total = {}, 0
    for r in picked:
        total += num(r, "recvrCnt")
        label = r.get("trendDtlDivNm", "")
        d = decade(label)
        if d and "이상" in label:
            OPEN_TOP[f"{d}대"] = label
        if d in AGE_GROUPS:
            a = ages.setdefault(f"{d}대", {"recv": 0, "exam": 0, "pass": 0})
            a["recv"] += num(r, "recvrCnt")
            a["exam"] += num(r, "exameeCnt")
            a["pass"] += num(r, "passManCnt")
    for a in ages.values():
        a["share"] = round(a["recv"] / total * 100, 1) if total else None
        a["rate"] = round(a["pass"] / a["exam"] * 100, 1) if a["exam"] else None
    return {"ages": ages, "total": total}


def find_year(qnet, code):
    now = date.today().year
    for year in range(now - 1, now - 9, -1):      #지난해부터 거꾸로 자료가 있는 해를 찾음
        rows = qnet.ages(code, year)
        if rows:
            got = count(rows)
            if got and got["ages"]:
                return year
            labels = sorted({r.get("trendDtlDivNm", "") for r in rows})
            raise RuntimeError(f"{year}년 자료의 나이 구분을 읽지 못함: {labels}")
    raise RuntimeError("최근 8년 연령별 자료가 없습니다.")


#취득자 통계 관련 (국가자격취득자 현황: 월·지역·나이·성별·종목별 취득자 수)
ACQU = os.environ.get("ACQU_URL", "https://apis.data.go.kr/B490007/qualAcquPtcond/getQualAcquPtcond")
ACQU_CACHE = "acqu_cache.json"                    #연도별 합계 저장 (저장소에 올리지 않음)


class QuotaError(RuntimeError):
    pass


def acqu_page(key, year, page, rows=50, **filt):
    #한 번에 최대 50줄까지만 받을 수 있음
    enc = key if "%" in key else urllib.parse.quote(key, safe="")
    query = urllib.parse.urlencode({"numOfRows": rows, "pageNo": page, "dataFormat": "json",
                                    "acquYy": year, "qualgbCd": "T", **filt})
    try:
        text = fetch(f"{ACQU}?serviceKey={enc}&{query}")
    except RuntimeError as e:
        if "429" in str(e):
            raise QuotaError("오늘 호출 한도를 다 씀")
        raise
    if "LIMITED_NUMBER" in text:
        raise QuotaError("오늘 호출 한도를 다 씀")
    body = json.loads(text)
    head = body.get("header", {})
    if str(head.get("resultCode", "00")) == "22":
        raise QuotaError("오늘 호출 한도를 다 씀")
    if str(head.get("resultCode", "00")) not in ("00", "0", "03"):
        raise RuntimeError(f"취득자 통계 오류: {head.get('resultMsg')}")
    b = body.get("body", {})
    items = b.get("items") or []
    if isinstance(items, dict):
        items = items.get("item", [])
    if isinstance(items, dict):
        items = [items]
    return items, int(b.get("totalCount") or 0)


def acqu_year(key):
    #지난해부터 거꾸로 자료가 있는 가장 최근 해
    now = date.today().year
    #최근 해는 기능사만 먼저 올라오고 기사는 늦게 채워짐 → 기사(정보처리기사)까지 있는 해만 씀
    try:
        return probe_year(key, now)
    except QuotaError:                            #한도에 걸리면 이미 받아 둔 가장 최근 해를 씀
        cache = load(ACQU_CACHE, {})
        got = sorted(int(y) for y, v in cache.items() if (v.get("1320") or {}).get("total"))
        if got:
            return got[-1]
        raise


def probe_year(key, now):
    for year in range(now - 1, now - 8, -1):
        _, gisa = acqu_page(key, year, 1, rows=1, jmCd="1320")
        _, gineung = acqu_page(key, year, 1, rows=1, jmCd="7875")
        if gisa and gineung:
            return year
        if gineung:
            print(f"  {year}년은 기사 등급 자료가 아직 없어 건너뜀")
    raise RuntimeError("기사·기능사 취득자 통계가 모두 있는 해를 찾지 못했습니다.")


def acqu_cert(key, year, code, name, cache):
    #한 종목의 나이대별 취득자 합계 (받은 종목은 acqu_cache.json에 남겨 다시 받지 않음)
    slot = cache.setdefault(str(year), {})
    if code in slot:
        return slot[code]
    rows = []
    for filt in ({"jmCd": code}, {"jmNm": name}):
        items, total = acqu_page(key, year, 1, **filt)
        if total:
            rows = list(items)
            for page in range(2, (total + 49) // 50 + 1):
                more, _ = acqu_page(key, year, page, **filt)
                rows += more
                time.sleep(0.05)
            break
    ages = {}
    for r in rows:
        if r.get("jmCd") and r["jmCd"] != code and r.get("jmNm") != name:
            continue
        d = decade(r.get("ageGrupNm", "") or "")
        if d not in AGE_GROUPS:
            continue
        label = f"{d}대"
        if "이상" in (r.get("ageGrupNm") or ""):
            OPEN_TOP[label] = r["ageGrupNm"]
        ages[label] = ages.get(label, 0) + int(r.get("acquCnt") or 0)
    total_n = sum(ages.values())
    got = {"total": total_n, "ages": {a: {"recv": n, "exam": 0, "pass": 0, "rate": None,
                                          "share": round(n / total_n * 100, 1) if total_n else None}
                                      for a, n in ages.items()}}
    slot[code] = got
    save(ACQU_CACHE, cache)
    return got


#시험일정 관련 (응답 형식이 확인되지 않아 이름이 비슷한 항목을 찾아 읽음)
def get_schedule(key, code, year):
    query = urllib.parse.urlencode({"pageNo": 1, "numOfRows": 50, "dataFormat": "json",
                                    "implYy": year, "qualgbCd": "T", "jmCd": code})
    enc = key if "%" in key else urllib.parse.quote(key, safe="")
    text = fetch(f"{SCHEDULE}?serviceKey={enc}&{query}")
    try:
        body = json.loads(text)
    except ValueError:
        raise RuntimeError("시험일정 응답이 JSON이 아님")
    items = body.get("body", body.get("response", {}).get("body", {})).get("items", [])
    if isinstance(items, dict):
        items = items.get("item", [])
    if isinstance(items, dict):
        items = [items]

    def pick(row, *words):
        for k, v in row.items():
            if all(w in k.lower() for w in words) and v:
                s = re.sub(r"\D", "", str(v))[:8]
                if len(s) == 8:
                    return f"{s[:4]}-{s[4:6]}-{s[6:]}"
        return None

    out = []
    for row in items:
        item = {"round": row.get("description") or row.get("implSeqNm") or f"{year}년 {row.get('implSeq', '')}회",
                "recv_start": pick(row, "doc", "reg", "start"), "recv_end": pick(row, "doc", "reg", "end"),
                "exam_start": pick(row, "doc", "exam", "start"), "exam_end": pick(row, "doc", "exam", "end"),
                "result": pick(row, "doc", "pass")}
        if item["recv_start"] or item["exam_start"]:
            out.append(item)
    return out


#Supabase 관련
def db_stats(year):
    found = {}
    for r in db.select("age_stats", year=f"eq.{year}"):
        c = found.setdefault(r["code"], {"ages": {}, "total": r["total"]})
        rate = round(r["pass"] / r["exam"] * 100, 1) if r["exam"] else None
        share = round(r["recv"] / r["total"] * 100, 1) if r["total"] else None
        c["ages"][r["age"]] = {"recv": r["recv"], "exam": r["exam"], "pass": r["pass"], "share": share, "rate": rate}
    return found


def db_history():
    rows = db.select("ai_ranks", select="week,name,rank", order="week.desc")
    history = {}
    for r in rows:
        history.setdefault(r["week"], {})[tidy(r["name"])] = r["rank"]
    return dict(sorted(history.items())[-8:])     #최근 8주만 사용


def db_stats_save(year, stats_new):
    rows = [{"year": year, "code": code, "age": age, "recv": a["recv"], "exam": a["exam"], "pass": a["pass"],
             "total": got["total"]} for code, got in stats_new.items() for age, a in got["ages"].items()]
    if rows:
        db.upsert("age_stats", rows, "year,code,age")


def db_save(week, year, questions, certs, stats_new):
    db.upsert("certs", list({c["name"]: {"name": c["name"], "code": c["code"]} for c in certs}.values()), "name")
    db.upsert("ai_ranks", list({c["name"]: {"week": week, "name": c["name"], "rank": c["ai_rank"], "slug": c["ai_slug"]}
                                for c in certs if c["ai_rank"] is not None}.values()), "week,name")
    sched = list({(c["code"], s["round"]): {"code": c["code"], **s}
                  for c in certs if c["code"] for s in c["schedule"]}.values())  #같은 회차가 두 번 오면 하나만
    if sched:
        db.upsert("schedules", sched, "code,round")
    db.insert("runs", {"ok": True, "week": week, "stat_year": year, "questions": questions,
                       "message": f"{len(certs)}개 저장, 취득 통계 {len(stats_new)}개"})


def main():
    genrank, data_key = need("GENRANK_API_KEY"), need("DATA_GO_KR_KEY")
    use_db = db.enabled()
    print("저장소: " + ("Supabase" if use_db else "JSON 파일 (SUPABASE_URL, SUPABASE_SECRET_KEY가 없음)"))
    old = load(OUT, {})
    try:
        print("1) 젠랭크 순위")
        ranks, week, questions = get_genrank(genrank)
        print(f"  {len(ranks)}개, 측정 주 {week}")

        print("2) 큐넷 종목과 맞추기")
        qnet = Qnet(data_key)
        codes = qnet.codes()
        names = [n for n in ranks if n in codes]
        names += [tidy(n) for n in EXTRA if tidy(n) in codes and tidy(n) not in names]
        missing = [n for n in EXTRA if tidy(n) not in codes]
        if missing:
            print(f"  이름을 못 찾아 건너뜀: {', '.join(missing)}")
        ai_only = [n for n in ranks if n not in codes][:30]   #큐넷 통계가 없는 AI 추천 (컴활 등)
        first = len(names)
        names += [n for n in qnet.tech() if n in codes and n not in names]  #나머지 국가기술자격 전부
        print(f"  비교할 종목 {len(names)}개 (AI 순위·주요 종목 {first}개 + 나머지 국가기술자격)")

        print("3) 나이대별 취득자 통계")
        year = acqu_year(data_key)
        known = db_stats(year) if use_db else {}  #DB에 이미 있는 종목은 다시 부르지 않음
        cache = load(ACQU_CACHE, {})
        print(f"  {year}년 자료 사용, 저장된 통계 {len(known)}개, 새로 받을 종목 {len([n for n in names if codes[n][0] not in known])}개 (몇 분 걸릴 수 있음)")
        stats, stats_new = dict(known), {}
        stopped = None
        for i, n in enumerate(names, 1):
            code = codes[n][0]
            if code in stats:
                continue
            try:
                stats[code] = acqu_cert(data_key, year, code, codes[n][1], cache)
            except QuotaError:
                stopped = i
                break
            except RuntimeError as e:             #한 종목이 실패해도 나머지는 계속
                print(f"    {codes[n][1]} 건너뜀: {e}")
                continue
            if stats[code]["ages"]:
                stats_new[code] = stats[code]
            if i % 25 == 0:
                print(f"    {i}/{len(names)}개")
                if use_db:
                    db_stats_save(year, stats_new)
        if use_db:
            db_stats_save(year, stats_new)
        if stopped:
            print(f"  오늘 호출 한도에 걸려 {stopped - 1}/{len(names)}개까지 받음. 내일 다시 실행하면 이어서 받습니다.")
        names = [n for n in names if codes[n][0] in stats]
        empty = [codes[n][1] for n in names if not stats[codes[n][0]]["ages"]]
        if empty:
            print(f"  {year}년 취득자가 없는 종목 {len(empty)}개 (시행 안 했거나 폐지된 종목 등)")
        names = [n for n in names if stats[codes[n][0]]["ages"] or n in ranks]  #취득자 0명은 목록에서 뺌

        history = db_history() if use_db else load(HISTORY, {})
        history[week] = {n: v["rank"] for n, v in ranks.items()}
        history = dict(sorted(history.items())[-8:])

        certs, sched_fail, misses, this = [], 0, 0, date.today().year
        before = {c["code"]: c["schedule"] for c in old.get("certs") or [] if c.get("code")}
        for n in names:
            code, title, field = codes[n]
            got = stats.get(code) or {"ages": {}, "total": 0}
            schedule = before.get(code, [])
            if misses < 5:                        #연달아 막히면 더 부르지 않고 지난번 일정을 씀
                try:
                    got_s = []
                    for y in ([this, this + 1] if date.today().month >= 11 else [this]):
                        got_s += get_schedule(data_key, code, y)
                    schedule, misses = got_s or schedule, 0
                except (RuntimeError, ValueError, KeyError, AttributeError):
                    misses, sched_fail = misses + 1, sched_fail + 1
            else:
                sched_fail += 1
            g = ranks.get(n, {})
            certs.append({"code": code, "name": title, "ai_rank": g.get("rank"), "ai_slug": g.get("slug"),
                          "ai_trend": [{"week": w, "rank": h.get(n)} for w, h in history.items()],
                          "ages": got["ages"], "total": got["total"], "schedule": schedule, "field": field})
        for n in ai_only:
            g = ranks[n]
            certs.append({"code": None, "name": g["name"], "ai_rank": g["rank"], "ai_slug": g.get("slug"),
                          "ai_trend": [{"week": w, "rank": h.get(n)} for w, h in history.items()],
                          "ages": {}, "total": 0, "schedule": []})
        if sched_fail:
            print(f"  시험일정을 못 받은 종목 {sched_fail}개 (사이트에는 큐넷 링크로 표시)")

        if use_db:
            db_save(week, year, questions, certs, stats_new)
            print(f"Supabase 저장: 자격증 {len(certs)}개, 취득 통계 {len(stats_new)}개")
        else:
            save(HISTORY, history)
        save(OUT, {"source": "live", "measure": "acquired", "week": week, "stat_year": year, "questions": questions,
                   "ai_total": len(ranks), "age_groups": [f"{a}대" for a in AGE_GROUPS],
                   "age_notes": {k: f"{v} 합산" for k, v in OPEN_TOP.items()},
                   "updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
                   "error": None, "certs": certs})
        print(f"저장: {OUT} ({len(certs)}개)")
    except (RuntimeError, ValueError, KeyError, ET.ParseError) as e:
        if use_db:
            try:
                db.insert("runs", {"ok": False, "message": str(e)[:500]})
            except RuntimeError:
                pass
        if old.get("certs"):                      #실패하면 지난 데이터를 지키고 화면에 알림
            old["error"] = f"{date.today()} 갱신 실패: {e}"
            save(OUT, old)
            print(f"갱신 실패, 지난 데이터를 유지합니다: {e}")
        else:
            sys.exit(f"갱신 실패: {e}")


if __name__ == "__main__":
    main()
