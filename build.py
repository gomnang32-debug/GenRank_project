import hashlib
import html
import json
import math
import re
import check
import os
import shutil
import urllib.parse
from datetime import date

#설정 관련
SITE_URL = (os.environ.get("SITE_URL") or "https://gomnang32-debug.github.io/GenRank_project").rstrip("/")  #배포 주소
PEER_TOP = 10                                     #나이대 취득 상위 몇 개를 채점할지
MIN_N = 10                                        #이보다 적으면 '자료 부족' (판단에서 뺌)
SMALL_N = 30                                      #이보다 적으면 '표본 적음' 표시
LIST_MAX = 60                                     #나이대 목록에 넣을 최대 개수 (나머지는 검색·상세에서)
SHOW = 11                                         #처음에 보여 줄 카드 수
INDEX_CUT = 1.3                                   #평균 대비 이 배수 이상이면 '평균의 N배' 표시
GENRANK_PAGE = "https://www.genrank.com/ko-kr/c/activities-learning"
QNET_PAGE = "https://www.q-net.or.kr/"
SELF_CHECK = "https://www.q-net.or.kr/crf006.do?id=crf00603"   #응시자격별 안내
OUT = "site"
ALL = "전체"

#글자 관련
TITLE = "자격증 레이더"
TAGLINE = "AI가 주목한 자격증, 사람들은 실제로 무엇을 땄을까?"
AI_NOTE = ("AI 언급 순위는 GenRank.com '학습 및 스킬 개발' 분야에서 여러 AI 답변에 자주 등장한 순서이며, AI가 추천했다는 뜻은 아닙니다. "
           "이 분야 질문은 직장인·중장년 대상입니다.")


def esc(s):
    return html.escape(str(s), quote=True)


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def add_rounds(data):
    #공공데이터에 내년 정기시험이 아직 없으면 시행계획 공고의 날짜로 채움. 올해 그 회차를 시행한 종목만, 상시시험은 뺌
    plan = load_json("data/rounds.json")
    data["rounds"] = plan
    for c in data["certs"]:
        now = [s for s in c["schedule"] if f"({data_year(plan)}년도" in s["round"]]
        kind = "기능사" if any("기능사 (" in s["round"] for s in now) else "기사" if any("자격 기사 (" in s["round"] for s in now) else None
        nos = {int(m.group(1)) for s in now if (m := re.search(r"제(\d+)회", s["round"]))}
        c["always"] = len(nos) > 4
        if not kind or c["always"] or tidy(c["name"]) in plan["skip"] or any(f"({plan['year']}년도" in s["round"] for s in c["schedule"]):
            continue
        c["schedule"] = c["schedule"] + [{"round": f"국가기술자격 {kind} ({plan['year']}년도 제{x['no']}회)", **{k: v for k, v in x.items() if k != "no"}}
                                         for x in plan[kind] if x["no"] in nos]


def data_year(plan):
    return plan["year"] - 1


def load_data():
    path = "data/data.json"
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    has = lambda a: any(c["code"] and recv(c, a) >= MIN_N for c in data["certs"])
    data["age_out"] = [a for a in data["age_groups"] if not has(a)]
    data["age_groups"] = [a for a in data["age_groups"] if has(a)]
    #내용이 바뀌면 주소도 바뀌어 브라우저가 옛 화면 파일을 쓰지 않음
    mark = hashlib.md5(data["updated"].encode())
    for name in ("static/style.css", "static/more.css", "static/app.js", "check.py", "data/rounds.json"):
        with open(name, "rb") as f:
            mark.update(f.read())
    if os.path.exists("data/genrank.json"):
        with open("data/genrank.json", encoding="utf-8") as f, open("data/answers.json", encoding="utf-8") as g:
            text = f.read() + g.read()
        mark.update(text.encode())
        link_answers(data, load_json("data/genrank.json"))
        data["week"] = max(data["week"], load_json("data/genrank.json")["weeks"][-1])   #AI 데이터만 먼저 갱신된 주도 맞게 표시
    data["ver"] = mark.hexdigest()[:8]
    add_rounds(data)
    data["said"] = said(data)
    return data


def span(data):
    a = data["age_groups"]
    return f"{a[0]}부터 {a[-1]}까지"


def who(age):
    return age


def people(age):
    return "사람들이" if age == ALL else f"{age}가"


def josa(word, a, b):
    #받침 있으면 a, 없으면 b (예: 20대가, 전 연령이)
    ch = word[-1]
    if "가" <= ch <= "힣":
        return a if (ord(ch) - 0xAC00) % 28 else b
    return b


#AI 답변 관련 (GenRank.com 질문별·AI별 집계)
WORK, MID = "learning-best-general", "learning-best-general-2"
QNAME = {WORK: "직장인 질문", MID: "중장년 질문", "both": "두 질문"}
AIS = [("chatgpt", "ChatGPT", "openai/"), ("claude", "Claude", "anthropic/"), ("gemini", "Gemini", "google/"),
       ("google", "구글 AI 개요", "serpapi/google-ai-overview"), ("naver", "네이버 AI 브리핑", "serpapi/naver-ai-overview"),
       ("navertab", "네이버 AI 탭", "serpapi/naver-ai-mode")]


def tidy(name):
    return re.sub(r"\s+", "", name)


def question_of(age):
    #10~30대는 직장인 질문, 40대부터는 중장년 질문, 전체는 둘 다
    return "both" if age == ALL else MID if int(age[:2]) >= 40 else WORK


def link_answers(data, g):
    #질문과 AI마다 자격증을 줄 세움. 점수는 GenRank.com이 공개한 식: 가중치 × 나온 비율 × 1/(1+log10(평균 순서))
    qs = {q["slug"]: q for q in g["questions"] if q["slug"] in (WORK, MID)}
    by, slugs, names = {}, {}, {}
    for slug, q in qs.items():
        weight = {m["id"]: m.get("weight") or 0 for m in q["models"]}
        for c in q["cells"]:
            who_ai = next((k for k, _, pre in AIS if c["ai"].startswith(pre)), None)
            info = q["names"].get(c["id"])
            if not who_ai or not info or not c["mentions"]:
                continue
            n = tidy(info["name"])
            names[n], slugs[n] = info["name"], info.get("slug")
            point = c["mentions"] / (q["trials"].get(c["ai"]) or 1) / (1 + math.log10(max(c["mean"] or 10, 1)))
            for ai, w in ((who_ai, 1), ("all", weight.get(c["ai"], 0))):
                for k in (slug, "both"):
                    slot = by.setdefault((k, ai), {}).setdefault(n, [0, 0])
                    slot[0] += w * point
                    slot[1] += c["mentions"]
    data["answers"] = {k: {n: (i, v[1]) for i, (n, v) in enumerate(sorted(got.items(), key=lambda x: (-x[1][0], x[0])), 1)}
                       for k, got in by.items()}
    data["asked"] = [{"slug": s, "text": qs[s]["text"], "from": qs[s]["from"], "to": qs[s]["to"],
                      "trials": {k: next((t for m, t in qs[s]["trials"].items() if m.startswith(pre)), 0) for k, _, pre in AIS}}
                     for s in (WORK, MID) if s in qs]
    #측정 방법이 크게 바뀐 주(앞자리 버전이 다름)와는 순위를 견줄 수 없어 뺌
    major = lambda w: (g["versions"].get(w) or "").split(".")[0]
    weeks = [w for w in g["weeks"] if major(w) == major(g["weeks"][-1])]
    coding = {e["name"] for q in g["questions"] if q["slug"] not in qs for e in q["names"].values()}
    data["moves"] = {"weeks": weeks, "trend": {n: t for n, t in g["trend"].items() if n not in coding}}
    seen = set()
    for c in data["certs"]:
        seen.add(tidy(c["name"]))
        c["ai_slug"] = slugs.get(tidy(c["name"])) or c.get("ai_slug")
    data["certs"] = [c for c in data["certs"] if c["code"]]
    data["certs"] += [{"code": None, "name": names[n], "ai_slug": slugs[n], "ages": {}, "total": 0, "schedule": []}
                      for n in names if n not in seen or not any(tidy(c["name"]) == n for c in data["certs"])]
    for c in data["certs"]:
        c["ai_rank"] = data["answers"][("both", "all")].get(tidy(c["name"]), (None,))[0]
    data["ai_total"] = len(data["answers"][("both", "all")])


def view(data, age, ai="all", q=None):
    #나이대에 맞는 질문의 AI 순위를 입힌 자료
    got = data["answers"].get((q or question_of(age), ai), {})
    return dict(data, certs=[dict(c, ai_rank=got.get(tidy(c["name"]), (None,))[0]) for c in data["certs"]], ai_total=len(got))


#숫자 관련
def recv(c, age):
    if age == ALL:
        return c.get("total") or 0
    return (c["ages"].get(age) or {}).get("recv") or 0


def baselines(data):
    #나이대가 전체 취득에서 차지하는 평균 비중 (배수 계산의 기준)
    total = sum(c.get("total") or 0 for c in data["certs"])
    out = {}
    for age in data["age_groups"]:
        s = sum(recv(c, age) for c in data["certs"])
        out[age] = s / total if total else None
    return out


def index_of(c, age, base):
    if age == ALL or not base.get(age) or not c.get("total"):
        return None
    return recv(c, age) / c["total"] / base[age]


def ranking(data, age):
    #자료 부족(MIN_N 미만)은 순위에서 뺌
    rows = [c for c in data["certs"] if c["code"] and recv(c, age) >= MIN_N]
    rows.sort(key=lambda c: recv(c, age), reverse=True)
    return rows, {c["name"]: i for i, c in enumerate(rows, 1)}


def ai_in(c):
    #최근 4주 동안 AI 답변에 한 번이라도 나왔는지
    return c["ai_rank"] is not None


def analyse(data, age):
    rows, rank = ranking(data, age)
    top = rows[:PEER_TOP]
    hits = [c for c in top if ai_in(c)]
    missed = [c for c in top if not ai_in(c)]
    ai_only = sorted([c for c in data["certs"] if ai_in(c) and c["code"] and rank.get(c["name"], 999) > PEER_TOP
                      and recv(c, age) >= MIN_N], key=lambda c: c["ai_rank"])
    thin = [c for c in data["certs"] if c["code"] and 0 < recv(c, age) < MIN_N]
    return {"rows": rows, "rank": rank, "top": top, "hits": hits, "missed": missed,
            "ai_only": ai_only, "thin": thin}


def ai_text(c, total):
    return f"AI 언급 {c['ai_rank']}위" if c["ai_rank"] else "AI 답변에 없음"


