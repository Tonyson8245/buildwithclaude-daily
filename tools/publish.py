#!/usr/bin/env python3
"""buildwithclaude 데일리 브리핑 사이트 생성 + 배포 스크립트.

사용법
  python3 tools/publish.py --date 2026-12-09            # 생성 → 커밋 → 푸시
  python3 tools/publish.py --no-push                     # 생성 + 커밋만 (푸시 안 함)
  python3 tools/publish.py --no-commit                   # 생성만 (로컬 확인용)
  python3 tools/publish.py --date 2026-12-10             # data/2026-12-10.json 이 없거나 items 가 비어 있으면
                                                         # "새로 소개할 항목 없음"으로 처리하고 정상 종료(exit 0)

입력:  data/YYYY-MM-DD.json  (스키마는 README.md 참고)
출력:  index.html (1단계 날짜별 목록), daily/YYYY-MM-DD.html (2단계 항목 간편설명),
         daily/YYYY-MM-DD/<slug>.html (3단계 항목 상세), images/YYYY-MM-DD/*.png
토큰:  환경변수 GH_BWC_DAILY_TOKEN (푸시 때만 사용, 절대 출력하지 않음)
"""
import argparse, datetime, html, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # 저장소 루트 (/workspace/buildwithclaude-site)
DATA = ROOT / "data"
DAILY = ROOT / "daily"
IMAGES = ROOT / "images"
SRC_IMAGES = Path("/workspace/buildwithclaude/images")  # 이미지 원본 위치
REPO = "Tonyson8245/buildwithclaude-daily"
BRANCH = "main"
SITE_URL = "https://tonyson8245.github.io/buildwithclaude-daily/"
TOKEN_ENV = "GH_BWC_DAILY_TOKEN"

CATS = {
    "skill":  {"label": "스킬", "c": "#3B4CCA", "cl": "#EAECFB"},
    "mcp":    {"label": "MCP 서버", "c": "#0E9F8E", "cl": "#E1F5F2"},
    "plugin": {"label": "플러그인 마켓플레이스", "c": "#E08A1E", "cl": "#FCF0DC"},
}
CAT_ORDER = ["skill", "mcp", "plugin"]
WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ---------------------------------------------------------------- helpers
def e(s):
    return html.escape(str(s), quote=True)


