import re

#응시자격 판정 관련 (국가기술자격법 시행령 별표 4의2, 시행규칙 별표 11의4)
EDU = [("u3", "4년제 3학년"), ("u1", "4년제 1~2학년"), ("u4", "4년제 4학년 (마지막 학년)"), ("ug", "4년제 졸업"),
       ("c1", "전문대 재학 (마지막 학년 전)"), ("c2", "전문대 마지막 학년"), ("g2", "2년제 전문대 졸업"),
       ("g3", "3년제 전문대 졸업"), ("hs", "고졸 이하")]
CAREER = ["없음", "1년", "2년", "3년", "4년 이상"]
HAVE = ["없음", "기능사", "산업기사", "기사"]
OTHER = "그 밖의 분야"
OPEN = {"직업상담사2급", "사회조사분석사2급", "소비자전문상담사2급", "컨벤션기획사2급", "전자상거래관리사2급"}  #서비스 분야 중 제한 없는 종목


def level(name):
    n = re.sub(r"\s|\(.*\)", "", name)
    if n.endswith("산업기사"):
        return "산업기사"
    if n.endswith("기능사") or n in OPEN:
        return "없음"
    if n.endswith("기사"):
        return "기사"
    return None                                   #기능장, 기술사, 전문자격은 판정하지 않음


def judge(grade, edu, career, have, same):
    #돌려주는 값: (ok 볼 수 있음 | ask 확인 필요 | no 아직, 이유)
    if grade == "없음":
        return "ok", "학력과 경력을 따지지 않는 시험입니다."
    if grade == "기사":
        need = min([4] + [1] * (have == 2) + [3] * (have == 1) + [1] * (edu == "g3") + [2] * (edu in ("g2", "u3")))
        ok = edu in ("u4", "ug") or have == 3 or career >= need
        school = "4학년(마지막 학년)이 되면" if edu in ("u1", "u3") else ""
        credit = "학점은행제 106학점을 채우면"
    else:
        need = 1 if have == 1 else 2
        ok = edu in ("u3", "u4", "ug", "c2", "g2", "g3") or have >= 2 or career >= need
        school = "3학년이 되면" if edu == "u1" else "마지막 학년이 되면" if edu == "c1" else ""
        credit = "학점은행제 41학점을 채우면"
    if ok and same:
        return "ok", "고른 조건으로 응시자격이 됩니다."
    if ok:
        return "ask", "전공이나 경력이 이 분야로 인정되면 볼 수 있습니다."
    left = f"이 분야 실무를 {need - career}년 더 채우면"
    if school:
        return "no", (school if same else "관련 학과로 인정되면 " + school.replace("이 되면", "부터")) + (" 볼 수 있습니다." if same else " 볼 수 있습니다.")
    return "no", f"{left} 볼 수 있습니다. {credit} 더 빠를 수도 있습니다."


def table():
    #브라우저가 같은 규칙을 다시 짜지 않도록 모든 조합을 미리 계산
    texts, out = [], {}
    for g in ("없음", "산업기사", "기사"):
        for e, _ in EDU:
            for c in range(len(CAREER)):
                for h in range(len(HAVE)):
                    for s in (0, 1):
                        st, t = judge(g, e, c, h, s)
                        if t not in texts:
                            texts.append(t)
                        out[f"{g}|{e}|{c}|{h}|{s}"] = [st, texts.index(t)]
    return {"texts": texts, "rules": out}