def gr_link(c):
    if c.get("ai_slug"):
        return f"https://www.genrank.com/ko-kr/e/{urllib.parse.quote(c['ai_slug'])}"
    return GENRANK_PAGE


def q_link(q):
    #질문 페이지 (두 질문이면 분야 페이지)
    return GENRANK_PAGE if q == "both" else f"https://www.genrank.com/ko-kr/q/{q}"


def week_of(data):
    return f"{int(data['week'][5:7])}월 {int(data['week'][8:])}일 측정 주"


def source(data, q):
    #AI 데이터 옆에 붙는 출처: 원본 질문 페이지와 측정 주
    return f"<a class='srcq' href='{q_link(q)}'>출처: GenRank.com {QNAME[q]}</a>, {week_of(data)}"


def age_page(age):
    return f"age/{'all' if age == ALL else age[:2]}.html"


#공통 틀 관련
FONTS = ("<link rel='preconnect' href='https://cdn.jsdelivr.net' crossorigin>"
         "<link rel='stylesheet' href='https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css'>")

ICON = {  #선 아이콘 (이모지 대신)
    "grid": "<path d='M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z'/>",
    "mark": "<path d='M6 3h12v18l-6-4-6 4z'/>",
    "sheet": "<circle cx='7' cy='7' r='2.5'/><circle cx='17' cy='7' r='2.5'/><circle cx='7' cy='17' r='2.5'/><circle cx='17' cy='17' r='2.5'/>",
    "info": "<circle cx='12' cy='12' r='9'/><path d='M12 11v6M12 7.5v.5'/>",
    "moon": "<path d='M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z'/>",
    "search": "<circle cx='11' cy='11' r='6.5'/><path d='M16 16l4.5 4.5'/>",
    "cards": "<path d='M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z'/>",
    "list": "<path d='M4 6h16M4 12h16M4 18h16'/>",
    "cal": "<rect x='3.5' y='5' width='17' height='15' rx='2'/><path d='M3.5 10h17M8 3v4M16 3v4'/>",
    "back": "<path d='M15 5l-7 7 7 7'/>",
    "find": "<circle cx='10' cy='10' r='6'/><path d='M14.5 14.5L20 20M8 10h4M10 8v4'/>",
    "vs": "<rect x='3.5' y='5' width='7' height='14' rx='1.5'/><rect x='13.5' y='5' width='7' height='14' rx='1.5'/>",
}


def svg(name):
    return (f"<svg viewBox='0 0 24 24' width='20' height='20' fill='none' stroke='currentColor' "
            f"stroke-width='1.7' stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'>{ICON[name]}</svg>")


OG = set()  #공유 그림을 만든 자격증 코드


def page(title, desc, path, body, data, now, noindex=False, og=None):
    robots = "<meta name='robots' content='noindex'>" if noindex else ""
    url = f"{SITE_URL}/{path}"
    root = "../" * path.count("/")
    #첫 화면과 학력별 쪽은 style.css만, 나머지 쪽은 more.css까지 읽음
    more = "" if path == "index.html" or path.startswith("who/") else f'<link rel="stylesheet" href="{root}more.css?v={data["ver"]}">'
    nav = [("index.html", "grid", "처음"), ("index.html#omit", "info", "AI가 빠뜨린 말"), ("age/20.html", "sheet", "또래 순위"),
           ("age/20.html#situ", "find", "맞춤 찾기"), ("index.html#about", "list", "데이터 기준"),
           ("compare.html", "vs", "두 개 비교"), ("saved.html", "mark", "보관함")]
    side = "".join(f"<a href='{root}{h}'{' class=on aria-current=page' if h == now else ''}>{svg(i)}<span>{t}</span>"
                   f"{'<b id=savedCount></b>' if h == 'saved.html' else ''}</a>" for h, i, t in nav)
    return f"""<!doctype html>
<html lang="ko"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}">{robots}
<link rel="canonical" href="{esc(url)}">
<meta property="og:type" content="website"><meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{SITE_URL}/{og or 'og.png'}"><meta name="twitter:card" content="summary_large_image">
<script>try{{if(localStorage.getItem('cert-radar-theme')==='dark')document.documentElement.dataset.theme='dark'}}catch(e){{}}</script>
{FONTS}<link rel="stylesheet" href="{root}style.css?v={data['ver']}">{more}
</head><body data-ver="{data['ver']}" data-week="{week_of(data)}" data-built="{esc(data['updated'][:10])}">
<header class="bar"><div class="barin">
<a class="brand" href="{root}index.html"><svg viewBox='0 0 24 24' width='24' height='24' fill='none' stroke='currentColor' stroke-width='1.8' stroke-linecap='round' aria-hidden='true'><circle cx='12' cy='12' r='8.5' opacity='.45'/><circle cx='12' cy='12' r='4.5' opacity='.7'/><path d='M12 12L18 6'/><circle cx='15.5' cy='8.5' r='1.6' fill='currentColor' stroke='none'/></svg>{TITLE}</a>
<nav aria-label="메뉴">{side}</nav>
<button class="theme" type="button" aria-label="어두운 화면 켜기·끄기">{svg('moon')}</button></div></header>
<main>{body}</main>
<footer><p>AI 언급 순위 출처: <a href="{GENRANK_PAGE}">GenRank.com</a> {esc(data['week'])} 측정 주</p>
<p>실제 취득 한국산업인력공단 국가자격취득자 현황 {esc(data['stat_year'])}년</p><p><a href="https://github.com/gomnang32-debug/GenRank_project">GitHub에서 코드 보기</a></p></footer>
<script src="{root}app.js?v={data['ver']}"></script></body></html>"""


#카드 관련
def grade(name):
    #검색용 등급·분야 이름
    for g in ("기능장", "기술사", "산업기사", "기능사", "기사"):
        if name.endswith(g):
            return g
    return "서비스 분야"


def ai_label(c, total):
    return f"{c['ai_rank']}위" if c["ai_rank"] else "없음"


def gap_view(c, p, total, n_rows):
    #AI 언급 순위와 실제 취득 순위를 한 줄 위에 점 두 개로 (로그 눈금, 1위가 왼쪽)
    top = max(total, n_rows, 2) + 1
    pos = lambda k: round(math.log(k) / math.log(top) * 100, 1)
    ai = c["ai_rank"]
    if ai is None:
        verdict = ""
    elif ai - p >= 10:
        verdict = "취득 순위보다 낮음"
    elif p - ai >= 10:
        verdict = "취득 순위보다 높음"
    else:
        verdict = "취득 순위와 비슷"
    dot = f"<i class='d ai' style='left:{pos(ai)}%'></i>" if ai else ""
    lo, hi = sorted((pos(p), pos(ai))) if ai else (0, 0)
    link = f"<i class='ln' style='left:{lo}%;width:{round(hi - lo, 1)}%'></i>" if ai else ""
    label = f"<a class='srcn' href='{esc(gr_link(c))}'>AI 언급 <b class='num'>{ai}위</b></a>" if ai else "AI 언급 <b>없음</b>"
    return (f"<div class='gap{'' if ai_in(c) else ' low'}'><div class='track' aria-hidden='true'>{link}<i class='d real' style='left:{pos(p)}%'></i>{dot}</div>"
            f"<p><span>{label}</span><span class='gv'>{verdict}</span></p></div>")


def card(c, age, r, base, total, data):
    n = recv(c, age)
    p = r["rank"][c["name"]]
    gap = (c["ai_rank"] or total + 1) - p
    cap = f"{data['stat_year']}년 {who(age)} 취득자"
    idx = index_of(c, age, base)
    if n < SMALL_N:
        cap += " · 표본 적음"
    elif idx and idx >= INDEX_CUT:
        cap = f"취득자 · {age} 비중이 평균의 {idx:.1f}배"
    return (f"<li class='card{' first' if p == 1 else ' top' if p <= 3 else ''}' data-name='{esc(c['name'])} {grade(c['name'])} {esc(field_of(c))}' "
            f"data-gap='{gap}' data-peer='{p}' data-ai='{c['ai_rank'] or 9999}'>"
            f"<div class='ctop'><span class='rk num'>{p}<small>위</small></span>"
            f"<button class='save' data-code='{esc(c['code'])}' aria-pressed='false' aria-label='{esc(c['name'])} 보관함에 넣기'></button></div>"
            f"<a class='cname' href='cert/{esc(c['code'])}.html'>{esc(c['name'])}</a>"
            f"<p class='bignum num'>{n:,}<small>명</small></p><p class='bigcap'>{cap}</p>"
            f"{gap_view(c, p, total, len(r['rows']))}</li>")


def bubbles(top):
    marks = "".join(f"<i class='{'on' if ai_in(c) else ''}' title='취득 {i}위 {esc(c['name'])}'></i>"
                    for i, c in enumerate(top, 1))
    return f"<span class='marks' aria-hidden='true'>{marks}</span>"


def when_note(data):
    return (f"<p class='when'>AI 언급 순위는 {esc(data['week'][:4])}년 {int(data['week'][5:7])}월 {int(data['week'][8:])}일 측정 주 기준이고, "
            f"실제 취득은 {esc(data['stat_year'])}년 통계입니다. 두 데이터의 시점이 다르니 참고로 봐 주세요.</p>")


def pick_list(items, age, total, r, main):
    #main: 크게 보여 줄 순위 (real 또는 ai)
    out = ""
    for c in items[:3]:
        real = f"<span class='pr{' main' if main == 'real' else ''}'><small>실제 취득</small><b class='num'>{r['rank'][c['name']]}위</b></span>"
        ai = f"<span class='pr{' main' if main == 'ai' else ''}'><small>AI 언급</small><b class='num'>{ai_label(c, total)}</b></span>"
        out += (f"<li><a href='cert/{esc(c['code'])}.html'><span class='pn'><b>{esc(c['name'])}</b>"
                f"<small class='num'>{recv(c, age):,}명 취득</small></span>{real + ai if main == 'real' else ai + real}</a></li>")
    return out