def inline(s):
    """아주 작은 마크다운: **굵게**, `코드`. 나머지는 HTML 이스케이프."""
    s = e(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    return s


def render_text(text):
    """설명 텍스트 → HTML.
    빈 줄 = 문단 구분, '- ' = 목록, '1. ' = 번호 목록, 한 줄 전체가 **...** = 소제목."""
    if not text:
        return ""
    out, buf, mode = [], [], None

    def flush():
        nonlocal mode
        if buf:
            if mode == "ul":
                out.append("<ul>" + "".join(f"<li>{x}</li>" for x in buf) + "</ul>")
            elif mode == "ol":
                out.append("<ol>" + "".join(f"<li>{x}</li>" for x in buf) + "</ol>")
            else:
                out.append("<p>" + "<br>".join(buf) + "</p>")
            buf.clear()
        mode = None

    for raw in str(text).strip().splitlines():
        st = raw.strip()
        if not st:
            flush()
            continue
        mh = re.fullmatch(r"\*\*(.+)\*\*", st)
        if mh:
            flush()
            out.append(f'<h4 class="sub">{inline(mh.group(1))}</h4>')
            continue
        if st.startswith("- "):
            m, content = "ul", inline(st[2:])
        elif re.match(r"^\d+[.)]\s", st):
            m, content = "ol", inline(re.sub(r"^\d+[.)]\s", "", st))
        else:
            m, content = "p", inline(st)
        if m != mode:
            flush()
            mode = m
        buf.append(content)
    flush()
    return "\n".join(out)


def fmt_date(d):
    dt = datetime.date.fromisoformat(d)
    return f"{dt.year}년 {dt.month}월 {dt.day}일 ({WEEKDAYS[dt.weekday()]})"


def cat_info(c):
    return CATS.get(c, {"label": c or "기타", "c": "#6B7280", "cl": "#EFEFF3"})


def load_days():
    days = []
    for p in sorted(DATA.glob("*.json")):
        if not DATE_RE.match(p.stem):
            print(f"건너뜀(날짜 형식 아님): {p.name}")
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception as ex:
            print(f"경고: {p.name} JSON 파싱 실패 → 건너뜀 ({ex})")
            continue
        d.setdefault("date", p.stem)
        d["items"] = [it for it in (d.get("items") or []) if isinstance(it, dict)]
        if not d["items"]:
            print(f"{d['date']}: 항목 없음 → 페이지 만들지 않음")
            continue
        days.append(d)
    days.sort(key=lambda d: d["date"], reverse=True)
    return days


def validate_day(d):
    problems = []
    for i, it in enumerate(d["items"]):
        for k in ("slug", "name", "category"):
            if not it.get(k):
                problems.append(f"{d['date']} items[{i}]: '{k}' 없음")
        if it.get("category") and it["category"] not in CATS:
            problems.append(f"{d['date']} items[{i}]: category '{it['category']}' 는 skill|mcp|plugin 중 하나여야 함")
    return problems


def image_list(it, date):
    imgs = it.get("images") or []
    res = []
    for im in imgs:
        if isinstance(im, dict):
            src, alt = im.get("src", ""), im.get("alt", "")
        else:
            src, alt = str(im), ""
        if not src:
            continue
        if "/" not in src:
            src = f"images/{date}/{src}"
        res.append((src, alt))
    return res


# ---------------------------------------------------------------- copy images
def copy_images(date):
    src = SRC_IMAGES / date
    if not src.is_dir():
        return 0
    dst = IMAGES / date
    dst.mkdir(parents=True, exist_ok=True)
    n = 0
    for p in sorted(src.glob("*.png")) + sorted(src.glob("*.jpg")) + sorted(src.glob("*.webp")):
        target = dst / p.name
        if not target.exists() or target.stat().st_size != p.stat().st_size:
            shutil.copy2(p, target)
            n += 1
    return n


# ---------------------------------------------------------------- templates
def head(title, prefix, desc=""):
    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc or title)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{prefix}assets/style.css">
</head>
<body>
"""

FOOT = """
<footer class="site-footer">
  <p>buildwithclaude.com 에서 매일 새로 소개한 스킬 · MCP 서버 · 플러그인을 초급 개발자 눈높이로 정리해요.</p>
  <p class="muted">수치는 buildwithclaude 사이트 표기값이에요.</p>
