import json
import os
import urllib.error
import urllib.parse
import urllib.request

#접속 관련 (키는 환경변수로만 받음, 비밀 키라 브라우저나 저장소에 두면 안 됨)
URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
KEY = os.environ.get("SUPABASE_SECRET_KEY", "").strip()


def enabled():
    return bool(URL and KEY)


def _call(method, table, query="", body=None, prefer=None):
    head = {"apikey": KEY, "Content-Type": "application/json", "User-Agent": "cert-radar/1.0"}
    if not KEY.startswith("sb_"):                 #예전 service_role 키는 Authorization도 필요
        head["Authorization"] = f"Bearer {KEY}"
    if prefer:
        head["Prefer"] = prefer
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    req = urllib.request.Request(f"{URL}/rest/v1/{table}{query}", data=data, headers=head, method=method)
    try:
        with urllib.request.urlopen(req, timeout=40) as res:
            text = res.read().decode("utf-8")
            return json.loads(text) if text else None
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:200]
        raise RuntimeError(f"Supabase {table} {method} 실패 {e.code}: {detail}")
    except urllib.error.URLError as e:
        raise RuntimeError(f"Supabase 연결 실패: {e.reason}")


def select(table, **params):
    rows, start = [], 0
    while True:                                   #한 번에 1,000개씩 끊어 읽기
        query = "?" + urllib.parse.urlencode({**params, "limit": 1000, "offset": start})
        part = _call("GET", table, query) or []
        rows += part
        if len(part) < 1000:
            return rows
        start += 1000


def upsert(table, rows, key):
    for i in range(0, len(rows), 500):            #같은 키가 있으면 덮어쓰기
        _call("POST", table, f"?on_conflict={key}", rows[i:i + 500],
              "resolution=merge-duplicates,return=minimal")


def insert(table, row):
    _call("POST", table, "", row, "return=minimal")