def slope(data, age, r):
    #왼쪽은 실제 취득 1~10위, 오른쪽은 같은 자격증을 AI 언급 순위대로 다시 세운 것. 선이 둘을 잇는다
    top = r["top"]
    right = sorted(top, key=lambda c: (c["ai_rank"] is None, c["ai_rank"] or 0))
    spot = {c["name"]: i for i, c in enumerate(right)}
    lines = "".join(f"<line x1='0' y1='{i * 2 + 1}' x2='100' y2='{spot[c['name']] * 2 + 1}' class='{'on' if ai_in(c) else 'off'}'/>"
                    for i, c in sorted(enumerate(top), key=lambda x: ai_in(x[1])))
    left = "".join(f"<li class='{'on' if ai_in(c) else 'off'}'><a href='cert/{esc(c['code'])}.html'><b class='num'>{i}</b>"
                   f"<span>{esc(c['name'])}</span></a><span class='sr'>AI 언급 {ai_label(c, data['ai_total'])}</span></li>"
                   for i, c in enumerate(top, 1))
    rt = "".join(f"<li class='{'on' if ai_in(c) else 'off'}'>{f"<a href='{esc(gr_link(c))}'>" if ai_in(c) else ''}<b class='num'>{c['ai_rank'] or '없음'}</b><span>{esc(c['name'])}</span>{'</a>' if ai_in(c) else ''}</li>" for c in right)
    return (f"<div class='slope'><div class='sb'><div><p class='sh'>실제로 많이 딴 순위</p><ol>{left}</ol></div>"
            f"<svg viewBox='0 0 100 {len(top) * 2}' preserveAspectRatio='none' style='--n:{len(top)}' aria-hidden='true'>{lines}</svg>"
            f"<div><p class='sh'>AI 답변 속 순위</p><ul aria-label='AI 답변 속 순위, 누르면 GenRank.com 원본'>{rt}</ul></div></div>"
            f"<p class='sl'><i class='on'></i>AI 답변에 나옴<i class='off'></i>나오지 않음</p><p class='srcl'>{source(data, question_of(age))}</p></div>")


def verdict(data, age, r):
    #첫 화면 왼쪽: 겹친 수와 한 줄 결론
    n, hit = len(r["top"]), len(r["hits"])
    if not n:
        return f"<p class='say'>{who(age)} 취득 통계가 부족해 비교하지 않았습니다.</p>"
    miss = ""
    if r["missed"]:
        c = r["missed"][0]
        tail = f"{QNAME[question_of(age)]}의 AI 답변에는 없습니다"
        miss = (f"<p class='missed'><a href='cert/{esc(c['code'])}.html'>{esc(c['name'])}</a>{josa(c['name'], '은', '는')} "
                f"{who(age)} 취득 {r['rank'][c['name']]}위(<span class='num'>{recv(c, age):,}</span>명)이지만 {tail}.</p>"
                f"<div class='next'><button class='btn save' data-code='{esc(c['code'])}' aria-pressed='false'>보관함에 넣기</button>"
                f"<a class='btn ghost' href='cert/{esc(c['code'])}.html'>취득자·시험 일정 보기</a></div>")
    return (f"<div class='score'><p class='big num'>{hit}<small>/{n}</small></p>"
            f"<p class='say'>{people(age)} 가장 많이 딴 자격증 {n}개 중 {hit}개가 AI 답변에 나왔습니다.</p></div>{miss}")


def compare(data, age, r):
    total = data["ai_total"]
    out = ""
    if r["missed"]:
        out += (f"<section class='box'><h2>{'또래는' if age != ALL else '사람들은'} 많이 땄는데 AI는 말하지 않은 자격증</h2>"
                f"<p class='rule'>{who(age)} 취득 {PEER_TOP}위 안, {QNAME[question_of(age)]}의 최근 4주 AI 답변에 없음<br>{source(data, question_of(age))}</p>"
                f"<ul class='picks'>{pick_list(r['missed'], age, total, r, 'real')}</ul></section>")
    if r["ai_only"]:
        out += (f"<section class='box'><h2>AI는 말했는데 {'또래는' if age != ALL else '사람들은'} 덜 딴 자격증</h2>"
                f"<p class='rule'>{QNAME[question_of(age)]}의 AI 답변에 나왔지만 {who(age)} 취득은 {PEER_TOP}위 밖<br>{source(data, question_of(age))}</p>"
                f"<ul class='picks'>{pick_list(r['ai_only'], age, total, r, 'ai')}</ul></section>")
    return f"<div class='duo'>{out}</div>" if out else ""


def split_none(items):
    cert, study = [], []
    for c in items:
        (cert if any(k in c["name"] for k in ("자격", "기사", "기능사", "급", "사", "SQLD", "ADsP", "SQLP", "오픽")) else study).append(c)
    return cert, study


def panel(data, age, r, base, hidden):
    #나이대마다 바뀌는 네 조각: 결론, 순위 연결선, 두 갈래 비교, 전체 목록
    total = data["ai_total"]
    rows = r["rows"][:LIST_MAX]
    cards = "".join(card(c, age, r, base, total, data) for c in rows)
    more = (f"<button class='more' data-n='{len(rows) - SHOW}'>나머지 {len(rows) - SHOW}개 더 보기</button>"
            if len(rows) > SHOW else "")
    wrap = lambda x, cls="": f"<div class='panel {cls}' data-age='{esc(age)}'{' hidden' if hidden else ''}>{x}</div>"
    listing = (f"<section class='sec listsec'><div class='sechead'><div><h2>{people(age)} 많이 딴 자격증 {len(rows)}개</h2>"
               f"<p class='rule'>지금까지 {data['stat_year']}년 통계를 모은 국가자격 {counted(data)}개 종목 기준</p></div>{toolbar()}</div>"
               f"<p class='key'><span><i class='real'></i>실제 취득 순위</span><span><i class='ai'></i>AI 언급 순위({QNAME[question_of(age)]}, AI 6곳 합산)</span><span>왼쪽일수록 높은 순위</span><span>{source(data, question_of(age))}</span></p>"
               f"<ol class='grid' data-show='{SHOW}'>{cards or '<li class=empty>이 나이대 취득 통계가 부족합니다.</li>'}</ol>"
               f"<p class='empty nohit' hidden>찾는 자격증이 이 나이대 목록에 없습니다. 이름 일부나 등급(기사, 기능사)으로 다시 찾아보세요.</p>{more}</section>")
    return (wrap(verdict(data, age, r), "psay"), wrap(slope(data, age, r) if r["top"] else "", "pslope"),
            wrap(compare(data, age, r), "pduo"), wrap(listing, "plist"))


def counted(data):
    return sum(1 for c in data["certs"] if c.get("total"))


def unlinked(data):
    #취득 통계가 없는 AI 언급 항목은 접어 둠
    cert, study = split_none(sorted((c for c in data["certs"] if not c.get("total") and c["ai_rank"]), key=lambda c: c["ai_rank"])[:40])
    li = lambda xs: "".join(f"<li><span>{esc(c['name'])}</span><span class='num'>AI 언급 {c['ai_rank']}위</span></li>" for c in xs)
    if not cert and not study:
        return ""
    return (f"<details class='box fold'><summary>비교에서 뺀 AI 언급 항목 {len(cert) + len(study)}개</summary>"
            "<p class='rule'>한국산업인력공단이 시행하는 시험이 아니어서 취득자 수를 같은 기준으로 비교할 수 없습니다.</p><div class='two'>"
            + (f"<div><h3>다른 기관의 자격증과 시험</h3><ul class='pairs'>{li(cert)}</ul></div>" if cert else "")
            + (f"<div><h3>기관·제도·그 밖</h3><ul class='pairs'>{li(study)}</ul></div>" if study else "") + "</div></details>")


def tabs(data, results, default):
    notes = data.get("age_notes") or {}
    out = ""
    for age in [ALL] + data["age_groups"]:
        empty = age != ALL and not results[age]["top"]
        out += (f"<label class='tab{' off' if empty else ''}'{' title=자료부족' if empty else ''}><input type='radio' name='age' value='{esc(age)}'"
                f"{' checked' if age == default else ''}{' disabled' if empty else ''}><span class='num'>{esc(age)}</span></label>")
    note = " · ".join(f"{esc(k)}는 {esc(v)}" for k, v in notes.items())
    return (f"<fieldset class='tabs'><legend>나이대 고르기</legend>{out}</fieldset>" + (f"<p class='rule'>{note}</p>" if note else ""))


def toolbar():
    return (f"<div class='toolbar'><label class='search'>{svg('search')}"
            f"<input type='search' class='q' placeholder='이름·등급·분야 검색' aria-label='자격증 이름, 등급, 분야로 검색'></label>"
            f"<label class='sortsel'>정렬<select class='sort'><option value='peer'>취득 순위 순</option>"
            f"<option value='ai'>AI 언급 순위 순</option><option value='gap'>AI와 차이 큰 순</option>"
            f"<option value='name'>이름 순</option></select></label>"
            f"<div class='views' role='group' aria-label='보기 방식'>"
            f"<button type='button' data-view='list' aria-pressed='false' aria-label='목록으로 보기'>{svg('list')}</button>"
            f"<button type='button' data-view='cards' aria-pressed='true' aria-label='카드로 보기'>{svg('cards')}</button></div></div>")


def sheet_table(data, results, ai_tables):
    lines = ""
    for age in data["age_groups"]:
        r = results[age]
        marks = bubbles(r["top"]) if r["top"] else "<span class='none'>자료 부족</span>"
        pt = f"{len(r['hits'])}<small>/{len(r['top'])}</small>" if r["top"] else "–"
        lines += (f"<li><a href='{age_page(age)}' data-age='{esc(age)}'><span class='lab num'>{esc(age)}</span>"
                  f"{marks}<span class='pt num'>{pt}</span></a></li>")
    scored = [(len(results[a]["hits"]) / len(results[a]["top"]), a) for a in data["age_groups"]
              if len(results[a]["top"]) >= PEER_TOP]
    find = ""
    if len(scored) >= 2:
        top_v, low_v = max(v for v, _ in scored), min(v for v, _ in scored)
        if top_v > low_v:
            his = [a for v, a in scored if v == top_v]
            los = [a for v, a in scored if v == low_v]
            n_hi, n_lo = round(top_v * PEER_TOP), round(low_v * PEER_TOP)
            find = (f"<p class='sheetfind'>AI 답변 속 자격증과 실제로 딴 자격증이 가장 많이 겹치는 나이대는 <b>{esc('·'.join(his))}</b>입니다"
                    f"(<b class='num'>{n_hi}/{PEER_TOP}</b>). <b>{esc('·'.join(los))}</b>는 가장 적게 겹칩니다(<b class='num'>{n_lo}/{PEER_TOP}</b>).</p>")
    return (f"<section class='sec' id='sheet'><h2>나이대마다 얼마나 겹칠까</h2>{find}"
            f"<ol class='omr box'>{lines}</ol>"
            f"<p class='rule'>왼쪽부터 취득 1~{PEER_TOP}위이고, 색칠한 칸은 AI 답변에 나온 자격증입니다. 10~30대는 직장인 질문, 40대부터는 중장년 질문의 답변과 비교했습니다.</p>"
            f"{ai_tables}</section>")