</footer>
</body>
</html>
"""


def cat_counts(items):
    c = {}
    for it in items:
        c[it.get("category", "")] = c.get(it.get("category", ""), 0) + 1
    return c


def counts_text(items):
    c = cat_counts(items)
    parts = [f"{cat_info(k)['label']} {c[k]}" for k in CAT_ORDER if c.get(k)]
    parts += [f"{cat_info(k)['label']} {v}" for k, v in c.items() if k not in CAT_ORDER]
    return " · ".join(parts)


# ---------------------------------------------------------------- 3단계 구조 도우미
def ordered_items(d):
    """하루 항목을 카테고리 순서(스킬 → MCP → 플러그인)로 정렬. 같은 카테고리 안에서는 데이터 순서 유지."""
    items = d["items"]
    cats = CAT_ORDER + sorted({it.get("category", "") for it in items} - set(CAT_ORDER))
    out = []
    for k in cats:
        out += [it for it in items if it.get("category", "") == k]
    return out


def safe_slug(s):
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", str(s)).strip("-.")
    return s or "item"


def assign_slugs(d):
    """항목마다 상세 페이지 파일 이름(_slug)을 정함. 하루 안에서 중복되면 -2, -3 을 붙임."""
    used = set()
    for it in ordered_items(d):
        base = safe_slug(it.get("slug") or it.get("name") or "item")
        s, n = base, 2
        while s in used:
            s = f"{base}-{n}"; n += 1
        used.add(s)
        it["_slug"] = s


def detail_href_from_day(d, it):
    return f"{d['date']}/{it['_slug']}.html"


def short_summary(it):
    """간편설명: tagline → 없으면 description 의 첫 문장."""
    t = (it.get("tagline") or "").strip()
    if not t:
        desc = (it.get("description") or "").strip()
        first = ""
        for line in desc.splitlines():
            st = line.strip()
            if not st or re.fullmatch(r"\*\*(.+)\*\*", st):
                continue
            first = re.sub(r"^(- |\d+[.)]\s)", "", st)
            break
        if first:
            m = re.search(r"^(.+?(?:요|다|죠)[.!?]|.+?[.!?。])(\s|$)", first)
            t = m.group(1) if m else first
    return re.sub(r"(\*\*|`)", "", t).strip()


def breadcrumb(parts):
    """parts: [(label, href or None)]"""
    lis = []
    for label, href in parts:
        if href:
            lis.append(f'<li><a href="{e(href)}">{e(label)}</a></li>')
        else:
            lis.append(f'<li aria-current="page">{e(label)}</li>')
    return '<nav class="breadcrumb" aria-label="현재 위치"><ol>' + '<li class="sep">›</li>'.join(lis) + "</ol></nav>"


def links_html(it):
    lis = []
    for l in it.get("links") or []:
        if isinstance(l, dict):
            url, label = l.get("url", ""), l.get("label", "") or l.get("url", "")
        else:
            url, label = str(l), str(l)
        if url:
            lis.append(f'<a class="link-btn" href="{e(url)}" target="_blank" rel="noopener noreferrer">{e(label)} ↗</a>')
    if not lis:
        return ""
    return '      <div class="links"><span class="links-label">링크</span>' + "".join(lis) + "</div>\n"


# ---------------------------------------------------------------- 1단계: 날짜별 목록 (index)
def build_index(days):
    h = [head("오늘의 buildwithclaude · 데일리 브리핑", "", "buildwithclaude 데일리 브리핑 모음")]
    latest = days[0]["date"] if days else ""
    h.append(f"""<header class="hero">
  <div class="container">
    <p class="eyebrow">buildwithclaude 브리핑</p>
    <h1>오늘의 buildwithclaude</h1>
    <p class="hero-sub">Claude Code 스킬 · MCP 서버 · 플러그인을 매일 초급 개발자 눈높이로 소개해요.</p>
    {f'<a class="hero-btn" href="daily/{latest}.html">최신 브리핑 보기 · {e(fmt_date(latest))} →</a>' if latest else ''}
  </div>
</header>
<main class="container">
  <h2 class="section-title">날짜별 브리핑</h2>
""")
    if not days:
        h.append('<p class="empty">아직 올라온 브리핑이 없어요.</p>')
    h.append('<ul class="day-list">')
    for i, d in enumerate(days):
        items = d["items"]
        badge = '<span class="new-badge">최신</span>' if i == 0 else ""
        archive = '<span class="archive-badge">목록만</span>' if d.get("note") else ""
        h.append(f"""    <li class="day-item">
      <a class="day-link day-link-row" href="daily/{d['date']}.html">
        <div>
          <div class="day-top"><span class="day-date">{e(fmt_date(d['date']))}</span>{badge}{archive}</div>
          <div class="day-meta">항목 {len(items)}개 · {e(counts_text(items))}</div>
        </div>
        <span class="day-arrow" aria-hidden="true">›</span>
      </a>
    </li>""")
    h.append("</ul>\n</main>")
    h.append(FOOT)
    (ROOT / "index.html").write_text("".join(h), encoding="utf-8")


# ---------------------------------------------------------------- 2단계: 날짜 페이지 (항목 간편설명)
def build_day(d, newer, older):
    date = d["date"]
    items = ordered_items(d)
    h = [head(f"오늘의 buildwithclaude · {date}", "../", f"{date} buildwithclaude 데일리 브리핑")]
    h.append(f"""<header class="hero hero-day">
  <div class="container">
    {breadcrumb([("목록", "../index.html"), (fmt_date(date), None)])}
    <p class="eyebrow">buildwithclaude 브리핑</p>
    <h1>오늘의 buildwithclaude · {e(date.replace('-', '.'))}</h1>
    <p class="hero-sub">{e(d.get('summary') or f'소개 항목 {len(items)}개 · {counts_text(items)}')}</p>
  </div>
