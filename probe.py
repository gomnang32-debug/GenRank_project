import json, re
from genrank import call
from collect import need
#자격증·공부를 묻는 질문을 찾아 답변 원문을 받아 봄 (시험용)
key = need("GENRANK_API_KEY")
cats, qs = {}, {}
for word in ("자격증", "시험", "공부", "취업"):
    r = call(key, "/categories", q=word, limit=100)
    for c in r.get("categories") or []:
        cats[c.get("key") or c.get("slug")] = c.get("name")
print("분야", len(cats), cats)
for k in list(cats)[:25]:
    try:
        for q in call(key, f"/categories/{k}/questions", limit=200).get("questions") or []:
            if re.search("자격증|기사|기능사|시험|공부|합격|인강|취업|재취업|이직", q["text"]):
                qs[q["slug"]] = (q["status"], q.get("weeks_measured"), k, q["text"])
    except RuntimeError as e:
        print(k, e)
for s, v in qs.items():
    print(s, v)
weeks = ["2026-10-25","2026-11-01","2026-11-08","2026-11-15","2026-11-22","2026-11-29","2026-12-06","2026-12-13","2026-12-20"]
out = []
main = [s for s, v in qs.items() if re.search("자격증|기사|기능사", v[3])]
for s in main:
    for w in weeks:
        try:
            r = call(key, f"/questions/{s}/results", week=w)
        except RuntimeError as e:
            print(s, w, e); continue
        for a in r.get("responses") or []:
            out.append({"q": s, "week": w, "ai": a["model_id"], "text": a.get("response_text"), "ents": [e["name"] for e in a.get("entities") or []]})
for s in [x for x in qs if x not in main][:30]:
    try:
        r = call(key, f"/questions/{s}/results")
        out += [{"q": s, "week": r["week_start"], "ai": a["model_id"], "text": a.get("response_text"), "ents": [e["name"] for e in a.get("entities") or []]} for a in r.get("responses") or []]
    except RuntimeError as e:
        print(s, e)
json.dump({"qs": qs, "answers": out}, open("probe.json", "w"), ensure_ascii=False)
print("답변", len(out))
