import html
import json
import os
import shutil
import urllib.parse
from datetime import date

#설정 관련
SITE_URL = (os.environ.get("SITE_URL") or "https://gomnang32-debug.github.io/GenRank_project").rstrip("/")  #배포 주소
AI_CUT = 50                                       #이 순위 안이면 'AI 언급 많음'
PEER_TOP = 10                                     #나이대 취득 상위 몇 개를 채점할지
MIN_N = 10                                        #이보다 적으면 '자료 부족' (판단에서 뺌)
SMALL_N = 30                                      #이보다 적으면 '표본 적음' 표시
LIST_MAX = 60                                     #나이대 목록에 넣을 최대 개수 (나머지는 검색·상세에서)
SHOW = 12                                         #처음에 보여 줄 카드 수
INDEX_CUT = 1.3                                   #평균 대비 이 배수 이상이면 '평균의 N배' 표시
GENRANK_PAGE = "https://www.genrank.com/ko-kr/c/activities-learning"
QNET_PAGE = "https://www.q-net.or.kr/"
OUT = "site"
ALL = "전체"

#글자 관련
TITLE = "자격증 레이더"
TAGLINE = "AI가 주목한 자격증, 사람들은 실제로 무엇을 땄을까?"
AI_NOTE = ("AI 언급 순위는 GenRank.com '학습 및 스킬 개발' 분야에서 여러 AI 답변에 자주 등장한 순서이며, AI가 추천했다는 뜻은 아닙니다. "
           "이 분야 질문은 직장인·중장년 대상입니다.")


def esc(s):
    return html.escape(str(s), quote=True)


def load_data():
    path = "data/data.json"
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def who(age):
    return "전 연령" if age == ALL else age


def josa(word, a, b):
    #받침 있으면 a, 없으면 b (예: 20대가, 전 연령이)
    ch = word[-1]
    if "가" <= ch <= "힣":
        return a if (ord(ch) - 0xAC00) % 28 else b
    return b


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
    return c["ai_rank"] is not None and c["ai_rank"] <= AI_CUT


def analyse(data, age):
    rows, rank = ranking(data, age)
    top = rows[:PEER_TOP]
    hits = [c for c in top if ai_in(c)]
    missed = [c for c in top if not ai_in(c)]
    ai_only = sorted([c for c in data["certs"] if ai_in(c) and c["code"] and rank.get(c["name"], 999) > PEER_TOP
                      and recv(c, age) >= MIN_N], key=lambda c: c["ai_rank"])
    thin = [c for c in data["certs"] if c["code"] and 0 < recv(c, age) < MIN_N]
    none = sorted([c for c in data["certs"] if not c["code"] and ai_in(c)], key=lambda c: c["ai_rank"])
    return {"rows": rows, "rank": rank, "top": top, "hits": hits, "missed": missed,
            "ai_only": ai_only, "thin": thin, "none": none}


def ai_text(c, total):
    if c["ai_rank"] is None:
        return f"AI 언급 {total}개 밖"
    return f"AI 언급 {c['ai_rank']}위"


def gr_link(c):
    if c.get("ai_slug"):
        return f"https://www.genrank.com/ko-kr/e/{urllib.parse.quote(c['ai_slug'])}"
    return GENRANK_PAGE


