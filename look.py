import json, re, collections, glob
d = json.load(open(glob.glob("**/probe.json", recursive=True)[0]))
C = [a for a in d["answers"] if a["text"] and a["q"] in ("learning-best-general", "learning-best-general-2")]
GISA = r"(?:산업안전|정보처리|전기공사|전기|건설안전|소방설비|빅데이터분석|정보보안|건축|공조냉동기계|위험물|에너지관리|토목|조경|컬러리스트|품질경영|대기환경|수질환경|가스|용접|식품안전)(?:산업)?기사"
COND = r"응시\s*(?:자격|요건|조건|제한)|자격\s*요건|응시가?\s*제한|(?:학력|경력|학과|전공)[^.\n|]{0,25}(?:필요|요건|충족|제한|갖춰|있어야|따져|확인)|(?:제한|요건)[^.\n]{0,12}(?:경력|학력)"
T = collections.Counter(); N = collections.Counter(); per = collections.defaultdict(lambda: [0, 0]); no = []
for a in C:
    t = re.sub(r"\]\(https?://[^)]*\)", "]", a["text"]).replace("\\", "").replace("**", "")
    body = re.split(r"\n\s*\[1\]", t)[0]                      #끝의 출처 목록은 본문이 아님
    g = set(re.findall(GISA, body))
    if not g: continue
    c = bool(re.search(COND, body))
    T[a["q"]] += 1; N[a["q"]] += not c
    for x in g: per[x][0] += 1; per[x][1] += not c
    if not c: no.append((a["q"][-2:], a["ai"].split("/")[-1], a["week"], sorted(g), body))
print("기사 말한 답변", dict(T), "조건 없음", dict(N), "전체", len(C))
print(dict(sorted(per.items(), key=lambda x: -x[1][0])))
print("\n조건 없는 답변의 해당 부분")
for q, ai, w, g, b in no:
    print("\n#", q, ai, w, g)
    for l in b.split("\n"):
        if re.search(GISA, l): print("   ", l.strip()[:230])
print("\n조건 단서 될 만한데 못 잡은 문장")
for q, ai, w, g, b in no:
    for l in b.split("\n"):
        if re.search(r"학력|경력|전공|졸업|큐넷|Q-?Net", l): print(ai[:14], w[5:], "|", l.strip()[:200])
print(collections.Counter(n for a in C for n in set(a["ents"])).most_common(60))