</header>
<main class="container">
""")
    if d.get("note"):
        h.append(f'  <p class="note">{e(d["note"])}</p>\n')

    groups = []
    for it in items:
        k = it.get("category", "")
        if not groups or groups[-1][0] != k:
            groups.append((k, []))
        groups[-1][1].append(it)

    for k, g in groups:
        ci = cat_info(k)
        h.append(f'  <section class="cat cat-{e(k)}" style="--c:{ci["c"]};--cl:{ci["cl"]}">\n')
        h.append(f'    <h2 class="cat-title"><span class="cat-dot"></span>{e(ci["label"])} <small>{len(g)}</small></h2>\n')
        h.append('    <div class="card-grid">\n')
        for it in g:
            h.append(render_day_card(d, it))
        h.append("    </div>\n  </section>\n")

    nav = ['<nav class="day-nav">']
    nav.append(f'<a href="{older}.html">← 이전 날짜 ({e(older)})</a>' if older else "<span></span>")
    nav.append('<a href="../index.html">날짜별 목록</a>')
    nav.append(f'<a href="{newer}.html">다음 날짜 ({e(newer)}) →</a>' if newer else "<span></span>")
    nav.append("</nav>\n")
    h.append("".join(nav))
    h.append("</main>")
    h.append(FOOT)
    DAILY.mkdir(exist_ok=True)
    (DAILY / f"{date}.html").write_text("".join(h), encoding="utf-8")


def render_day_card(d, it):
    ci = cat_info(it.get("category", ""))
    href = detail_href_from_day(d, it)
    imgs = image_list(it, d["date"])
    thumb = ""
    if imgs and (ROOT / imgs[0][0]).exists():
        thumb = f'<div class="card-thumb"><img src="../{e(imgs[0][0])}" alt="" loading="lazy"></div>'
    summ = short_summary(it)
    summ_html = f'<p class="card-summary">{e(summ)}</p>' if summ else ""
    n_img = len(imgs)
    meta = f'<span class="card-more">상세 설명 보기 →</span>'
    if n_img:
        meta = f'<span class="card-imgs">🖼 이미지 {n_img}장</span>' + meta
    return f"""      <a class="mini-card{' has-thumb' if thumb else ''}" href="{e(href)}">
        {thumb}
        <div class="card-text">
          <div class="card-top"><span class="badge">{e(ci["label"])}</span></div>
          <h3 class="card-name">{e(it.get("name",""))}</h3>
          {summ_html}
          <div class="card-meta">{meta}</div>
        </div>
      </a>
"""


# ---------------------------------------------------------------- 3단계: 항목 상세 페이지
def build_detail(d, it, prev_it, next_it):
    date = d["date"]
    ci = cat_info(it.get("category", ""))
    name = it.get("name", "")
    h = [head(f"{name} · {date} · 오늘의 buildwithclaude", "../../", short_summary(it) or f"{name} 상세 설명")]
    h.append(f"""<header class="hero hero-detail" style="--c:{ci['c']}">
  <div class="container">
    {breadcrumb([("목록", "../../index.html"), (fmt_date(date), f"../{date}.html"), (name, None)])}
    <div class="detail-badges"><span class="badge badge-on-hero">{e(ci["label"])}</span><span class="hero-date">{e(date.replace('-', '.'))}</span></div>
    <h1>{e(name)}</h1>
    {f'<p class="hero-sub">{e(short_summary(it))}</p>' if short_summary(it) else ''}
  </div>