#공통 틀 관련
FONTS = ("<link rel='preconnect' href='https://cdn.jsdelivr.net'>"
         "<link rel='preconnect' href='https://fonts.gstatic.com' crossorigin>"
         "<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=DM+Sans:opsz,wght@9..40,400;9..40,500;9..40,700&display=swap'>"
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
    notices = ""
    if data.get("error"):
        pass                                      #갱신 실패는 화면에 띄우지 않음 (지난 데이터 그대로 보여 줌, 기록은 runs 표에)
    url = f"{SITE_URL}/{path}"
    root = "../" * path.count("/")
    nav = [("index.html", "grid", "처음 화면"), ("index.html#situ", "find", "나에게 맞는 자격증 찾기"),
           ("compare.html", "vs", "두 자격증 비교"), ("saved.html", "mark", "보관함"), ("index.html#sheet", "sheet", "나이대별 채점표"),
           ("index.html#about", "info", "데이터 출처와 기준")]
    side = "".join(f"<a href='{root}{h}' class='{'on' if h == now else ''}' aria-label='{t}'>{svg(i)}<span class='tip'>{t}</span></a>"
                   for h, i, t in nav)
    return f"""<!doctype html>
<html lang="ko"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}">{robots}
<link rel="canonical" href="{esc(url)}">
<meta property="og:type" content="website"><meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}"><meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{SITE_URL}/{og or 'og.png'}"><meta name="twitter:card" content="summary_large_image">
<script>try{{if(localStorage.getItem('cert-radar-theme')==='dark')document.documentElement.dataset.theme='dark'}}catch(e){{}}</script>
{FONTS}<link rel="stylesheet" href="{root}style.css">
</head><body data-built="{esc(data['updated'][:10])}">
<div class="frame">
<nav class="side" aria-label="메뉴"><a class="mark" href="{root}index.html" aria-label="{TITLE} 처음"><svg viewBox='0 0 24 24' width='24' height='24' fill='none' stroke='currentColor' stroke-width='1.8' stroke-linecap='round' aria-hidden='true'><circle cx='12' cy='12' r='8.5' opacity='.45'/><circle cx='12' cy='12' r='4.5' opacity='.7'/><path d='M12 12L18 6'/><circle cx='15.5' cy='8.5' r='1.6' fill='currentColor' stroke='none'/></svg></a>{side}
<button class="theme" type="button" aria-label="어두운 화면 켜기·끄기">{svg('moon')}</button></nav>
<div class="app">
<header class="top"><a class="title" href="{root}index.html">{TITLE}</a>
<span class="stamp">측정 주 <b>{esc(data['week'][5:].replace('-', '.'))}</b> · 취득 통계 <b>{esc(data['stat_year'])}년</b></span>
<a class="savedlink" href="{root}saved.html">{svg('mark')}보관함<span id="savedCount"></span></a></header>
{notices}
<main>{body}</main>
<footer><p>출처 <a href="{GENRANK_PAGE}">GenRank.com</a> AI 언급 순위(측정 주 {esc(data['week'])}) · 한국산업인력공단 국가자격취득자 현황({esc(data['stat_year'])}년)</p></footer>
</div></div>
<a class="fab" href="{root}saved.html" aria-label="보관함 열기">{svg('mark')}<span id="fabCount"></span></a>
<script src="{root}app.js"></script></body></html>"""


#카드 관련
def tint(name):
    if name.endswith("기능사"):
        return "t1"
    if name.endswith("기사"):
        return "t2"
    return "t3"


def grade(name):
    #검색용 등급·분야 이름
    for g in ("기능장", "기술사", "산업기사", "기능사", "기사"):
        if name.endswith(g):
            return g
    return "서비스 분야"


def ai_label(c, total):
    if c["ai_rank"] is None:
        return "언급 없음"
    return f"{c['ai_rank']}위"


def gap_view(c, p, total, n_rows):
    #AI 언급 순위와 실제 취득 순위를 한 줄 위에 점 두 개로 (로그 눈금, 1위가 왼쪽)
    import math
    top = max(total, n_rows, 2) + 1
    pos = lambda k: round(math.log(k) / math.log(top) * 100, 1)
    ai = c["ai_rank"]
    if ai is None:
        verdict, cls = "AI 답변에 없음 · 실제로는 많이 땀", "low"
    elif ai - p >= 10:
        verdict, cls = "실제 취득 순위가 더 높음 · AI가 덜 주목", "low"
    elif p - ai >= 10:
        verdict, cls = "AI 언급 순위가 더 높음 · AI가 더 주목", "high"
    else:
        verdict, cls = "AI 언급과 실제 취득이 비슷", "same"
    ai_dot = (f"<i class='d ai' style='left:{pos(ai)}%' title='AI 언급 {ai}위'></i>" if ai
              else "<i class='d ai none' style='left:100%' title='AI 언급 없음'></i>")
    return (f"<div class='gap {cls}'><div class='track'><i class='d real' style='left:{pos(p)}%' title='실제 취득 {p}위'></i>{ai_dot}</div>"
            f"<p class='gv'>{verdict}</p></div>")


def card(c, age, r, base, total, data, dark=False):
    n = recv(c, age)
    p = r["rank"][c["name"]]
    lead = recv(r["rows"][0], age) or 1
    gap = (c["ai_rank"] or total + 1) - p
    tags = []
    idx = index_of(c, age, base)
    if idx and idx >= INDEX_CUT:
        tags.append(f"<span class='tag'>{age} 평균의 {idx:.1f}배</span>")
    rt = rate(c, age)
    if rt is not None:
        tags.append(f"<span class='tag{' low' if rt < 30 else ''}'>합격률 {rt:g}%{' · 낮음' if rt < 30 else ''}</span>")
    if n < SMALL_N:
        tags.append("<span class='small'>표본 적음</span>")
    if dark:
        tags.insert(0, "<span class='tag flag'>많이 땄지만 AI 언급은 적음</span>")
    ai_cls = "hit" if ai_in(c) else "miss"
    return (f"<li class='card{' dark' if dark else ''}' data-name='{esc(c['name'])} {grade(c['name'])}' data-recv='{n}' "
            f"data-gap='{gap}' data-peer='{p}' data-ai='{c['ai_rank'] or 9999}'>"
            f"<div class='ctop'><span class='ico {tint(c['name'])}'>{esc(c['name'][0])}</span>"
            f"<span class='rk'>{who(age)} 취득 <b class='num'>{p}위</b></span>"
            f"<button class='save' data-code='{esc(c['code'])}' aria-pressed='false' aria-label='{esc(c['name'])} 보관함에 넣기'></button></div>"
            f"<a class='cname' href='cert/{esc(c['code'])}.html'>{esc(c['name'])}<span class='go' aria-hidden='true'>→</span></a>"
            f"<p class='bignum num'>{n:,}<small>명</small></p>"
            f"<p class='bigcap'>{data['stat_year']}년 {who(age)} 취득자 수</p>"
            f"<dl class='stats'><div class='{ai_cls}'><dt>AI 언급 순위</dt><dd class='num'>{ai_label(c, total)}{delta_html(c)}</dd></div>"
            f"<div><dt>취득 순위</dt><dd class='num'>{p}위</dd></div>"
            f"<div><dt>1위 대비</dt><dd class='num'>{round(n / lead * 100)}%</dd></div></dl>"
            f"{gap_view(c, p, total, len(r['rows']))}"
            f"<div class='cfoot'>{''.join(tags)}</div></li>")


def bubbles(top):
    marks = "".join(f"<i class='{'on' if ai_in(c) else ''}' title='취득 {i}위 {esc(c['name'])}'></i>"
                    for i, c in enumerate(top, 1))
    return f"<span class='marks' aria-hidden='true'>{marks}</span>"


def when_note(data):
    return (f"<p class='when'>AI 언급 데이터는 {esc(data['week'][:4])}년 {int(data['week'][5:7])}월 {int(data['week'][8:])}일 측정 주 기준이고, "
            f"실제 취득 데이터는 {esc(data['stat_year'])}년 통계입니다. 서로 다른 시점의 데이터를 비교한 참고 지표입니다.</p>")


def intro():
    return ("<section class='intro'><h1>AI가 주목한 자격증,<br>사람들은 실제로 무엇을 땄을까?</h1>"
            "<p class='lede'>AI 답변 속 자격증과 실제 취득 데이터를 나이대별로 비교해, 나에게 맞는 자격증을 찾아보세요.</p>"
            "<dl class='keys'><div><dt>AI 언급 순위</dt><dd>여러 AI 답변에 자주 등장한 순서 · GenRank.com</dd></div>"
            "<div><dt>실제 취득 순위</dt><dd>사람들이 실제로 자격증을 딴 수 · 한국산업인력공단</dd></div></dl></section>")


def pick_list(items, age, total, r):
    out = ""
    for c in items[:3]:
        sub = f"<span class='num'>{recv(c, age):,}</span>명 취득"
        out += (f"<li><a href='cert/{esc(c['code'])}.html'><span class='ico {tint(c['name'])}'>{esc(c['name'][0])}</span>"
                f"<span class='pn'><b>{esc(c['name'])}</b><small>{sub}</small></span>"
                f"<span class='pr'><span><small>AI 언급</small><b class='num'>{ai_label(c, total)}</b></span>"
                f"<span><small>{who(age)} 취득</small><b class='num'>{r['rank'][c['name']]}위</b></span></span></a></li>")
    return out


def compare(data, age, r):
    total = data["ai_total"]
    n, hit = len(r["top"]), len(r["hits"])
    year = data["stat_year"]
    if not n:
        return f"<section class='summary'><h2>{who(age)} 취득 통계가 부족해 비교하지 않았습니다.</h2></section>"
    lede = ""
    if r["missed"]:
        c = r["missed"][0]
        lede = (f"{who(age)} 취득 상위권인데 AI 답변에 잘 안 나오는 대표 자격증은 "
                f"<a href='cert/{esc(c['code'])}.html'>{esc(c['name'])}</a>(<b class='num'>{recv(c, age):,}</b>명)입니다.")
    peer = (f"<section class='box pick'><p class='kicker'>{who(age) + josa(who(age), '이', '가') if age != ALL else '모두가'} 주목하면 좋은 자격증</p>"
            f"<h2>{'또래는' if age != ALL else '사람들은'} 많이 땄지만 AI 언급은 적은 자격증</h2>"
            f"<p class='rule'>{who(age)} 취득 {PEER_TOP}위 안인데 AI 언급 순위는 {AI_CUT}위 밖이거나 없습니다. AI 답변만 보면 놓치기 쉬운 선택지입니다.</p>"
            f"<ul class='picks'>{pick_list(r['missed'], age, total, r)}</ul></section>") if r["missed"] else ""
    ai = (f"<section class='box pick'><p class='kicker'>AI 답변에서만 커 보이는 자격증</p>"
          f"<h2>AI 언급은 많지만 취득 순위는 낮은 시험</h2>"
          f"<p class='rule'>AI 언급 {AI_CUT}위 안인데 {who(age)} 취득은 {PEER_TOP}위 밖입니다.</p>"
          f"<ul class='picks'>{pick_list(r['ai_only'], age, total, r)}</ul></section>") if r["ai_only"] else ""
    return (f"<section class='summary'><div class='sl'><p class='kicker'>{year}년 {who(age)} 기준 · AI와 실제 취득 비교</p>"
            f"<h2>{who(age)} 취득 상위 {n}개 중 <em>{hit}개</em>는 AI 답변에도 자주 등장했습니다</h2>"
            f"<p class='lede'>{lede}</p></div>"
            f"<div class='scorebox'><span class='sk'>AI 언급과 실제 취득이 겹친 수</span>"
            f"<span class='big num'>{hit}<small>/{n}</small></span>{bubbles(r['top'])}"
            f"<span class='cap'>{who(age)} 취득 1~{n}위를 왼쪽부터 놓고, AI 언급 순위 {AI_CUT}위 안에도 든 것을 칠했습니다.</span></div></section>"
            + (f"<div class='duo'>{peer}{ai}</div>" if peer or ai else ""))


def split_none(items):
    cert, study = [], []
    for c in items:
        (cert if any(k in c["name"] for k in ("자격", "기사", "기능사", "급", "사", "SQLD", "ADsP", "SQLP")) else study).append(c)
    return cert, study


def panel(data, age, r, base, hidden):
    total = data["ai_total"]
    first_miss = r["missed"][0]["name"] if r["missed"] else None
    rows = r["rows"][:LIST_MAX]
    cards = "".join(card(c, age, r, base, total, data, dark=(c["name"] == first_miss)) for c in rows)
    more = (f"<button class='more' data-n='{len(rows) - SHOW}'>나머지 {len(rows) - SHOW}개 더 보기</button>"
            if len(rows) > SHOW else "")
    thin = ", ".join(esc(c["name"]) for c in r["thin"])
    cert, study = split_none(r["none"])
    li = lambda xs: "".join(f"<li><span>{esc(c['name'])}</span><span class='pair num'>AI 언급 {c['ai_rank']}위</span></li>" for c in xs)
    none = ""
    if cert or study:
        none = ("<section class='box nolist'><h2>취득 통계와 연결할 수 없는 AI 언급 항목</h2>"
                "<p class='rule'>한국산업인력공단이 시행하지 않아 큐넷 취득 통계가 없는 항목입니다. 비교에서는 뺐습니다.</p><div class='two'>"
                + (f"<div><h3>다른 기관 자격증</h3><p class='rule'>컴퓨터활용능력(대한상공회의소), SQLD(데이터산업진흥원) 등</p><ul class='pairs'>{li(cert)}</ul></div>" if cert else "")
                + (f"<div><h3>자격증이 아닌 학습 항목</h3><p class='rule'>언어·도구·강의처럼 시험이 없는 항목</p><ul class='pairs'>{li(study)}</ul></div>" if study else "")
                + "</div></section>")
    return (f"<div class='panel' data-age='{esc(age)}'{' hidden' if hidden else ''}>{compare(data, age, r)}"
            f"<SHEET></div><SPLIT><div class='panel' data-age='{esc(age)}'{' hidden' if hidden else ''}>"
            f"<section class='listsec'><div class='sechead'><div><h2>{who(age)} 취득자 많은 자격증 상위 {len(rows)}개</h2>"
            f"<p class='src'>실제 취득: 한국산업인력공단 {data['stat_year']}년 · AI 언급: GenRank.com 측정 주 {esc(data['week'])}</p></div>{toolbar()}</div>"
            f"<p class='legend2'><span><i class='real'></i>실제 취득 순위</span><span><i class='ai'></i>AI 언급 순위</span><span>왼쪽일수록 높은 순위</span></p>"
            f"<ol class='grid' data-show='{SHOW}'>{cards or '<li class=empty>이 나이대 취득 통계가 부족합니다.</li>'}</ol>"
            f"<p class='empty nohit' hidden>검색한 자격증이 이 나이대 목록에 없습니다.</p>{more}"
            + f"</section>{none}</div>")


def tabs(data, results, default):
    notes = data.get("age_notes") or {}
    out = ""
    for age in [ALL] + data["age_groups"]:
        empty = age != ALL and not results[age]["top"]
        out += (f"<label class='tab{' off' if empty else ''}'><input type='radio' name='age' value='{esc(age)}'"
                f"{' checked' if age == default else ''}{' disabled' if empty else ''}>"
                f"<span>{esc(age)}</span></label>")
    note = " · ".join(f"{esc(k)}는 {esc(v)}" for k, v in notes.items())
    return (f"<div class='agebar'><span class='agelab'>내 나이대</span><fieldset class='tabs'><legend class='sr'>나이대</legend>{out}</fieldset></div>"
            + (f"<p class='rule'>{note}</p>" if note else ""))


def toolbar():
    return (f"<div class='toolbar'><label class='search'>{svg('search')}"
            f"<input type='search' class='q' placeholder='자격증명·등급 검색 (예: 기능사)' aria-label='자격증 이름이나 등급으로 검색'></label>"
            f"<label class='sortsel'>정렬<select class='sort'><option value='peer'>취득 순위 순</option>"
            f"<option value='ai'>AI 언급 순위 순</option><option value='gap'>AI와 차이 큰 순</option>"
            f"<option value='name'>이름 순</option></select></label>"
            f"<div class='views' role='group' aria-label='보기 방식'>"
            f"<button type='button' data-view='list' aria-pressed='false' aria-label='목록으로 보기'>{svg('list')}</button>"
            f"<button type='button' data-view='cards' aria-pressed='true' aria-label='카드로 보기'>{svg('cards')}</button></div></div>")


def sheet_table(data, results):
    lines = ""
    for age in data["age_groups"]:
        r = results[age]
        marks = bubbles(r["top"]) if r["top"] else "<span class='marks none'>자료 부족</span>"
        pt = f"{len(r['hits'])}<small>/{len(r['top'])}</small>" if r["top"] else "–"
        lines += (f"<li><a href='?age={esc(age)}' data-age='{esc(age)}'><span class='lab num'>{esc(age)}</span>"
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
            find = (f"<p class='sheetfind'>AI 답변 속 자격증은 <b>{esc('·'.join(his))}</b>가 실제로 딴 자격증과 가장 많이 겹치고"
                    f"(<b class='num'>{n_hi}/{PEER_TOP}</b>), "
                    f"<b>{esc('·'.join(los))}</b>와는 가장 적게 겹칩니다(<b class='num'>{n_lo}/{PEER_TOP}</b>).</p>")
    return (f"<section class='box sheet'><div class='sechead'><div><p class='kicker'>나이대별 인기 자격증</p>"
            f"<h2>나이대마다 AI 언급과 얼마나 겹칠까</h2></div></div>{find}"
            f"<p class='rule'>각 줄은 그 나이대의 취득 1~{PEER_TOP}위입니다. 칠한 칸은 AI 언급 {AI_CUT}위 안에도 든 자격증, 숫자는 그 개수입니다. "
            f"줄을 누르면 그 나이대로 바뀝니다.</p><ol class='omr'>{lines}</ol></section>")


def asked(data):
    qs = data.get("questions") or []
    if not isinstance(qs, list) or not qs:
        return ""
    items = "".join(f"<li>“{esc(q)}”</li>" for q in qs)
    return (f"<section class='box asked'><div><p class='kicker'>비교 전에 알아 둘 점</p>"
            f"<h2>AI에게는 이런 질문을 했습니다</h2>"
            f"<p class='rule'>AI 언급 순위는 GenRank.com이 아래 {len(qs)}개 질문을 여러 AI에게 물어 답변에 나온 자격증을 센 결과입니다. "
            f"질문 대부분이 직장인·중장년을 향하고 있어, 나이대에 따라 AI 답변과 실제 취득이 다르게 겹칩니다. "
            f"이 차이가 이 서비스가 보여 주려는 것입니다.</p></div><ol class='qlist'>{items}</ol></section>")


def method(data):
    return (f"<section class='box method' id='about'><h2>데이터 출처와 산출 기준</h2><dl>"
            f"<div><dt>AI 언급 순위</dt><dd>GenRank.com '학습 및 스킬 개발' 분야에서 여러 AI 서비스 답변에 자격증·학습 항목이 등장한 순서입니다. "
            f"AI가 그 자격증을 '추천'했다는 뜻은 아니며, 이 분야 질문은 직장인·중장년 대상입니다. 측정 주 {esc(data['week'])}, 매주 갱신.</dd></div>"
            f"<div><dt>실제 취득 순위</dt><dd>한국산업인력공단 '국가자격취득자 현황' 공공데이터의 나이대별 취득자 수입니다. {esc(data['stat_year'])}년 1~12월 합계이며, 나이는 자격을 딴 때 기준입니다.</dd></div>"
            f"<div><dt>겹친 수 (예: 6/10)</dt><dd>그 나이대 취득 1~{PEER_TOP}위 중 AI 언급 순위 {AI_CUT}위 안에도 든 자격증 수입니다.</dd></div>"
            f"<div><dt>평균의 N배</dt><dd>이 자격증 취득자 중 그 나이대 비중을, 모든 자격증 평균 비중으로 나눈 값입니다. {INDEX_CUT}배 이상만 표시합니다.</dd></div>"
            f"<div><dt>작은 표본</dt><dd>취득 {MIN_N}명 미만은 순위에서 빼고, {SMALL_N}명 미만은 '표본 적음'으로 표시합니다.</dd></div></dl></section>")


def home(data):
    base = baselines(data)
    results = {age: analyse(data, age) for age in [ALL] + data["age_groups"]}
    default = "20대" if "20대" in data["age_groups"] and results["20대"]["top"] else ALL
    sheet = sheet_table(data, results)
    parts = [panel(data, age, results[age], base, age != default).replace("<SHEET>", sheet).split("<SPLIT>")
             for age in [ALL] + data["age_groups"]]
    upper, lower = "".join(p[0] for p in parts), "".join(p[1] for p in parts)
    #순서: 소개 → 나이대 → 결론·채점표(이 서비스만의 결과) → 질문 공개 → 내 상황 → 주간 변화 → 전체 목록 → 기준
    body = (f"{intro()}{when_note(data)}{tabs(data, results, default)}<div class='dday' id='dday' hidden></div>"
            f"{upper}{asked(data)}{situation(data)}{weekly(data)}{lower}{method(data)}")
    r = results[default]
    desc = (f"AI 답변에 자주 등장한 자격증과 실제 취득 순위를 10대부터 80대까지 나이대별로 비교합니다. "
            f"{who(default)} 취득 상위 {len(r['top'])}개 중 AI 언급이 겹친 건 {len(r['hits'])}개.")
    return page(f"{TITLE} · AI가 주목한 자격증, 사람들은 실제로 무엇을 땄을까", desc, "index.html", body, data, "index.html")


#내 상황·주간 변화·합격률 관련
GROUPS = [  #전공·관심 계열 → 큐넷 직무분야 낱말
    ("IT·소프트웨어", ["정보통신", "정보기술"]),
    ("전기·전자", ["전기", "전자"]),
    ("기계·장비·운전", ["기계", "운전", "운송", "건설기계"]),
    ("안전·에너지·환경", ["안전", "에너지", "환경"]),
    ("건설·건축", ["건설", "건축", "토목"]),
    ("식품·조리", ["식품", "음식", "조리"]),
    ("미용·서비스", ["이용", "미용", "숙박", "여행", "스포츠"]),
    ("상경·사회·상담", ["경영", "회계", "사무", "사회복지", "보건", "의료", "상담"]),
]
GUESS = [  #직무분야가 없을 때 이름으로 짐작
    ("정보처리", "정보통신"), ("빅데이터", "정보통신"), ("정보보안", "정보통신"), ("네트워크", "정보통신"),
    ("지게차", "건설기계"), ("굴착기", "건설기계"), ("전기", "전기·전자"), ("전자", "전기·전자"),
    ("공조냉동", "기계"), ("기계", "기계"), ("산업안전", "안전관리"), ("건설안전", "안전관리"),
    ("에너지", "환경·에너지"), ("제빵", "식품·가공"), ("제과", "식품·가공"), ("조리", "음식서비스"),
    ("미용", "이용·숙박·여행·오락·스포츠"), ("사회조사", "경영·회계·사무"), ("직업상담", "사회복지·종교"),
    ("임상심리", "보건·의료"), ("건축", "건설"), ("토목", "건설"),
]


def field_of(c):
    f = c.get("field") or ""
    if not f:
        f = next((v for k, v in GUESS if k in c["name"]), "")
    return f


def group_of(c):
    f = field_of(c)
    if not f:
        return ""
    if "건설기계" in f:
        return "기계·장비·운전"
    return next((g for g, keys in GROUPS if any(k in f for k in keys)), "")


def rate(c, age):
    if age == ALL:
        ex = sum((a.get("exam") or 0) for a in c["ages"].values())
        ps = sum((a.get("pass") or 0) for a in c["ages"].values())
        return round(ps / ex * 100, 1) if ex else None
    return (c["ages"].get(age) or {}).get("rate")


def delta(c):
    #지난 측정 주 대비 AI 언급 순위 변화 (+면 오름)
    t = [x["rank"] for x in c.get("ai_trend") or []]
    if len(t) < 2 or t[-1] is None:
        return None
    if t[-2] is None:
        return "new"
    return t[-2] - t[-1]


def delta_html(c):
    d = delta(c)
    if d == "new":
        return "<small class='dl up'>새로 등장</small>"
    if not d:
        return ""
    return f"<small class='dl {'up' if d > 0 else 'down'}'>{'▲' if d > 0 else '▼'}{abs(d)}</small>"


def weekly(data):
    moved = [(delta(c), c) for c in data["certs"] if delta(c) not in (None, 0)]
    if not moved:
        return ""
    new = [c for d, c in moved if d == "new"]
    num = sorted([(d, c) for d, c in moved if d != "new"], key=lambda x: -x[0])
    ups = [c for d, c in num if d > 0][:3] + new[:2]
    downs = [c for d, c in reversed(num) if d < 0][:3]
    weeks = [x["week"] for x in data["certs"][0].get("ai_trend") or []]
    prev = weeks[-2][5:].replace("-", ".") if len(weeks) > 1 else ""

    def chip(c):
        inner = f"<b>{esc(c['name'])}</b><span class='num'>{c['ai_rank']}위</span>{delta_html(c)}"
        return (f"<li><a href='cert/{esc(c['code'])}.html'>{inner}</a></li>" if c["code"] else f"<li><span>{inner}</span></li>")
    return (f"<section class='weekly box'><div class='wh'><p class='kicker'>이번 주 변화 · {prev} → {esc(data['week'][5:].replace('-', '.'))}</p>"
            f"<h2>AI 언급 순위가 크게 움직인 자격증</h2></div>"
            f"<div class='wl'><div><h3>오름</h3><ul>{''.join(chip(c) for c in ups) or '<li class=empty>없음</li>'}</ul></div>"
            f"<div><h3>내림</h3><ul>{''.join(chip(c) for c in downs) or '<li class=empty>없음</li>'}</ul></div></div></section>")


def situation(data):
    groups = "".join(f"<option value='{esc(g)}'>{esc(g)}</option>" for g, _ in GROUPS)
    return (f"<section class='box situ' id='situ'><div class='sechead'><div><p class='kicker'>내 상황으로 좁혀 보기</p>"
            f"<h2>나에게 맞는 자격증 찾기</h2></div></div>"
            f"<div class='qs'><label><span>관심 분야·전공</span><select data-k='group'><option value=''>상관없음</option>{groups}</select></label>"
            f"<label><span>목적</span><select data-k='goal'><option value=''>상관없음</option>"
            f"<option value='spec'>취업 스펙 (기사·산업기사·2급)</option><option value='skill'>바로 쓰는 기술 (기능사)</option></select></label>"
            f"<label><span>언제 시작할까</span><select data-k='when'><option value=''>상관없음</option>"
            f"<option value='90'>3개월 안에 접수</option><option value='180'>6개월 안에 접수</option></select></label></div>"
            f"<ol class='situlist'><li class='empty'>불러오는 중입니다.</li></ol></section>")


def og_image(data, c, ranks):
    #자격증마다 공유용 그림 (Pillow와 한글 글꼴이 있을 때만)
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False
    paths = [os.environ.get("OG_FONT", ""), "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
             "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc", "C:/Windows/Fonts/malgunbd.ttf",
             "/System/Library/Fonts/AppleSDGothicNeo.ttc"]
    font = next((p for p in paths if p and os.path.exists(p)), None)
    if not font:
        return False
    F = lambda n: ImageFont.truetype(font, n)
    img = Image.new("RGB", (1200, 630), "#f4f4f5")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((48, 48, 1152, 582), 36, fill="#ffffff")
    d.text((96, 92), "자격증 레이더", font=F(30), fill="#6b6b72")
    d.text((96, 150), c["name"], font=F(76), fill="#111113")
    age = "20대" if recv(c, "20대") else ALL
    n, p = recv(c, age), ranks.get(age, {}).get(c["name"])
    d.text((96, 290), f"{n:,}명", font=F(96), fill="#111113")
    d.text((96, 424), f"{data['stat_year']}년 {who(age)} 취득자" + (f" · 취득 {p}위" if p else ""), font=F(32), fill="#6b6b72")
    ai = f"AI 언급 {c['ai_rank']}위" if c["ai_rank"] else "AI 답변 언급 없음"
    w = d.textlength(ai, font=F(36))
    d.rounded_rectangle((96, 478, 96 + w + 48, 538), 14, fill="#111113")
    d.text((120, 486), ai, font=F(36), fill="#ffffff")
    d.text((1104, 500), "GenRank.com · 큐넷", font=F(24), fill="#9a9aa1", anchor="ra")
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
                    f"<span class='val'>{'자료 없음' if not n else '자료 부족'}</span><span class='rk'></span><span class='rt'></span></li>")
            continue
        small = " <span class='small'>표본 적음</span>" if n < SMALL_N else ""
        rate = f"{a['rate']}%" if a.get("rate") is not None else ""
        out += (f"<li class='{'peak' if age == peak else ''}'><span class='lab num'>{esc(age)}</span>"
                f"<span class='bar'><i style='--w:{max(1, round(n / top * 100))}%'></i></span>"
                f"<span class='val num'><b>{n:,}</b>명 · {a.get('share', '')}%{small}</span>"
                f"<span class='rk num'>{ranks[age].get(c['name'], '-')}위</span><span class='rt num'>{rate}</span></li>")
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


def detail(data, c, ranks):
    total = data["ai_total"]
    rows, peak = dist(data, c, ranks)
    trend = [t for t in c["ai_trend"] if t["rank"] is not None]
    trend_html = (" → ".join(f"<span class='num'>{esc(t['week'][5:].replace('-', '.'))}</span> {t['rank']}위" for t in trend[-4:])
                  if len(trend) > 1 else "순위 기록이 2주 이상 쌓이면 보여 줍니다.")
    today = date.today().isoformat()
    rounds = [r for r in clean_rounds(c["schedule"]) if stage(r, today) != "종료"]
    grade_name = grade(c["name"])
    tickets = ""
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
        tickets = (f"<li class='empty'>올해 남은 회차가 없고 다음 해 일정은 아직 발표 전입니다. "
                   f"<a href='{QNET_PAGE}' target='_blank' rel='noopener'>큐넷</a>에서 확인하세요.</li>")
    sched_note = (f"<p class='src'>한국산업인력공단 시험일정 공공데이터의 {esc(grade_name)} 등급 필기 일정입니다. "
                  f"종목마다 시행 회차가 다를 수 있으니 접수 전 <a href='{QNET_PAGE}' target='_blank' rel='noopener'>큐넷</a>에서 확인하세요.</p>")
    if peak:
        lede = (f"나이대별로 보면 {esc(peak)}{josa(peak, '이', '가')} 가장 많이 땄습니다. {data['stat_year']}년 {esc(peak)} 취득자 <b class='num'>{recv(c, peak):,}</b>명으로 "
                f"전체 취득자의 {(c['ages'][peak].get('share') or 0)}%를 차지합니다.")
    else:
        lede = "나이대별 취득 통계가 없습니다."
    ai_pill = (f"<span class='pill hit'>AI 언급 {c['ai_rank']}위</span>" if ai_in(c)
               else f"<span class='pill miss'>{'AI 언급 ' + str(c['ai_rank']) + '위' if c['ai_rank'] else f'AI 언급 {total}개 안에 없음'}</span>")
    body = f"""<a class="back" href="../index.html">{svg('back')}비교로 돌아가기</a>
<div class="dgrid">
<section class="box info"><div class="ctop"><span class="ico {tint(c['name'])} lg">{esc(c['name'][0])}</span>{ai_pill}</div>
<h1 class="certname">{esc(c['name'])}</h1><p class="lede">{lede}</p>
<div class="acts"><button class="btn save" data-code="{esc(c['code'])}" aria-pressed="false">보관함에 넣기</button>
<a class="btn ghost" href="{QNET_PAGE}" target="_blank" rel="noopener">큐넷에서 접수</a>
<a class="btn ghost" href="../compare.html?a={esc(c['code'])}">다른 자격증과 비교</a>
<button class="btn ghost share">링크 복사</button></div>
<h2>AI 언급 순위 변화</h2><p class="trend">{trend_html}</p>
<p class="rule"><a href="{esc(gr_link(c))}">GenRank.com 원본 보기</a></p>{when_note(data)}</section>
<section class="box"><h2>나이대별 {esc(data['stat_year'])}년 취득</h2>
<p class="rule">막대는 나이대별 취득자 수, 순위는 그 나이대 안에서 이 시험의 취득 순위입니다.</p>
<ol class="dist"><li class="dh"><span>나이</span><span>취득자</span><span></span><span>순위</span><span></span></li>{rows}</ol>
<p class="src">출처: 한국산업인력공단 국가자격취득자 현황 ({esc(data['stat_year'])}년, 최종 합격해 자격을 딴 사람 수)</p></section>
<section class="box wide"><h2>다가오는 시험</h2><ul class="tickets">{tickets}</ul>{sched_note}</section>
</div>"""
    a = c["ages"].get("20대") or {}
    desc = (f"{c['name']}: 20대 취득 {a['recv']:,}명, {ai_text(c, total)}. 10대~80대 나이대별 취득 통계와 다음 시험 일정."
            if a.get("recv") else f"{c['name']} 나이대별 취득 통계와 다음 시험 일정.")
    return page(f"{c['name']} · {TITLE}", desc, f"cert/{c['code']}.html", body, data, "",
                og=f"og/{c['code']}.png" if c["code"] in OG else None)


def saved(data):
    body = """<div class="summary"><div><p class="kicker">이 브라우저에만 저장됩니다</p><h1>보관함</h1>
<p class="lede">보관한 자격증과 다음 원서접수까지 남은 날입니다.</p></div></div>
<ol class="grid" id="savedList"><li class="empty">보관한 자격증이 없습니다. 카드 오른쪽 위 책갈피를 눌러 보관하세요.</li></ol>
<noscript><p class="notice">보관함은 자바스크립트가 켜져 있어야 보입니다.</p></noscript>"""
    return page(f"보관함 · {TITLE}", "보관한 자격증의 접수 D-day", "saved.html", body, data, "saved.html", noindex=True)


def compare_page(data):
    opts = "".join(f"<option value='{esc(c['code'])}'>{esc(c['name'])}</option>"
                   for c in sorted(data["certs"], key=lambda c: c["name"]) if c["code"])
    ages = "".join(f"<option value='{esc(a)}'{' selected' if a == '20대' else ''}>{esc(a)}</option>" for a in [ALL] + data["age_groups"])
    body = f"""<section class="intro"><p class="kicker">두 자격증 비교</p><h1>고민되는 두 자격증, 나란히 놓고 보기</h1>
<p class="lede">나이대별 취득자, AI 언급 순위, 다음 원서접수일을 한 화면에서 비교합니다.</p></section>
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
            ages[age] = {"n": n, "rank": rk, "rate": rate(c, age),
                         "share": (c["ages"].get(age) or {}).get("share") if age != ALL else None}
        d = delta(c)
        out[c["code"]] = {"name": c["name"], "recv": recv(c, "20대"), "ai": c["ai_rank"], "schedule": c["schedule"],
                          "group": group_of(c), "field": field_of(c), "grade": grade(c["name"]),
                          "delta": d, "ages": ages}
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
    for name in ("style.css", "app.js", "og.png"):
        shutil.copy(f"static/{name}", f"{OUT}/{name}")
    ranks = {age: ranking(data, age)[1] for age in [ALL] + data["age_groups"]}
    OG.clear()
    for c in data["certs"]:
        if c["code"] and og_image(data, c, ranks):
            OG.add(c["code"])
    pages = {"index.html": home(data), "saved.html": saved(data), "compare.html": compare_page(data)}
    for c in data["certs"]:
        if c["code"]:
            pages[f"cert/{c['code']}.html"] = detail(data, c, ranks)
    for path, text in pages.items():
        with open(f"{OUT}/{path}", "w", encoding="utf-8") as f:
            f.write(text)
    with open(f"{OUT}/certs.json", "w", encoding="utf-8") as f:
        json.dump(index_json(data, ranks), f, ensure_ascii=False)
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