def ai_table(data, age, r):
    #고른 나이대를 AI마다 비교: 줄을 누르면 첫 화면이 그 AI로 바뀜
    q, lines = question_of(age), ""
    for key, name, _ in AIS:
        got = data["answers"].get((q, key), {})
        on = [tidy(c["name"]) in got for c in r["top"]]
        marks = "".join(f"<i class='{'on' if x else ''}'></i>" for x in on)
        lines += (f"<li><a href='?ai={key}' data-ai='{key}' aria-label='{name}, {len(on)}개 중 {sum(on)}개'><span class='lab'>{name}</span><span class='marks' aria-hidden='true'>{marks}</span>"
                  f"<span class='pt num'>{sum(on)}<small>/{len(on)}</small></span></a></li>")
    return (f"<h3 class='aih'>{people(age)} 많이 딴 자격증, 내가 쓰는 AI는 몇 개나 말했을까</h3>"
            f"<ol class='omr ais box'>{lines}</ol>"
            f"<p class='rule'>{QNAME[q]}에 AI마다 최근 4주 동안 {sum(max(x['trials'].values()) for x in data['asked'] if q in (x['slug'], 'both'))}번 답한 결과라 한두 번의 답으로도 숫자가 바뀔 수 있습니다. 줄을 누르면 첫 화면이 그 AI의 답변으로 바뀝니다. {source(data, q)}</p>")


def asked(data):
    items = ""
    for q in data["asked"]:
        got = sorted(data["answers"][(q["slug"], "all")].items(), key=lambda x: x[1][0])[:5]
        label = {tidy(c["name"]): c["name"] for c in data["certs"]}
        items += f"<li><a href='{q_link(q['slug'])}'><b>{esc(q['text'])}</b></a><small>많이 나온 답: {esc(', '.join(label.get(n, n) for n, _ in got))}</small></li>"
    return (f"<section class='sec asked'><div><h2>AI에게 던진 질문</h2>"
            f"<p class='rule'>GenRank.com이 매주 AI 6곳에 묻는 질문입니다. 이 분야에는 코딩 언어를 묻는 질문도 있지만 자격증과 상관없어 비교에서 뺐습니다.</p></div>"
            f"<ul class='qlist'>{items}</ul></section>")


def picks_bar(data):
    opts = "".join(f"<option value='{k}'>{n}</option>" for k, n, _ in AIS)
    qs = "".join(f"<option value='{q['slug']}'>{esc(q['text'])}</option>" for q in data["asked"])
    return (f"<div class='pickbar' id='pickbar'><label><span>AI 고르기</span><select id='ai'><option value='all'>AI 6곳 모두</option>{opts}</select></label>"
            f"<label><span>AI에게 한 질문</span><select id='ask'>{qs}<option value='both'>두 질문 모두</option></select></label></div>")


def method(data):
    return (f"<section class='sec method' id='about'><h2>데이터 출처와 계산 기준</h2>{when_note(data)}<dl>"
            f"<div><dt>응시 가능 여부</dt><dd>국가기술자격법 시행령 별표 4의2의 학력, 경력, 자격 기준으로 판정합니다. 학력과 경력은 회차마다 정해진 심사기준일(필기시험 마지막 날)에 따지고, 학년은 3월 1일에 오르는 것으로 계산합니다. 휴학이나 학적 변동, 관련 학과와 유사 직무분야 인정, 기술훈련과정, 외국 자격은 반영하지 못합니다. "
            f"참고용이며 최종 판단은 <a href='{SELF_CHECK}'>큐넷</a>에서 하세요.</dd></div>"
            f"<div><dt>응시 조건을 말했는지</dt><dd>답변에 응시자격, 학력·경력 요건, 관련 학과 같은 말이 한 번이라도 있으면 말한 것으로 셉니다. 종목마다 따로 말했는지는 구분하지 않습니다.</dd></div>"
            f"<div><dt>AI 언급 순위</dt><dd>GenRank.com의 질문별 답변 집계를 씁니다. 최근 4주 동안 더 많은 AI가, 더 앞에서 말한 자격증일수록 순위가 높습니다. GenRank.com이 공개한 계산식에 따라 이 사이트에서 질문별로 다시 계산한 순위라 GenRank.com의 분야 전체 순위와 다릅니다. "
            f"AI가 그 자격증을 추천했다는 뜻은 아닙니다. {esc(data['week'])} 측정 주의 순위이고 매주 갱신합니다.</dd></div>"
            f"<div><dt>실제 취득 순위</dt><dd>한국산업인력공단 '국가자격취득자 현황'에서 {esc(data['stat_year'])}년 1~12월 취득자를 나이대별로 더했습니다. "
            f"나이는 자격을 딴 때 기준이고, 순위는 지금까지 통계를 모은 {counted(data)}개 종목 안에서 매깁니다.</dd></div>"
            f"<div><dt>겹친 수 (예: 6/10)</dt><dd>그 나이대 취득 1~{PEER_TOP}위 자격증 중 최근 4주 AI 답변에 한 번이라도 나온 자격증의 수입니다. 처음에는 10~30대에 직장인 질문, 40대부터 중장년 질문을 쓰고 전체에는 두 질문을 모두 씁니다.</dd></div>"
            f"<div><dt>비중이 평균의 N배</dt><dd>한 자격증의 취득자 중 그 나이대가 차지하는 비중을 전체 자격증의 평균 비중과 비교한 값입니다. {INDEX_CUT}배 이상일 때만 표시합니다.</dd></div>"
            f"<div><dt>취득자가 적을 때</dt><dd>취득자가 {MIN_N}명 미만인 자격증은 순위에서 빼고, {SMALL_N}명 미만이면 '표본 적음'이라고 적습니다."
            + (f" {'·'.join(data['age_out'])}는 {MIN_N}명 이상 딴 자격증이 없어 나이대에서 뺐습니다." if data["age_out"] else "") + "</dd></div></dl></section>")


def by_age(data, only):
    base = baselines(data)
    ages = [ALL] + data["age_groups"]
    views = {age: view(data, age) for age in ages}
    results = {age: analyse(views[age], age) for age in ages}
    default = "20대" if "20대" in data["age_groups"] and results["20대"]["top"] else ALL
    default = only or default
    path = age_page(only)
    parts = [panel(views[default], default, results[default], base, False)]
    ais = f"<div class='panel pais' data-age='{esc(default)}'>{ai_table(data, default, results[default])}</div>"
    say, chart, duo, listing = ("".join(p[k] for p in parts) for k in range(4))
    #순서: 비교 결과(첫 화면) → 두 갈래 비교 → 나이대별 → 맞춤 찾기 → 주간 변화 → 전체 목록 → 질문 → 기준
    body = (f"<div class='dday' id='dday' hidden></div><section class='hero'><div class='hl'><h1>AI가 주목한 자격증,<br>사람들은 실제로 무엇을 땄을까?</h1>"
            f"<p class='lead'>원서 접수 전에, AI가 알려 준 자격증을 내 또래도 많이 땄는지 확인하세요.</p>"
            f"<p class='srcl'>출처: <a href='{GENRANK_PAGE}'>GenRank.com 학습 분야</a> {week_of(data)} · 한국산업인력공단 {esc(data['stat_year'])}년 통계</p>"
            f"{tabs(data, results, default)}{picks_bar(data)}{say}</div><div class='hr'>{chart}</div></section>{duo}{sheet_table(data, results, ais)}{situation(data)}{weekly(data)}"
            f"<div id='list'>{listing}</div>{unlinked(data)}{asked(data)}{method(data)}")
    r = results[default]
    desc = (f"AI 답변에 자주 등장한 자격증과 실제 취득 순위를 {span(data)} 나이대별로 비교합니다. "
            f"{who(default)} 취득 상위 {len(r['top'])}개 중 {len(r['hits'])}개가 AI 답변에 나왔습니다.")
    title = f"{who(only)} 자격증 취득 순위와 AI 언급 비교 · {TITLE}" if only else f"{TITLE} · AI가 주목한 자격증, 사람들은 실제로 무엇을 땄을까"
    if only:
        body = re.sub(r"href='(cert|age)/", r"href='../\1/", body)
    return page(title, desc, path, body, data, "age/20.html", og=f"og/age-{path[4:-5]}.png" if f"age-{path[4:-5]}" in OG else None)


#응시 확인 관련 (첫 화면)
AI_NAMES = [("chatgpt", "openai/", "ChatGPT"), ("claude", "anthropic/", "Claude"), ("gemini", "google/", "Gemini"),
            ("overview", "serpapi/google-ai-overview", "구글 AI 개요"), ("mode", "serpapi/google-ai-mode", "구글 AI 모드"),
            ("brief", "serpapi/naver-ai-overview", "네이버 AI 브리핑"), ("tab", "serpapi/naver-ai-mode", "네이버 AI 탭"),
            ("bing", "serpapi/bing-copilot", "빙 코파일럿")]


def ai_name(model):
    return next((n for _, pre, n in AI_NAMES if model.startswith(pre)), "AI")


def said(data):
    #AI 답변에 나온 자격증을 많이 나온 순서로: 몇 편에 나왔고, 그중 응시 조건을 안 적은 답변이 몇 편인지
    with open("data/answers.json", encoding="utf-8") as f:
        got = json.load(f)
    best = {}
    for c in data["certs"]:
        if c["code"]:
            k = tidy(re.sub(r"\(.*\)", "", c["name"]))
            if k not in best or (c.get("total") or 0) > (best[k].get("total") or 0):
                best[k] = c
    rows = {}
    for a in got["answers"]:
        for n in a["certs"]:
            c = best.get(tidy(n))
            if c and check.level(n):
                r = rows.setdefault(n, {"name": n, "c": c, "level": check.level(n), "n": 0, "miss": 0})
                r["n"] += 1
                r["miss"] += not a["cond"]
    hard = [a for a in got["answers"] if any(check.level(n) in ("기사", "산업기사") for n in a["certs"])]
    return {"rows": sorted(rows.values(), key=lambda r: (-r["n"], r["name"])), "answers": got["answers"], "weeks": got["weeks"],
            "hard": len(hard), "miss": [a for a in hard if not a["cond"]]}


def quotes(miss):
    #근거로 보여 줄 답변: AI마다 하나씩, 자격증 설명이 온전한 문장으로 남은 것
    good = [a for a in miss if 28 <= len(a["line"]) < 90 and re.search(r"(?:다|요)\.$", a["line"]) and "|" not in a["line"] and "처럼" not in a["line"]]
    good.sort(key=lambda a: (0 if "전공" in a["line"] else 1, [-int(x) for x in a["week"].split("-")]))
    seen, out = set(), []
    for a in good:
        if ai_name(a["ai"]) not in seen:
            seen.add(ai_name(a["ai"]))
            out.append(a)
    return out[:3]


