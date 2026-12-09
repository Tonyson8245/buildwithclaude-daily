# 오늘의 buildwithclaude — 데일리 브리핑 사이트

- 사이트: https://tonyson8245.github.io/buildwithclaude-daily/
- 날짜별 페이지(2단계): https://tonyson8245.github.io/buildwithclaude-daily/daily/YYYY-MM-DD.html
- 항목 상세 페이지(3단계): https://tonyson8245.github.io/buildwithclaude-daily/daily/YYYY-MM-DD/<slug>.html

buildwithclaude.com 에서 매일 새로 소개한 Claude Code 스킬 · MCP 서버 · 플러그인 마켓플레이스를
초급 개발자 눈높이의 한국어 설명과 설명 이미지로 정리하는 정적 사이트예요.
빌드 도구 없이 순수 HTML/CSS 이고, GitHub Pages(main 브랜치 루트)로 배포돼요.

## 페이지 구조 (3단계)

```
1단계  index.html                     날짜별 목록 (최신순, 항목 수·카테고리 요약)
2단계  daily/YYYY-MM-DD.html          그 날의 항목 목록 — 이름 · 카테고리 배지 · 한 줄 간편설명 · 첫 이미지 썸네일
3단계  daily/YYYY-MM-DD/<slug>.html   항목 상세 — 전체 초급 설명 · 태그 · 링크 · 설명 이미지(눌러서 크게) · 출처
                                      경로 표시: 목록 › 날짜 › 항목, 같은 날 안에서 이전/다음 항목 이동
```

- 2단계 카드의 한 줄 간편설명은 데이터의 `tagline` 을 써요. `tagline` 이 없으면 `description` 의 첫 문장을 자동으로 써요.
- 설명·이미지가 없는 지난 날짜(12/2~12/8)도 같은 구조예요. 상세 페이지에는 이름·카테고리·링크와 안내 문구만 보여요.

## 파일 구조

```
index.html                 1단계 날짜별 목록 — 자동 생성
daily/YYYY-MM-DD.html      2단계 날짜 페이지 — 자동 생성
daily/YYYY-MM-DD/*.html    3단계 항목 상세 페이지 — 자동 생성
data/YYYY-MM-DD.json       날짜별 데이터 (원본, 여기를 작성)
images/YYYY-MM-DD/         항목별 설명 이미지
assets/style.css           스타일
tools/publish.py           생성 + 커밋 + 푸시 스크립트
.nojekyll                  GitHub Pages 의 Jekyll 처리 끄기
```

`index.html` 과 `daily/` 안의 HTML 은 `tools/publish.py` 가 `data/*.json` 으로 매번 새로 만들어요. 직접 고치지 마세요.

## 매일 배포 방법 (자동 루틴용)

1. 오늘 날짜 데이터 파일을 작성: `data/YYYY-MM-DD.json` (아래 스키마)
2. 항목별 설명 이미지를 `/workspace/buildwithclaude/images/YYYY-MM-DD/<slug>-<번호>.png` 에 저장
   (또는 저장소의 `images/YYYY-MM-DD/` 에 직접 넣어도 됨)
3. 저장소에서 실행:

```bash
cd /workspace/buildwithclaude-site
python3 tools/publish.py --date YYYY-MM-DD
```

스크립트가 하는 일
- `/workspace/buildwithclaude/images/YYYY-MM-DD/` 의 이미지를 `images/YYYY-MM-DD/` 로 복사
- `data/*.json` 전체로 `index.html`(1단계), 모든 `daily/YYYY-MM-DD.html`(2단계), `daily/YYYY-MM-DD/<slug>.html`(3단계)을 다시 생성. 데이터에서 빠진 날짜·항목의 페이지는 삭제
- 변경 사항을 커밋하고 `main` 으로 푸시 (토큰: 환경변수 `GH_BWC_DAILY_TOKEN`, 출력하지 않고 `.git/config` 에도 남기지 않음)
- 끝에 날짜 페이지와 항목 상세 페이지 URL 을 출력

