import json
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


def main():
    key = need("GENRANK_API_KEY")
    listed = call(key, f"/categories/{CATEGORY}/questions").get("questions") or []
    for q in listed:
        print(f"  {q['status']:8} 공개={((q.get('gate') or {}).get('published'))} {q.get('weeks_measured')}주 {q['slug']} | {q['text']}")
    out = {"questions": []}
    for q in listed:
        if q["status"] != "active" or not (q.get("gate") or {}).get("published"):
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
    print(f"저장: {OUT} (질문 {len(out['questions'])}개, 지난 순위 {len(out['weeks'])}주)")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, KeyError) as e:   #실패하면 지난 파일을 그대로 둠
        print(f"GenRank 상세 갱신 실패, 지난 데이터를 유지합니다: {e}")