MARK = {"ok": "볼 수 있음", "soon": "3월부터", "ask": "확인 필요", "no": "아직"}


def md(day):
    return f"{int(day[5:7])}월 {int(day[8:])}일"


def md_span(a, b):
    return f"{md(a)}~{int(b[8:])}일" if a[:7] == b[:7] else f"{md(a)}~{md(b)}"


def round_no(s):
    m = re.search(r"제(\d+)회", s["round"])
    return m.group(1) if m else ""


def next_round(c, start=""):
    #아직 접수할 수 있고, 응시자격을 따지는 날(필기 마지막 날)이 start 뒤인 첫 회차
    today = date.today().isoformat()
    got = [s for s in clean_rounds(c["schedule"]) if (s.get("recv_end") or "") >= today and (s.get("base") or s.get("exam_end") or "") >= start]
    return min(got, key=lambda s: s["recv_start"], default=None)


def exam_rows(info, edu, field, career, have):
    out, count, picks = "", {"ok": 0, "soon": 0, "ask": 0, "no": 0}, []
    for i, r in enumerate(info["rows"]):
        c = r["c"]
        same = group_of(c) == field
        st, why, k = check.plan(r["level"], edu, career, have, same)
        count[st] += 1
        s = next_round(c, check.march(k).isoformat() if k else "") if st != "no" else None
        if s and st in ("ok", "soon"):
            picks.append(((st != "soon", r["level"] == "없음", not same, s["recv_start"], -r["n"]), r, st, s))
        when = (f"<span class='nxt num'>{round_no(s)}회 원서접수 {md_span(s['recv_start'], s['recv_end'])}</span>" if s
                else "<span class='nxt'>연중 상시시험, 큐넷에서 접수</span>" if c.get("always") and st == "ok" else "")
        out += (f"<li class='{st}{' hide' if i >= EXAMS else ''}' data-code='{esc(c['code'])}'><span class='mk'>{MARK[st]}</span>"
                f"<a href='cert/{esc(c['code'])}.html'><b>{esc(r['name'])}</b><span class='why'>{why}</span>{when}</a>"
                f"<a class='srcn num' href='{esc(gr_link(c))}'>답변 {r['n']}편</a></li>")
    best = min(picks, key=lambda x: x[0], default=None)
    return out, count, best and best[1:]


def near(best, edu):
    #가장 먼저 챙길 원서접수 하나
    if not best:
        return "<p class='nt'>고른 조건으로 접수할 수 있는 다음 회차가 아직 공고되지 않았습니다.</p>"
    r, st, s = best
    span_text = f"<b class='num'>{md_span(s['recv_start'], s['recv_end'])}</b>"
    if st == "soon":
        text = (f"<b>{esc(r['name'])}</b>, 지금은 안 되지만 {round_no(s)}회는 볼 수 있습니다. 원서접수는 {span_text}이고, "
                f"응시자격은 {md(s.get('base') or s['exam_end'])} 기준이라 그때 {check.YEAR[check.UP[edu]]}이면 됩니다.")
    else:
        text = f"<b>{esc(r['name'])}</b> {round_no(s)}회 원서접수는 {span_text}입니다."
    payload = esc(json.dumps({"name": r["name"], **s}, ensure_ascii=False))
    return (f"<p class='nt'>{text}</p><div class='next'><button type='button' class='btn ics' data-s='{payload}'>접수일 캘린더에 넣기</button>"
            f"<button type='button' class='btn save' data-code='{esc(r['c']['code'])}' aria-pressed='false'>보관함에 넣기</button></div>")


def ask_text(rows, edu, field, career, have):
    #같은 조건으로 AI에게 다시 물을 말
    names = [r["name"] for r in rows if r["level"] in ("기사", "산업기사")][:3]
    job = "없어" if not career else f"{check.CAREER[career]}이야" if career == 4 else f"{career}년이야"
    return (f"나는 {dict(check.EDU)[edu]}이고 전공(경력) 분야는 {field}야. 관련 실무 경력은 {job}. "
            f"가진 국가기술자격은 {'없어' if not have else check.HAVE[have] + '야'}. {', '.join(names)} 시험을 지금 볼 수 있는지, "
            f"못 보면 언제부터 볼 수 있는지 큐넷 응시자격 기준으로 알려 줘.")


EXAMS = 8                                         #첫 화면에 펼쳐 둘 자격증 수


WHO = {e: f"who/{e}.html" for e, _ in check.EDU}


def home(data, only=None):
    info = data["said"]
    edu, field, career, have = only or "u3", GROUPS[0][0], 0, 0
    rows, count, best = exam_rows(info, edu, field, career, have)
    total, hard, miss = len(info["rows"]), info["hard"], len(info["miss"])
    day = lambda w: f"{int(w[5:7])}월 {int(w[8:])}일"
    period = f"{day(info['weeks'][0])} 주부터 {day(info['weeks'][-1])} 주까지"
    opt = lambda xs, on: "".join(f"<option value='{esc(str(k))}'{' selected' if k == on else ''}>{esc(v)}</option>" for k, v in xs)
    form = (f"<div class='me' id='me'><label><span>지금 학력</span><select id='edu'>{opt(check.EDU, edu)}</select></label>"
            f"<label><span>전공이나 경력 분야</span><select id='field'>{opt([(g, g) for g, _ in GROUPS] + [(check.OTHER, check.OTHER)], field)}</select></label>"
            f"<label><span>그 분야 실무 경력</span><select id='career'>{opt(list(enumerate(check.CAREER)), career)}</select></label>"
            f"<label><span>가진 국가기술자격</span><select id='have'>{opt(list(enumerate(check.HAVE)), have)}</select></label></div>")
    src = f"<a class='srcq' href='{q_link(WORK)}'>출처: GenRank.com 직장인 질문</a>과 <a class='srcq' href='{q_link(MID)}'>중장년 질문</a>, {week_of(data)}까지"
    bad = sorted((r for r in info["rows"] if r["level"] != "없음" and r["n"] >= 10), key=lambda r: -r["miss"] / r["n"])[:5]
    bars = "".join(f"<li><a href='cert/{esc(r['c']['code'])}.html'>{esc(r['name'])}</a><span class='mbar' aria-hidden='true'><i style='width:{round(r['miss'] / r['n'] * 100)}%'></i></span>"
                   f"<b class='num'>{r['n']}편 중 {r['miss']}편</b></li>" for r in bad)
    said_so = "".join(f"<li><p>“{esc(a['line'])}”</p><small>{ai_name(a['ai'])}, <a href='{q_link(a['q'])}'>{day(a['week'])} 측정 주 답변</a></small></li>" for a in quotes(info["miss"]))
    body = (f"<div class='dday' id='dday' hidden></div><section class='hero exam'><div class='hl'><h1>AI가 말한 자격증,<br>나는 시험을 볼 수 있을까?</h1>"
            f"<p class='lead'>기사와 산업기사는 필기에 붙어도 응시자격이 안 되면 무효가 됩니다. 원서를 내기 전에 확인하세요.</p>{form}"
            f"<noscript><p class='nt'>조건을 바꾸려면 자바스크립트가 필요합니다. 학력별 결과는 아래 '다른 학력으로 보기'에서 열 수 있습니다.</p></noscript>"
            f"<div class='score' aria-live='polite'><p class='big num' id='okn'>{count['ok']}<small>/{total}</small></p>"
            f"<p class='say' id='oks'>{ok_say(count, total)}</p></div>"
            f"<div class='near' id='near'>{near(best, edu)}</div></div>"
            f"<div class='hr'><p class='sh'>AI 답변에 많이 나온 순서</p><ol class='exams' id='exams'>{rows}</ol>"
            f"<button type='button' class='allx' id='allx' data-n='{total - EXAMS}'>나머지 {total - EXAMS}개 보기</button>"
            f"<p class='srcl'>{src}, 매주 월요일 새로 받습니다. 응시자격은 국가기술자격법 시행령, 2027년 접수일은 <a class='srcq' href='{esc(data['rounds']['notice'])}'>시행계획 공고</a> 기준입니다.</p></div></section>"
            f"<section class='sec omit' id='omit'><h2>AI는 응시 조건을 자주 빠뜨립니다</h2>"
            f"<p class='rule'>기사나 산업기사를 말한 AI 답변 <b class='num'>{hard}편</b> 가운데 <b class='num'>{miss}편</b>은 학력이나 경력 조건이 있다는 말을 하지 않았습니다. {period} 두 질문의 답변 {len(info['answers'])}편을 모두 확인해 셌습니다.</p>"
            f"<div class='box omits'><div><h3>조건을 말하지 않은 답변</h3><ol class='mbars'>{bars}</ol></div>"
            f"<div><h3>실제 답변</h3><ul class='quotes'>{said_so}</ul></div></div><p class='rule'>{src}</p></section>"
            f"<section class='sec' id='again'><h2>AI에게 이렇게 다시 물어보세요</h2><p class='rule'>위에서 고른 내 조건을 넣은 질문입니다. 답을 받으면 큐넷 자가진단으로 한 번 더 확인하세요.</p>"
            f"<div class='box again'><p id='askt'>{esc(ask_text(info['rows'], edu, field, career, have))}</p><div class='acts'><button type='button' class='btn' id='copyask'>질문 복사</button><button type='button' class='btn ghost' id='sendme'>내 결과 링크 복사</button>"
            f"<a class='btn ghost' href='{SELF_CHECK}' target='_blank' rel='noopener'>큐넷에서 응시자격 확인</a></div></div></section>"
            f"{others(edu)}{asked(data)}{method(data)}")
    with open(f"{OUT}/check.json", "w", encoding="utf-8") as f:   #조건을 바꿀 때 읽는 판정표
        json.dump({**check.table(), "edu": dict(check.EDU), "up": {e: check.YEAR[u] for e, u in check.UP.items()}, "show": EXAMS,
                   "certs": [{"code": r["c"]["code"], "name": r["name"], "level": r["level"], "group": group_of(r["c"]), "n": r["n"], "src": gr_link(r["c"]), "always": bool(r["c"].get("always")),
                              "rounds": [s for s in clean_rounds(r["c"]["schedule"]) if (s.get("recv_end") or "") >= date.today().isoformat()]}
                             for r in info["rows"]]}, f, ensure_ascii=False)
    desc = (f"AI가 말한 자격증 {total}개를 내 학력과 경력으로 지금 볼 수 있는지 확인합니다. "
            f"기사·산업기사를 말한 AI 답변 {hard}편 중 {miss}편은 응시 조건을 적지 않았습니다.")
    if only:
        label = dict(check.EDU)[only]
        soon = f" {best[0]['name']} {round_no(best[2])}회 원서접수는 {md_span(best[2]['recv_start'], best[2]['recv_end'])}입니다." if best else ""
        body = re.sub(r"href='(cert|age|who|index)", r"href='../\1", body)
        return page(f"{label}이 볼 수 있는 자격증 시험 · {TITLE}" if not label.endswith("이하") else f"고졸 이하 학력으로 볼 수 있는 자격증 시험 · {TITLE}",
                    f"{label}: AI가 말한 국가기술자격 {total}개 중 {count['ok']}개를 지금 볼 수 있습니다.{soon}", WHO[only], body, data, "index.html",
                    og=f"og/who-{only}.png" if f"who-{only}" in OG else None)
    return page(f"{TITLE} · AI가 말한 자격증, 나는 시험을 볼 수 있을까?", desc, "index.html", body, data, "index.html")


