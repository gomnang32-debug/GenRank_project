import json, re, collections, glob
d = json.load(open(glob.glob("**/probe.json", recursive=True)[0]))
A = [a for a in d["answers"] if a["text"]]
C = [a for a in A if a["q"] in ("learning-best-general", "learning-best-general-2")]
print("전체", len(A), "자격증 두 질문", collections.Counter((a["q"], a["ai"].split("/")[-1]) for a in C))
P = {"공부기간": r"\d+\s*(?:~|-|∼|～)?\s*\d*\s*(?:개월|달|주일?|일)\s*(?:정도|이내|안에|만에|이면|면|준비|공부|단기|내외|완성|집중|소요|투자)|(?:준비|학습|공부)\s*기간",
     "쉬움": r"쉬[운워]|쉽|단기|비전공|독학|부담\s*(?:없|적)|노베이스|무난|입문",
     "합격률": r"합격률", "응시자격": r"응시\s*자격|응시\s*제한|응시\s*요건|자격\s*요건|실무\s*경력|관련\s*학과|경력\s*\d|학력|누구나|제한\s*(?:이)?\s*없",
     "비용": r"응시료|수수료|\d원", "일정": r"회차|접수|시험\s*일정|연\s*\d회|상시", "연봉취업": r"월급|연봉|월\s*\d+|취업률|수요"}
S = lambda t: [x.strip() for x in re.split(r"(?<=[.!?다요])\s+|\n+", t) if len(x.strip()) > 8]
for q in ("learning-best-general", "learning-best-general-2"):
    X = [a for a in C if a["q"] == q]
    print("\n###", q, len(X))
    for k, p in P.items():
        print(k, sum(bool(re.search(p, a["text"])) for a in X), "편")
for k in ("공부기간", "응시자격", "합격률", "쉬움"):
    print("\n==", k); seen = set(); n = 0
    for a in C:
        for x in S(a["text"]):
            if re.search(P[k], x) and x[:40] not in seen and n < 40:
                seen.add(x[:40]); n += 1; print(a["ai"].split("/")[-1][:14], a["week"][5:], "|", x[:170])
#기사·산업기사를 말하면서 응시자격을 함께 적었는지
print("\n== 응시자격 빠짐")
T = collections.Counter(); O = collections.Counter(); names = collections.Counter()
for a in C:
    g = set(re.findall(r"[가-힣]+(?:산업기사|기사)", a["text"])) - {"기사"}
    if g:
        T[a["q"], a["ai"].split("/")[-1]] += 1
        O[a["q"], a["ai"].split("/")[-1]] += bool(re.search(P["응시자격"], a["text"]))
        names.update(g)
for k in T: print(k, "말함", T[k], "응시자격 적음", O[k])
print(names.most_common(50))
print(collections.Counter(n for a in C for n in set(a["ents"])).most_common(70))
print("\n== 원문 하나씩"); done = set()
for a in C[::-1]:
    if (a["q"], a["ai"]) not in done and len(done) < 8:
        done.add((a["q"], a["ai"])); print("\n[", a["q"], a["ai"], a["week"], "]", a["text"][:1500])
