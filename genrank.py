import json
import os
import re
import time
import urllib.parse

from collect import CATEGORY, GENRANK, fetch, need, save

#질문별·AI별 답변 집계와 지난 순위를 받아 data/genrank.json에 저장 (공단 통계 수집과 따로 돌아감)
OUT = "data/genrank.json"
WEEKS = 12                                        #지난 순위를 몇 주치 볼지


def call(key, path, **params):
    query = urllib.parse.urlencode({"language": "ko", **params})
    res = json.loads(fetch(f"{GENRANK}{path}?{query}", {"Authorization": f"Bearer {key}"}))
    time.sleep(2.2)                               #분당 30회 한도
    return res


def question(key, slug):
    res = call(key, f"/questions/{slug}/results")
    names = {e["id"]: {"name": e["name"], "slug": e.get("slug")} for e in res.get("entities") or []}
    for r in res.get("responses") or []:
        for e in r.get("entities") or []:
            names.setdefault(e["id"], {"name": e["name"], "slug": e.get("slug")})
    four = res.get("cells_4w") or {}
    cells = [{"id": c["entity_id"], "ai": c["model_id"], "trials": c["trials"], "mentions": c["mentions"], "mean": c.get("mean_rank")}
             for c in four.get("cells") or [] if c.get("mentions")]
    trials = {}
    for c in four.get("cells") or []:             #AI마다 최근 4주 동안 답변한 횟수
        trials[c["model_id"]] = max(trials.get(c["model_id"], 0), c["trials"] or 0)
    domains = {}
    for r in res.get("responses") or []:
        for d in {c.get("domain") for c in r.get("citations") or [] if c.get("domain")}:
            domains[d] = domains.get(d, 0) + 1
    q = res["question"]
    return {"slug": q["slug"], "text": q["text"], "week": res.get("week_start"), "from": four.get("from_week"), "to": four.get("to_week"),
            "models": [{"id": m["model_id"], "name": m["name"], "weight": m.get("weight")} for m in res.get("models") or []],
            "trials": trials, "names": names, "cells": cells,
            "domains": sorted(domains.items(), key=lambda x: -x[1])[:20]}


#답변 원문 관련 (원문은 저장하지 않고, 어떤 자격증을 말했는지와 응시 조건을 적었는지만 남김)
ANSWERS = "data/answers.json"
FORM = 2                                          #뽑는 방식이 바뀌면 올려서 처음부터 다시 받음
KEEP = 9                                          #몇 주치 답변을 볼지
ASK = ("learning-best-general", "learning-best-general-2")
COND = re.compile(r"응시\s*(?:자격|요건|조건|제한)|자격\s*요건|응시가?\s*제한|(?:학력|경력|학과|전공)[^.\n|]{0,25}(?:필요|요건|충족|제한|갖춰|있어야|따져|확인)"
                  r"|(?:제한|요건)[^.\n]{0,12}(?:경력|학력)")


def clean(text):
    text = re.sub(r"\]\(https?://[^)]*\)", "]", text).replace("\\", "").replace("**", "")
    return re.split(r"\n\s*\[1\]", text)[0]          #끝에 붙은 출처 목록은 답변이 아님


def read_answer(text, names):
    body, rest, found = clean(text), clean(text), []
    for n in names:                               #긴 이름부터 찾고 지워서 겹쳐 세지 않음
        look = re.sub(r"(?<=\D)(?=\d)", lambda m: r"\s*", n)  #"직업상담사 2급"처럼 띄어 쓴 것도 찾음
        if re.search(look, rest):
            found.append(n)
            rest = re.sub(look, "#", rest)
    hard = [n for n in found if n.endswith("기사")]    #기사와 산업기사만 응시 조건이 있음
    cond = bool(COND.search(body))
    line = ""
    if hard and not cond:                         #조건이 빠진 답변은 근거로 한 줄만 짧게 남김
        lines = [re.sub(r"\s*\[[\d, ]+\]|^[\s*\-|#\d.]+|[\s|]+$", "", x) for x in body.split("\n") if any(n in x for n in hard)]
        line = max(lines, key=lambda x: min(len(x), 90))[:90]
    return {"certs": found, "cond": cond, "line": line}


def answers(key, weeks):
    with open("data/data.json", encoding="utf-8") as f:
        certs = json.load(f)["certs"]
    names = sorted({re.sub(r"\(.*\)", "", c["name"]) for c in certs if c.get("code")}, key=lambda n: (-len(n), n))
    old = []
    if os.path.exists(ANSWERS):
        with open(ANSWERS, encoding="utf-8") as f:
            saved = json.load(f)
        old = saved["answers"] if saved.get("form") == FORM else []
    weeks = weeks[-KEEP:]
    out = [a for a in old if a["week"] in weeks]
    have = {(a["q"], a["week"]) for a in out}
    for slug in ASK:
        for w in weeks:
            if (slug, w) in have:
                continue
            try:
                res = call(key, f"/questions/{slug}/results", week=w)
            except RuntimeError as e:             #그 주에 재지 않은 질문
                print(f"  {slug} {w} 건너뜀: {e}")
                continue
            for r in res.get("responses") or []:
                if r.get("response_text"):
                    out.append({"q": slug, "week": w, "ai": r["model_id"], **read_answer(r["response_text"], names)})
    save(ANSWERS, {"form": FORM, "weeks": weeks, "answers": out})
    print(f"저장: {ANSWERS} (답변 {len(out)}편)")


def main():
    key = need("GENRANK_API_KEY")
    listed = call(key, f"/categories/{CATEGORY}/questions").get("questions") or []
    for q in listed:
        print(f"  {q['status']:8} {q.get('weeks_measured')}주 {q['slug']} | {q['text']}")
    out = {"questions": []}
    for q in listed:
        if q["status"] != "active":               #폐기된 질문은 순위에 들어가지 않음
            continue
        try:
            out["questions"].append(question(key, q["slug"]))
        except (RuntimeError, ValueError, KeyError) as e:
            print(f"  {q['slug']} 받지 못함: {e}")
    if not out["questions"]:
        raise RuntimeError("질문별 답변을 하나도 받지 못함")
    past = call(key, f"/categories/{CATEGORY}/history", weeks=WEEKS, top=50)
    who = {e["id"]: e["name"] for e in past.get("entities") or []}
    trend = {}
    for p in past.get("points") or []:
        if p["entity_id"] in who:
            trend.setdefault(who[p["entity_id"]], {})[p["week_start"]] = p["rank"]
    out["weeks"] = [w["week_start"] for w in past.get("weeks") or []]
    out["versions"] = {w["week_start"]: w.get("methodology_version") for w in past.get("weeks") or []}
    out["trend"] = trend
    save(OUT, out)
    answers(key, out["weeks"])
    print(f"저장: {OUT} (질문 {len(out['questions'])}개, 지난 순위 {len(out['weeks'])}주)")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, KeyError) as e:   #실패하면 지난 파일을 그대로 둠
        print(f"GenRank 상세 갱신 실패, 지난 데이터를 유지합니다: {e}")