def others(edu):
    #학력마다 따로 열리는 주소
    links = "".join(f"<li><a href='{WHO[e]}'{' aria-current=page' if e == edu else ''}>{esc(n)}</a></li>" for e, n in check.EDU)
    return (f"<section class='sec' id='who'><h2>다른 학력으로 보기</h2><ul class='whos'>{links}</ul>"
            f"<p class='rule'>내 또래가 실제로 많이 딴 자격증은 <a href='age/20.html'>또래 순위</a>에서 볼 수 있습니다.</p></section>")


def ok_say(count, total):
    rest = ", ".join(x for x in (f"3월부터 {count['soon']}개" if count["soon"] else "", f"확인 필요 {count['ask']}개" if count["ask"] else "",
                                 f"아직 {count['no']}개" if count["no"] else "") if x)
    return f"AI가 말한 국가기술자격 {total}개 중 {count['ok']}개를 지금 볼 수 있습니다.{' 나머지는 ' + rest + '입니다.' if rest else ''}"


#내 상황·주간 변화 관련
GROUPS = [  #관심 분야 → 큐넷 직무분야(중분류) 이름 그대로
    ("IT·소프트웨어", ["정보기술"]),
    ("전기·전자", ["전기", "전자"]),
    ("기계·장비·운전", ["건설기계운전", "기계장비설비.설치", "기계제작", "금형.공작기계", "자동차", "조선", "철도", "항공", "운전.운송"]),
    ("금속·용접", ["금속.재료", "단조.주조", "도장.도금", "용접", "판금.제관.새시", "비파괴검사"]),
    ("안전·화학·환경", ["안전관리", "위험물", "화공", "에너지.기상", "환경", "채광"]),
    ("건설·건축·조경", ["건축", "토목", "건설배관", "도시.교통", "조경"]),
    ("식품·조리·제빵", ["식품", "제과.제빵", "조리"]),
    ("미용·관광", ["이용.미용", "숙박.여행.오락.스포츠"]),
    ("디자인·공예·의복", ["디자인", "목재.가구.공예", "인쇄.사진", "섬유", "의복"]),
    ("농림·축산·어업", ["농업", "임업", "축산", "어업"]),
    ("경영·사회·상담", ["경영", "생산관리", "사업관리", "영업.판매", "사회복지.종교", "보건.의료", "교육.자연.과학.사회과학"]),
]


def field_of(c):
    return (c.get("field") or "").replace(".", "·")


def group_of(c):
    return next((g for g, keys in GROUPS if (c.get("field") or "") in keys), "")


def rate(c, age):
    if age == ALL:
        ex = sum((a.get("exam") or 0) for a in c["ages"].values())
        ps = sum((a.get("pass") or 0) for a in c["ages"].values())
        return round(ps / ex * 100, 1) if ex else None
    return (c["ages"].get(age) or {}).get("rate")


def weekly(data):
    m = data["moves"]
    if len(m["weeks"]) < 2:
        return ""
    a, b = m["weeks"][0], m["weeks"][-1]
    known = {tidy(c["name"]): c["code"] for c in data["certs"] if c["code"] and c.get("total")}
    exams = {tidy(c["name"]) for c in split_none([c for c in data["certs"] if not c.get("total")])[0]}
    #자격증만, 한 번이라도 50위 안에 든 것만 (아래쪽 순위는 답변 하나로도 크게 움직임)
    moved = sorted(((t[a] - t[b], n, t[a], t[b]) for n, t in m["trend"].items()
                    if t.get(a) and t.get(b) and min(t[a], t[b]) <= 50 and (tidy(n) in known or tidy(n) in exams)), reverse=True)

    def rows(xs):
        out = ""
        for d, n, x, y in xs:
            code = known.get(tidy(n))
            inner = f"<b>{esc(n)}</b><span class='num'>{x}위 → {y}위</span>"
            out += f"<li><a href='cert/{esc(code)}.html'>{inner}</a></li>" if code else f"<li><span>{inner}</span></li>"
        return out or "<li class='empty'>없음</li>"
    ups, downs = [x for x in moved if x[0] >= 2][:4], [x for x in reversed(moved) if x[0] <= -2][:4]
    if not ups and not downs:
        return ""
    day = lambda w: f"{int(w[5:7])}월 {int(w[8:])}일"
    return (f"<section class='sec' id='moves'><h2>AI 언급 순위가 바뀐 자격증</h2>"
            f"<p class='rule'>{day(a)} 주와 {day(b)} 주의 GenRank.com 학습 분야 전체 순위를 비교했습니다. 한 번이라도 50위 안에 든 자격증만 보여 주고, 측정 방법이 바뀌기 전 주는 뺐습니다. <a class='srcq' href='{GENRANK_PAGE}'>출처: GenRank.com 학습 분야</a>, {week_of(data)}</p>"
            f"<div class='wl box'><div><h3>순위 오름</h3><ul>{rows(ups)}</ul></div><div><h3>순위 내림</h3><ul>{rows(downs)}</ul></div></div></section>")


def situation(data):
    today = date.today().isoformat()
    groups = "".join(f"<option value='{esc(g)}'>{esc(g)}</option>" for g, _ in GROUPS
                     if any(group_of(c) == g and c.get("total") for c in data["certs"]))
    #접수할 회차가 하나도 없는 때에는 늘 '없음'만 나오므로 기간 칸을 숨김
    soon = any(stage(x, today) in ("접수 예정", "접수 중") for c in data["certs"] for x in clean_rounds(c["schedule"]))
    when = ("<label><span>언제 접수할까</span><select data-k='when'><option value=''>상관없음</option>"
            "<option value='90'>3개월 안</option><option value='180'>6개월 안</option></select></label>" if soon else "")
    tries = "".join(f"<button type='button' data-group='{g}' data-goal='{k}'>{t}</button>" for g, k, t in (
        ("IT·소프트웨어", "spec", "IT 취업 준비"), ("전기·전자", "skill", "전기 기술 배우기"), ("식품·조리·제빵", "skill", "빵·요리 기술 배우기")))
    return (f"<section class='sec' id='situ'><h2>내 상황에 맞는 자격증 찾기</h2>"
            f"<p class='rule'>조건을 고르면 <b class='agenow'></b> 많이 딴 순서로 3개를 보여 줍니다.</p><div class='box situ'>"
            f"<div class='qs{'' if soon else ' q2'}'><label><span>관심 분야</span><select data-k='group'><option value=''>상관없음</option>{groups}</select></label>"
            f"<label><span>목적</span><select data-k='goal'><option value=''>상관없음</option>"
            f"<option value='spec'>취업 준비 (기사·산업기사·2급)</option><option value='skill'>기술 배우기 (기능사)</option></select></label>{when}</div>"
            f"<div class='tries' role='group' aria-label='예시로 보기'><span>예시로 보기</span>{tries}</div>"
            f"<p class='situsum' hidden></p><ol class='situlist'></ol></div></section>")


def og_text(name, top, big, bottom):
    #나이대·학력 쪽 공유 그림
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False
    font = next((p for p in OG_FONTS() if p and os.path.exists(p)), None)
    if not font:
        return False
    F = lambda n: ImageFont.truetype(font, n)
    img = Image.new("RGB", (1200, 630), "#203d30")
    d = ImageDraw.Draw(img)
    d.text((80, 72), "자격증 레이더", font=F(32), fill="#d4ad63")
    for i, line in enumerate(top):
        d.text((80, 140 + i * 84), line, font=F(64), fill="#ffffff")
    d.text((80, 340), big, font=F(130), fill="#d4ad63")
    d.text((80, 530), bottom, font=F(32), fill="#c3cec8")
    img.save(f"{OUT}/og/{name}.png")
    OG.add(name)
    return True


def OG_FONTS():
    return [os.environ.get("OG_FONT", ""), "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc", "C:/Windows/Fonts/malgunbd.ttf", "/System/Library/Fonts/AppleSDGothicNeo.ttc"]


def og_image(data, c, ranks):
    #자격증마다 공유용 그림 (Pillow와 한글 글꼴이 있을 때만)
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False
    font = next((p for p in OG_FONTS() if p and os.path.exists(p)), None)
    if not font:
        return False
    F = lambda n: ImageFont.truetype(font, n)
    img = Image.new("RGB", (1200, 630), "#263d32")
    d = ImageDraw.Draw(img)
    age = "20대" if recv(c, "20대") else ALL
    n, p = recv(c, age), ranks.get(age, {}).get(c["name"])
    size = 84
    while d.textlength(c["name"], font=F(size)) > 1040:
        size -= 4
    d.text((80, 64), "자격증 레이더", font=F(32), fill="#d5aa62")
    d.text((80, 128), c["name"], font=F(size), fill="#ffffff")
    for x, k, v, col in ((80, f"{data['stat_year']}년 {who(age)} 실제 취득", f"{p}위" if p else "-", "#ffffff"),
             (620, "AI 답변 속 언급", (lambda k: f"{k[0]}위" if k else "없음")(data["answers"][(question_of(age), "all")].get(tidy(c["name"]))), "#d5aa62")):
        d.text((x, 318), k, font=F(32), fill="#c3cec8")
        d.text((x, 362), v, font=F(120), fill=col)
    rule = {"없음": "학력·경력 제한 없음", "산업기사": "관련 학과 3학년부터 또는 실무 2년", "기사": "관련 학과 4학년부터 또는 실무 4년"}.get(check.level(c["name"]))
    d.text((80, 540), f"응시자격  {rule}" if rule else f"{who(age)} 취득자 {n:,}명", font=F(30), fill="#c3cec8")
    img.save(f"{OUT}/og/{c['code']}.png")
    return True