</header>
<main class="container">
  <article class="item detail" style="--c:{ci['c']};--cl:{ci['cl']}">
""")
    if d.get("note"):
        h.append(f'    <p class="note">{e(d["note"])}</p>\n')
    body = render_text(it.get("description", ""))
    if body:
        h.append(f'    <div class="item-body">\n{body}\n    </div>\n')
    tags = it.get("tags") or []
    if tags:
        h.append('    <div class="tags">' + "".join(f'<span class="tag">{e(t)}</span>' for t in tags) + "</div>\n")
    h.append(links_html(it))
    imgs = image_list(it, date)
    if imgs:
        figs = []
        total = len(imgs)
        for n, (src, alt) in enumerate(imgs, 1):
            if not (ROOT / src).exists():
                print(f"경고: 이미지 없음 → {src}")
            alt = alt or f"{name} 설명 이미지 {n}/{total}"
            figs.append(f"""      <figure class="img-card">
        <a href="../../{e(src)}" target="_blank" rel="noopener"><img src="../../{e(src)}" alt="{e(alt)}" loading="lazy" width="1080" height="1350"></a>
        <figcaption>{n} / {total} · 눌러서 크게 보기</figcaption>
      </figure>""")
        h.append('    <h2 class="imgs-title">설명 이미지</h2>\n')
        h.append(f'    <div class="gallery gallery-{min(total,3)}">\n' + "\n".join(figs) + "\n    </div>\n")
    if it.get("source"):
        h.append(f'    <p class="source">출처: {e(it["source"])}</p>\n')
    h.append("  </article>\n")

    nav = ['<nav class="item-nav" aria-label="같은 날 다른 항목">']
    if prev_it:
        nav.append(f'<a class="nav-prev" href="{e(prev_it["_slug"])}.html"><small>← 이전 항목</small><span>{e(prev_it.get("name",""))}</span></a>')
    else:
        nav.append("<span></span>")
    nav.append(f'<a class="nav-day" href="../{date}.html"><small>이 날짜</small><span>항목 목록</span></a>')
    if next_it:
        nav.append(f'<a class="nav-next" href="{e(next_it["_slug"])}.html"><small>다음 항목 →</small><span>{e(next_it.get("name",""))}</span></a>')
    else:
        nav.append("<span></span>")
    nav.append("</nav>\n")
    h.append("".join(nav))
    h.append("</main>")
    h.append(FOOT)
    out_dir = DAILY / date
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{it['_slug']}.html").write_text("".join(h), encoding="utf-8")


# ---------------------------------------------------------------- git
def git(*args, env=None, check=True):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, env=env)
    if check and r.returncode != 0:
        msg = (r.stderr or r.stdout).strip()
        tok = os.environ.get(TOKEN_ENV)
        if tok:
            msg = msg.replace(tok, "***")
        raise RuntimeError(f"git {' '.join(args)} 실패: {msg}")
    return r


def commit_and_push(message, push=True):
    git("add", "-A")
    st = git("status", "--porcelain").stdout.strip()
    if st:
        name = git("config", "user.name", check=False).stdout.strip()
        extra = [] if name else ["-c", "user.name=buildwithclaude-bot", "-c", "user.email=buildwithclaude-bot@users.noreply.github.com"]
        git(*extra, "commit", "-q", "-m", message)
        print("커밋:", message)
    else:
        print("변경 없음 → 커밋 생략")
    if not push:
        return
    tok = os.environ.get(TOKEN_ENV)
    if not tok:
        print(f"오류: 환경변수 {TOKEN_ENV} 가 없어 푸시하지 못했어요 (커밋은 로컬에 있어요).")
        sys.exit(2)
    # 토큰을 .git/config 나 remote URL 에 남기지 않도록, 임시 credential helper 가 환경변수를 읽게 함
    helper = f'!f() {{ echo username=x-access-token; echo "password=${TOKEN_ENV}"; }}; f'
    git("-c", "credential.helper=", "-c", f"credential.helper={helper}",
        "push", "-q", f"https://github.com/{REPO}.git", f"HEAD:{BRANCH}")
    print("푸시 완료 →", SITE_URL)


def main():
    ap = argparse.ArgumentParser(description="buildwithclaude 데일리 브리핑 사이트 생성/배포")
    ap.add_argument("--date", help="오늘 날짜 YYYY-MM-DD (이미지 복사 대상, 없으면 전체)")
    ap.add_argument("--no-commit", action="store_true", help="생성만 하고 커밋하지 않음")
    ap.add_argument("--no-push", action="store_true", help="커밋까지만 하고 푸시하지 않음")
    ap.add_argument("-m", "--message", help="커밋 메시지")
    a = ap.parse_args()

    if a.date and not DATE_RE.match(a.date):
        print("오류: --date 는 YYYY-MM-DD 형식이어야 해요"); sys.exit(1)

    # 1) 이미지 복사
    if a.date:
        n = copy_images(a.date)
        print(f"이미지 복사 {a.date}: {n}개 새로/갱신")
    else:
        for p in sorted(SRC_IMAGES.glob("*")):
            if p.is_dir() and DATE_RE.match(p.name):
                copy_images(p.name)

    # 2) 데이터 읽기
    days = load_days()
    probs = [p for d in days for p in validate_day(d)]
    for p in probs:
        print("경고:", p)

    if a.date and a.date not in {d["date"] for d in days}:
        print(f"{a.date}: 새로 소개할 항목이 없어요 (data/{a.date}.json 없음 또는 items 비어 있음) → 날짜 페이지 없이 진행")

    # 3) 페이지 생성 (1단계 index → 2단계 날짜 → 3단계 항목 상세)
    for d in days:
        assign_slugs(d)
    build_index(days)
    dates_desc = [d["date"] for d in days]
    expected_detail = set()
    for i, d in enumerate(days):
        newer = dates_desc[i - 1] if i > 0 else None
        older = dates_desc[i + 1] if i + 1 < len(dates_desc) else None
        build_day(d, newer, older)
        items = ordered_items(d)
        for j, it in enumerate(items):
            prev_it = items[j - 1] if j > 0 else None
            next_it = items[j + 1] if j + 1 < len(items) else None
            build_detail(d, it, prev_it, next_it)
            expected_detail.add((d["date"], it["_slug"]))
    # 데이터가 사라진 날짜/항목의 페이지 정리
    for p in DAILY.glob("*.html"):
        if p.stem not in dates_desc:
            p.unlink(); print("삭제(데이터 없음):", p.relative_to(ROOT))
    for sub in DAILY.iterdir():
        if sub.is_dir():
            for p in sub.glob("*.html"):
                if (sub.name, p.stem) not in expected_detail:
                    p.unlink(); print("삭제(데이터 없음):", p.relative_to(ROOT))
            if not any(sub.iterdir()):
                sub.rmdir()
    print("생성 완료:", ", ".join(dates_desc) or "(날짜 없음)")
    for d in days:
        print(f"  {SITE_URL}daily/{d['date']}.html")
        for it in ordered_items(d):
            print(f"    - {SITE_URL}daily/{d['date']}/{it['_slug']}.html")

    # 4) 커밋/푸시
    if a.no_commit:
        return
    msg = a.message or (f"브리핑 {a.date}" if a.date else "사이트 갱신")
    commit_and_push(msg, push=not a.no_push)


if __name__ == "__main__":
    main()