옵션
- `--no-push` : 커밋까지만
- `--no-commit` : 생성만 (로컬 확인용)
- `-m "메시지"` : 커밋 메시지 지정

새로 소개할 항목이 없는 날: `data/YYYY-MM-DD.json` 을 만들지 않거나 `"items": []` 로 두고
`python3 tools/publish.py --date YYYY-MM-DD` 를 실행하면 "새로 소개할 항목이 없어요" 를 출력하고
날짜 페이지 없이 정상 종료(exit 0)해요.

## 데이터 스키마 — `data/YYYY-MM-DD.json`

```json
{
  "date": "2026-12-09",
  "title": "오늘의 buildwithclaude",
  "summary": "새로 소개하는 항목 6개 · 스킬 2 · MCP 서버 2 · 플러그인 마켓플레이스 2",
  "note": "(선택) 페이지 위에 노란 안내 상자로 표시할 문구",
  "items": [
    {
      "slug": "remotion-markup",
      "name": "remotion-markup",
      "category": "skill",
      "tagline": "한 줄 설명 (선택)",
      "description": "초급자용 한국어 설명 (아래 텍스트 규칙 참고)",
      "tags": ["설치 955 (사이트 표기)"],
      "links": [
        {"label": "buildwithclaude 스킬 페이지", "url": "https://buildwithclaude.com/skill/remotion-markup"}
      ],
      "images": [
        "images/2026-12-09/remotion-markup-1.png",
        "images/2026-12-09/remotion-markup-2.png"
      ],
      "source": "buildwithclaude 스킬 페이지 / remotion-dev/skills README"
    }
  ]
}
```

| 필드 | 필수 | 설명 |
|---|---|---|
| `date` | 권장 | `YYYY-MM-DD`. 파일 이름과 같게. 없으면 파일 이름 사용 |
| `title` | 선택 | 현재 화면에는 쓰지 않음 |
| `summary` | 선택 | 날짜 페이지 상단 부제. 없으면 항목 수를 자동 계산 |
| `note` | 선택 | 페이지 위 안내 문구 (예: 설명 본문이 없는 지난 날짜) |
| `items[]` | 필수 | 소개 항목. 비어 있으면 그 날짜는 페이지를 만들지 않음 |
| `items[].slug` | 필수 | 영문 소문자·숫자·하이픈. 상세 페이지 파일 이름(`daily/<date>/<slug>.html`)과 이미지 파일 이름에 사용. 하루 안에서 겹치면 자동으로 `-2` 를 붙임 |
| `items[].name` | 필수 | 화면에 보이는 이름 |
| `items[].category` | 필수 | `skill` \| `mcp` \| `plugin` (배지 색·그룹 순서) |
| `items[].tagline` | 선택 | 한 줄 간편설명. 2단계 날짜 페이지 카드와 3단계 상세 페이지 상단에 표시. 없으면 `description` 첫 문장 사용 |
| `items[].description` | 선택 | 본문. 간단한 텍스트 규칙 지원 (아래) |
| `items[].tags` | 선택 | 점선 태그 목록 (지표, 참고 메모 등) |
| `items[].links` | 선택 | `{"label","url"}` 목록 (문자열 URL 만 넣어도 됨) |
| `items[].images` | 선택 | 저장소 기준 경로 목록, 표시 순서대로. 파일 이름만 쓰면 `images/<date>/` 로 간주. `{"src","alt"}` 형태도 가능 |
| `items[].source` | 선택 | 카드 맨 아래 "출처:" 문구 |

`description` 텍스트 규칙
- 빈 줄 → 새 문단
- `- ` 로 시작하는 줄 → 목록
- `1. ` 처럼 숫자로 시작하는 줄 → 번호 목록
- 한 줄 전체가 `**...**` → 소제목
- 줄 안의 `**굵게**`, `` `코드` `` 지원. 그 밖의 HTML 문자는 자동으로 이스케이프

## 지난 날짜

2026-12-02 ~ 2026-12-08 은 소개 기록(`seen.json`)에 있는 항목 이름·카테고리·링크만 실었어요.
당시 한국어 설명 본문은 저장된 파일이 없어 적지 않았어요.