#상세 관련
def gcal(c, s):
    start = (s.get("recv_start") or s.get("exam_start")).replace("-", "")
    end_day = s.get("recv_end") or s.get("recv_start") or s.get("exam_start")
    end = date.fromordinal(date.fromisoformat(end_day).toordinal() + 1).strftime("%Y%m%d")  #종일 일정은 다음 날까지
    q = urllib.parse.urlencode({"action": "TEMPLATE", "text": f"{c['name']} 원서접수",
                                "dates": f"{start}/{end}", "details": f"{s['round']} · 큐넷 {QNET_PAGE}"})
    return f"https://calendar.google.com/calendar/render?{q}"


def dist(data, c, ranks):
    vals = [recv(c, a) for a in data["age_groups"]]
    top = max(vals) if any(vals) else 1
    peak = data["age_groups"][vals.index(top)] if any(vals) else None
    out = ""
    for age, n in zip(data["age_groups"], vals):
        a = c["ages"].get(age) or {}
        if n < MIN_N:
            out += (f"<li class='off'><span class='lab num'>{esc(age)}</span><span class='bar'></span>"
                    f"<span class='val'>{'자료 없음' if not n else '자료 부족'}</span><span class='rk'></span></li>")
            continue
        small = " <span class='small'>표본 적음</span>" if n < SMALL_N else ""
        out += (f"<li class='{'peak' if age == peak else ''}'><span class='lab num'>{esc(age)}</span>"
                f"<span class='bar'><i style='--w:{max(1, round(n / top * 100))}%'></i></span>"
                f"<span class='val num'><b>{n:,}</b>명 · {a.get('share', '')}%{small}</span>"
                f"<span class='rk num'>{ranks[age].get(c['name'], '-')}위</span></li>")
    return out, peak


def clean_rounds(rounds):
    #같은 회차가 추가접수로 두 번 오면 먼저 연 접수만, 날짜 순서가 맞지 않는 값은 버림
    by = {}
    for s in rounds:
        k = s.get("round")
        if k not in by or (s.get("recv_start") or "") < (by[k].get("recv_start") or ""):
            by[k] = dict(s)
    out = []
    for s in by.values():
        rs, re_, es, ee, rr = (s.get(k) for k in ("recv_start", "recv_end", "exam_start", "exam_end", "result"))
        if rs and re_ and re_ < rs:
            continue
        if re_ and es and es < re_:
            continue
        if ee and es and ee < es:
            s["exam_end"] = None
        if rr and rr < (s.get("exam_end") or es or ""):
            s["result"] = None                    #상시(CBT)처럼 시험 기간 안에 발표가 섞이면 표시하지 않음
        out.append(s)
    return sorted(out, key=lambda s: s.get("recv_start") or s.get("exam_start") or "")


def stage(s, today):
    #회차 상태: 접수 예정·접수 중·시험 예정·시험 기간·발표 대기·종료
    rs, re_, es, ee, rr = (s.get(k) or "" for k in ("recv_start", "recv_end", "exam_start", "exam_end", "result"))
    if rs and today < rs:
        return "접수 예정"
    if rs and today <= (re_ or rs):
        return "접수 중"
    if es and today < es:
        return "접수 종료 · 시험 예정"
    if es and today <= (ee or es):
        return "시험 기간"
    if rr and today < rr:
        return "발표 대기"
    return "종료"


def who_can(data, c):
    lv = check.level(c["name"])
    if not lv:
        return ""
    lines = {"없음": ["학력, 경력, 나이와 상관없이 볼 수 있습니다."],
             "산업기사": ["관련 학과 전문대 졸업 또는 마지막 학년", "관련 학과 4년제에서 전체 과정의 절반을 마친 사람 (보통 3학년부터)", "기능사를 딴 뒤 같은 분야 실무 1년", "같은 분야 실무 2년", "학점은행제 41학점 이상 (관련 전공)"],
             "기사": ["관련 학과 4년제 졸업 또는 마지막 학년 (필기시험 마지막 날 기준)", "산업기사를 딴 뒤 같은 분야 실무 1년", "기능사를 딴 뒤 같은 분야 실무 3년", "같은 분야 실무 4년", "관련 학과 3년제 졸업 뒤 실무 1년, 2년제 졸업 뒤 실무 2년", "학점은행제 106학점 이상 (관련 전공)"]}[lv]
    r = next((x for x in data["said"]["rows"] if tidy(x["name"]) == tidy(re.sub(r"\(.*\)", "", c["name"]))), None)
    fact = (f"<p class='rule'>이 자격증을 말한 AI 답변 {r['n']}편 중 {r['miss']}편은 응시 조건을 적지 않았습니다. {source(data, 'both')}</p>" if r and lv != "없음" else "")
    lead = "" if lv == "없음" else "<p class='rule'>아래 가운데 하나만 맞으면 됩니다.</p>"
    return (f"<section class='box wide'><h2>누가 이 시험을 볼 수 있나</h2>{lead}<ul class='can'>{''.join(f'<li>{x}</li>' for x in lines)}</ul>{fact}"
            f"<p class='src'>국가기술자격법 시행령 별표 4의2를 줄여 적었습니다. 관련 학과 인정은 <a href='{SELF_CHECK}' target='_blank' rel='noopener'>큐넷</a>에서 확인하세요.</p></section>")


def ai_block(data, c):
    n, rows = tidy(c["name"]), ""
    for q in data["asked"]:
        got = data["answers"][(q["slug"], "all")].get(n)
        cells = "".join(f"<li class='{'on' if k else ''}'><span>{name}</span><b class='num'>{k}<small>/{q['trials'][key]}</small></b></li>"
                        for key, name, _ in AIS for k in [data["answers"].get((q["slug"], key), {}).get(n, (0, 0))[1]])
        rows += (f"<div><h3>{esc(q['text'])}</h3><p class='rule'>{f'AI 언급 {got[0]}위' if got else '최근 4주 답변에 나오지 않음'}<br>{source(data, q['slug'])}</p>"
                 + (f"<ul class='said'>{cells}</ul>" if got else "") + "</div>")
    return (f"<section class='box wide'><h2>어떤 AI가 얼마나 말했나</h2>"
            f"<p class='rule'>{int(data['asked'][0]['from'][5:7])}월 {int(data['asked'][0]['from'][8:])}일 주부터 4주 동안 답변에 나온 횟수입니다.</p><div class='two'>{rows}</div></section>")


def detail(data, c, ranks):
    total = data["ai_total"]
    rows, peak = dist(data, c, ranks)
    m = data["moves"]
    mine = next((t for n, t in m["trend"].items() if tidy(n) == tidy(c["name"])), {})
    steps = [(w, mine[w]) for w in m["weeks"] if mine.get(w)]
    trend_html = ("<h2>GenRank.com 순위 변화</h2><p class='trend'>" + " → ".join(
        f"<span class='num'>{esc(w[5:].replace('-', '.'))}</span> <b class='num'>{k}위</b>" for w, k in steps) + "</p>" if len(steps) > 1 else "")
    today = date.today().isoformat()
    rounds = [r for r in clean_rounds(c["schedule"]) if stage(r, today) != "종료"]
    grade_name = grade(c["name"])
    tickets, listed = "", True
    for i, r in enumerate(rounds[:3]):
        payload = esc(json.dumps({"name": c["name"], **r}, ensure_ascii=False))
        exam = f"{r.get('exam_start') or '?'}" + (f" ~ {r['exam_end']}" if r.get("exam_end") else "")
        st = stage(r, today)
        can_cal = st in ("접수 예정", "접수 중")
        tickets += (f"<li class='ticket{' dark' if i == 0 else ''}'>"
                    f"<div class='ttop'><span class='round'>{esc(r['round'])}</span>"
                    f"<b class='dd num' data-start='{esc(r.get('recv_start') or '')}' data-end='{esc(r.get('recv_end') or '')}' "
                    f"data-exam='{esc(r.get('exam_start') or '')}' data-examend='{esc(r.get('exam_end') or '')}'>{esc(st)}</b></div>"
                    f"<dl><div><dt>필기 원서접수</dt><dd class='num'>{esc(r.get('recv_start') or '?')} ~ {esc(r.get('recv_end') or '?')}</dd></div>"
                    f"<div><dt>필기시험</dt><dd class='num'>{esc(exam)}</dd></div>"
                    + (f"<div><dt>필기 발표</dt><dd class='num'>{esc(r['result'])}</dd></div>" if r.get("result") else "")
                    + "</dl>"
                    + (f"<div class='acts'><a class='btn' href='{esc(gcal(c, r))}' target='_blank' rel='noopener'>구글 캘린더</a>"
                       f"<button class='btn ghost ics' data-s='{payload}'>캘린더 파일 · 3일 전 알림</button></div>" if can_cal else "")
                    + "</li>")
    if not tickets:
        listed = False
        tickets = (f"<li class='empty'>지금 접수할 수 있는 회차가 없습니다. 다음 일정은 "
                   f"<a href='{QNET_PAGE}' target='_blank' rel='noopener'>큐넷</a>에서 확인하세요.</li>")
    sched_note = (f"<p class='src'>한국산업인력공단 시험일정 공공데이터와 <a href='{esc(data['rounds']['notice'])}' target='_blank' rel='noopener'>2027년 시행계획 공고</a>의 필기 일정입니다. "
                  f"종목마다 시행 회차가 다를 수 있으니 접수 전 <a href='{QNET_PAGE}' target='_blank' rel='noopener'>큐넷</a>에서 확인하세요.</p>")
    if not listed:
        sched_note = ""
    if peak:
        lede = (f"{esc(peak)}가 가장 많이 땄습니다. {data['stat_year']}년 {esc(peak)} 취득자는 <b class='num'>{recv(c, peak):,}</b>명으로 "
                f"전체 취득자의 {(c['ages'][peak].get('share') or 0)}%입니다.")
    else:
        lede = "나이대별 취득 통계가 없습니다."
    ai_pill = (f"<span class='pill hit'>두 질문 합쳐 AI 언급 {c['ai_rank']}위</span>" if ai_in(c)
               else f"<span class='pill miss'>{'AI 언급 ' + str(c['ai_rank']) + '위' if c['ai_rank'] else 'AI 답변에 없음'}</span>")
    body = f"""<a class="back" href="../index.html">{svg('back')}처음으로</a>
<div class="dgrid">
<section class="box info">{ai_pill}
<h1 class="certname">{esc(c['name'])}</h1><p class="lede">{lede}</p>
<div class="acts"><button class="btn save" data-code="{esc(c['code'])}" aria-pressed="false">보관함에 넣기</button>
<a class="btn ghost" href="{QNET_PAGE}" target="_blank" rel="noopener">큐넷에서 접수</a>
<a class="btn ghost" href="../compare.html?a={esc(c['code'])}">다른 자격증과 비교</a>
<button class="btn ghost share">링크 복사</button></div>
{trend_html}
<p class="rule"><a href="{esc(gr_link(c))}">GenRank.com 원본 보기</a></p>{when_note(data)}</section>
<section class="box"><h2>나이대별 {esc(data['stat_year'])}년 취득</h2>
<p class="rule">막대는 취득자 수이고, 순위는 그 나이대에서 이 자격증이 몇 번째로 많이 취득됐는지입니다.</p>
<ol class="dist"><li class="dh"><span>나이</span><span>취득자</span><span></span><span>순위</span></li>{rows}</ol>
<p class="src">출처: 한국산업인력공단 국가자격취득자 현황 ({esc(data['stat_year'])}년, 최종 합격해 자격을 딴 사람 수)</p></section>
{who_can(data, c)}{ai_block(data, c)}
<section class="box wide"><h2>다가오는 시험</h2><ul class="tickets">{tickets}</ul>{sched_note}</section>
</div>"""
    a = c["ages"].get("20대") or {}
    lv, s0 = check.level(c["name"]), next_round(c)
    rule = {"없음": "학력·경력 제한 없음", "산업기사": "관련 학과 3학년부터 또는 실무 2년", "기사": "관련 학과 4학년부터 또는 실무 4년"}.get(lv)
    when = f"{round_no(s0)}회 원서접수 {md_span(s0['recv_start'], s0['recv_end'])}. " if s0 and s0.get("recv_start") else ""
    desc = (f"{c['name']} 응시자격: {rule}. {when}20대 취득 {a.get('recv') or 0:,}명, {ai_text(c, total)}." if rule else
            f"{c['name']}: 20대 취득 {a['recv']:,}명, {ai_text(c, total)}. {span(data)} 나이대별 취득자 수와 다음 시험 일정."
            if a.get("recv") else f"{c['name']} 나이대별 취득 통계와 다음 시험 일정.")
    return page(f"{c['name']} 응시자격과 시험일정 · {TITLE}", desc, f"cert/{c['code']}.html", body, data, "",
                og=f"og/{c['code']}.png" if c["code"] in OG else None)


