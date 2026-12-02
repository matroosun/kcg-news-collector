# kcg-news-collector

매일 아침 07:07(KST) GitHub Actions가 네이버 뉴스 검색 API로
해양경찰 관련 기사(전날 07:00 ~ 당일 07:00)를 모아 `data/latest.json`에 저장합니다.
Claude 예약 작업이 이 파일을 읽어 등급별 브리핑을 만듭니다.

- 검색어 수정: `collect.py`의 `QUERIES`
- 네이버 키: Settings → Secrets → `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`
- 수동 실행: Actions → 해경 뉴스 수집 → Run workflow
