"""해양경찰 아침 뉴스 수집기.

GitHub Actions에서 실행된다. 네이버 뉴스 검색 API(공식)로
'전날 07:00 ~ 당일 07:00 (KST)' 기사를 모아 data/ 폴더에 JSON으로 저장한다.
네이버 키는 GitHub Secrets(NAVER_CLIENT_ID, NAVER_CLIENT_SECRET)에서만 읽는다.
"""

import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

KST = timezone(timedelta(hours=9))

# 파트별 검색어. 필요하면 여기만 고치면 된다.
QUERIES = {
    "전국": [
        "해양경찰", "해경", "해양경찰청", "해경청장", "해경 구조", "해경 실종",
        "해경 불법조업", "해경 나포", "해경 논란", "해경 비판", "해경 징계",
        "중부해경", "서해해경", "남해해경", "동해해경",
    ],
    "제주": [
        "제주해경", "제주해양경찰서", "서귀포해경", "서귀포해양경찰서",
        "제주지방해양경찰청", "제주해경청",
    ],
}

# '해경'이 들어가도 우리 해경이 아닌 기사(중국 해경 등)를 걸러낼 단어
EXCLUDE = ["中 해경", "중국 해경", "중국해경", "日 해상보안청", "대만 해순서", "필리핀 해경"]

API = "https://openapi.naver.com/v1/search/news.json"


def window(now: datetime) -> tuple[datetime, datetime]:
    end = now.astimezone(KST).replace(hour=7, minute=0, second=0, microsecond=0)
    if now.astimezone(KST) < end:  # 07시 전에 돌리면 전날 기준
        end -= timedelta(days=1)
    return end - timedelta(days=1), end


def clean(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def search(query: str, cid: str, secret: str, start_at: datetime) -> list[dict]:
    items, start = [], 1
    while start <= 1000:
        url = f"{API}?" + urllib.parse.urlencode(
            {"query": query, "display": 100, "start": start, "sort": "date"}
        )
        req = urllib.request.Request(
            url, headers={"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": secret}
        )
        with urllib.request.urlopen(req, timeout=20) as r:
            batch = json.load(r).get("items", [])
        if not batch:
            break
        items.extend(batch)
        oldest = parsedate_to_datetime(batch[-1]["pubDate"])
        if oldest < start_at or len(batch) < 100:  # 날짜순이라 기간 밖이면 중단
            break
        start += 100
        time.sleep(0.2)
    return items


def main() -> int:
    cid = os.environ.get("NAVER_CLIENT_ID")
    secret = os.environ.get("NAVER_CLIENT_SECRET")
    missing = [n for n, v in (("NAVER_CLIENT_ID", cid), ("NAVER_CLIENT_SECRET", secret)) if not v]

    start_at, end_at = window(datetime.now(KST))
    articles: dict[str, dict] = {}
    errors = []

    if missing:
        errors.append("시크릿 없음: " + ", ".join(missing))
    for part, queries in ({} if missing else QUERIES).items():
        for q in queries:
            try:
                found = search(q, cid, secret, start_at)
            except urllib.error.HTTPError as e:  # 한 검색어가 실패해도 나머지는 계속
                body = e.read().decode("utf-8", "replace")[:200]
                errors.append(f"{q}: HTTP {e.code} {body}")
                continue
            except Exception as e:
                errors.append(f"{q}: {type(e).__name__} {e}")
                continue
            for it in found:
                pub = parsedate_to_datetime(it["pubDate"]).astimezone(KST)
                if not (start_at <= pub < end_at):
                    continue
                title = clean(it["title"])
                if any(x in title for x in EXCLUDE):
                    continue
                link = it.get("originallink") or it["link"]
                a = articles.setdefault(link, {
                    "title": title,
                    "description": clean(it["description"]),
                    "pub_kst": pub.strftime("%Y-%m-%d %H:%M"),
                    "link": link,
                    "naver_link": it["link"],
                    "parts": [],
                    "queries": [],
                })
                if part not in a["parts"]:
                    a["parts"].append(part)
                if q not in a["queries"]:
                    a["queries"].append(q)
            time.sleep(0.2)

    result = {
        "generated_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
        "window_kst": [start_at.strftime("%Y-%m-%d %H:%M"), end_at.strftime("%Y-%m-%d %H:%M")],
        "count": len(articles),
        "errors": errors,
        "articles": sorted(articles.values(), key=lambda a: a["pub_kst"], reverse=True),
    }
    out = Path("data")
    out.mkdir(exist_ok=True)
    text = json.dumps(result, ensure_ascii=False, indent=1)
    (out / f"{end_at:%Y-%m-%d}.json").write_text(text, encoding="utf-8")
    (out / "latest.json").write_text(text, encoding="utf-8")
    print(f"{result['window_kst']} 기사 {result['count']}건, 오류 {len(errors)}건")
    (out / "status.json").write_text(json.dumps({
        "generated_kst": result["generated_kst"], "count": result["count"],
        "errors": errors[:10]}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