def saved(data):
    body = """<section class="intro"><h1>보관함</h1><p class="lede">보관한 자격증의 다음 원서접수일을 확인하세요. 목록은 지금 쓰는 브라우저에만 저장됩니다.</p></section>
<ol class="grid" id="savedList"><li class="empty">보관한 자격증이 없습니다. 카드 오른쪽 위 책갈피를 눌러 보관하세요.</li></ol>
<noscript><p class="notice">보관함은 자바스크립트가 켜져 있어야 보입니다.</p></noscript>"""
    return page(f"보관함 · {TITLE}", "보관한 자격증의 원서접수일까지 남은 날과 AI 언급 순위", "saved.html", body, data, "saved.html", noindex=True)


def compare_page(data):
    opts = "".join(f"<option value='{esc(c['code'])}'>{esc(c['name'])}</option>"
                   for c in sorted(data["certs"], key=lambda c: c["name"]) if c["code"])
    ages = "".join(f"<option value='{esc(a)}'{' selected' if a == '20대' else ''}>{esc(a)}</option>" for a in [ALL] + data["age_groups"])
    body = f"""<section class="intro"><h1>고민되는 두 자격증 비교</h1>
<p class="lede">나이대별 취득자, AI 언급 순위, 다음 원서접수일을 나란히 비교합니다.</p></section>
<div class="box cmpbar"><label><span>첫 번째</span><select id="ca"><option value="">고르기</option>{opts}</select></label>
<span class="vs">vs</span><label><span>두 번째</span><select id="cb"><option value="">고르기</option>{opts}</select></label>
<label><span>기준 나이대</span><select id="cage">{ages}</select></label></div>
<div class="cmp" id="cmp"><p class="empty">비교할 자격증 두 개를 골라 주세요.</p></div>
<noscript><p class="notice">비교 화면은 자바스크립트가 켜져 있어야 보입니다.</p></noscript>
{when_note(data)}"""
    return page(f"두 자격증 비교 · {TITLE}", "자격증 두 개의 나이대별 취득자, AI 언급 순위, 다음 접수일 비교",
                "compare.html", body, data, "compare.html")


def index_json(data, ranks):
    out = {}
    for c in data["certs"]:
        if not c["code"]:
            continue
        ages = {}
        for age in [ALL] + data["age_groups"]:
            n = recv(c, age)
            rk = (ranks[age].get(c["name"]) if age in ranks else None)
            ages[age] = {"n": n, "rank": rk, "ai": data["answers"][(question_of(age), "all")].get(tidy(c["name"]), (None,))[0], "rate": rate(c, age),
                         "share": (c["ages"].get(age) or {}).get("share") if age != ALL else None}
        out[c["code"]] = {"name": c["name"], "recv": recv(c, "20대"), "ai": c["ai_rank"], "schedule": clean_rounds(c["schedule"]),
                          "group": group_of(c), "field": field_of(c), "grade": grade(c["name"]),
                          "ages": ages}
    #다시 온 사람에게 보여 줄 이번 주 변화 (GenRank.com 분야 전체 순위)
    weeks = data["moves"]["weeks"][-2:]
    trend = {tidy(n): t for n, t in data["moves"]["trend"].items()}
    for c in data["certs"]:
        if c["code"] in out:
            t = trend.get(tidy(c["name"]), {})
            out[c["code"]].update(src=gr_link(c), was=t.get(weeks[0]), now=t.get(weeks[-1]))
    return out


def waiting():
    #아직 데이터를 한 번도 받지 못했을 때: 빈 사이트 대신 안내 화면 한 장
    os.makedirs(OUT, exist_ok=True)
    for name in ("style.css", "og.png"):
        shutil.copy(f"static/{name}", f"{OUT}/{name}")
    with open(f"{OUT}/index.html", "w", encoding="utf-8") as f:
        f.write(f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{TITLE} · 데이터 준비 중</title>
<meta name="robots" content="noindex"><link rel="stylesheet" href="style.css"></head><body>
<div class="app"><section class="intro"><h1>데이터를 준비하고 있습니다</h1>
<p class="lede">AI 언급 순위와 국가자격 취득자 통계를 처음 받는 중입니다. 잠시 뒤 다시 들러 주세요.</p></section></div></body></html>""")
    print("data/data.json 이 없어 '준비 중' 화면만 만들었습니다. 먼저 python collect.py 를 실행하세요.")


def main():
    data = load_data()
    if data is None:
        if os.path.exists(OUT):
            shutil.rmtree(OUT)
        waiting()
        return
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(f"{OUT}/cert")
    os.makedirs(f"{OUT}/og")
    os.makedirs(f"{OUT}/age")
    os.makedirs(f"{OUT}/who")
    for name in ("style.css", "more.css", "app.js", "og.png"):
        shutil.copy(f"static/{name}", f"{OUT}/{name}")
    ranks = {age: ranking(data, age)[1] for age in [ALL] + data["age_groups"]}
    OG.clear()
    for c in data["certs"]:
        if c["code"] and og_image(data, c, ranks):
            OG.add(c["code"])
    for age in [ALL] + data["age_groups"]:
        r = analyse(view(data, age), age)
        og_text(f"age-{age_page(age)[4:-5]}", [f"{people(age)} 많이 딴 자격증,", "AI도 말했을까?"], f"{len(r['hits'])}/{len(r['top'])}", f"많이 딴 {len(r['top'])}개 중 AI 답변에 나온 자격증 수")
    for e, n in check.EDU:
        _, cnt, best = exam_rows(data["said"], e, GROUPS[0][0], 0, 0)
        og_text(f"who-{e}", [f"{n.split(' (')[0]},", "지금 볼 수 있는 시험은?"], f"{cnt['ok']}/{sum(cnt.values())}", "AI가 말한 국가기술자격을 내 학력과 경력으로 확인")
    pages = {"index.html": home(data), "saved.html": saved(data), "compare.html": compare_page(data)}
    for e in WHO:
        pages[WHO[e]] = home(data, e)
    for age in [ALL] + data["age_groups"]:
        pages[age_page(age)] = by_age(data, age)
    for c in data["certs"]:
        if c["code"]:
            pages[f"cert/{c['code']}.html"] = detail(data, c, ranks)
    for path, text in pages.items():
        with open(f"{OUT}/{path}", "w", encoding="utf-8") as f:
            f.write(text)
    with open(f"{OUT}/certs.json", "w", encoding="utf-8") as f:
        json.dump(index_json(data, ranks), f, ensure_ascii=False)
    codes = {tidy(c["name"]): c["code"] for c in data["certs"] if c.get("total")}
    names = {tidy(c["name"]): c["name"] for c in data["certs"]}
    with open(f"{OUT}/answers.json", "w", encoding="utf-8") as f:   #AI·질문을 바꿀 때만 읽음
        json.dump({f"{q}|{ai}": [[codes[n], names[n], k[0]] for n, k in got.items() if n in codes]
                   for (q, ai), got in data["answers"].items()}, f, ensure_ascii=False)
    with open(f"{OUT}/robots.txt", "w") as f:
        f.write("User-agent: *\n" + f"Allow: /\nSitemap: {SITE_URL}/sitemap.xml\n")
    urls = "".join(f"<url><loc>{SITE_URL}/{p}</loc><lastmod>{data['updated'][:10]}</lastmod></url>"
                   for p in pages if p not in ("saved.html", "compare.html"))
    with open(f"{OUT}/sitemap.xml", "w", encoding="utf-8") as f:
        f.write(f"<?xml version='1.0' encoding='UTF-8'?><urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>{urls}</urlset>")
    with open(f"{OUT}/404.html", "w", encoding="utf-8") as f:
        f.write(page(f"찾을 수 없음 · {TITLE}", "없는 페이지", "404.html",
                     "<h1 class='certname'>없는 페이지입니다</h1><p><a href='index.html'>처음으로</a></p>", data, "", noindex=True))
    if not OG:
        print("  (자격증별 공유 그림은 건너뜀: pip install pillow 하면 만들어집니다)")
    print(f"{OUT}/ 에 {len(pages)}쪽 생성 (측정 주 {data['week']}, 취득 통계 {data['stat_year']}년)")


if __name__ == "__main__":
    main()
