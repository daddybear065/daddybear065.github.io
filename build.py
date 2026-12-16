#!/usr/bin/env python3
"""熊老爹の生活週記 — 靜態網站產生器

用法：python3 build.py
讀取 site.json、src/posts/*.md、src/templates/，在儲存庫根目錄產生網站。
檔名以 _ 開頭的文章（例如 _template.md）與 draft: true 的文章不會發布。
"""
import datetime as dt
import html
import json
import re
import shutil
from pathlib import Path

import markdown
from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
GENERATED_DIRS = ["weekly", "topics", "works", "about"]
GENERATED_FILES = ["index.html", "404.html", "feed.xml", "sitemap.xml", "robots.txt"]
INFO_TITLES = {"riding": "騎乘資訊", "travel": "行程資訊", "movie": "電影資訊",
               "volunteer": "活動資訊", "photo": "拍攝資訊", "video": "影片資訊"}
WEEKDAYS = "一二三四五六日"


def parse_post(path, topics):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    if not m:
        raise SystemExit(f"{path.name}: 缺少開頭的 --- 區塊")
    meta, info = {}, []
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, _, val = line.partition(":")
        key, val = key.strip(), val.strip()
        if key == "info":
            k, _, v = val.partition("=")
            info.append((k.strip(), v.strip()))
        else:
            meta[key] = val
    for req in ("title", "date", "topic"):
        if not meta.get(req):
            raise SystemExit(f"{path.name}: 缺少欄位 {req}")
    if meta["topic"] not in topics:
        raise SystemExit(f"{path.name}: 主題 {meta['topic']} 不存在，可用：{', '.join(topics)}")
    date = dt.date.fromisoformat(meta["date"])
    iso_year, iso_week, _ = date.isocalendar()
    pid = path.stem
    img_dir = f"/assets/img/posts/{pid}/"
    body = markdown.markdown(m.group(2), extensions=["extra", "sane_lists"])
    # 內文圖片：只寫檔名時自動補上該篇的圖片資料夾，並加上延遲載入
    body = re.sub(r'<img alt="([^"]*)" src="(?!/|https?:)([^"]+)"',
                  lambda x: f'<img alt="{x.group(1)}" src="{img_dir}{x.group(2)}" loading="lazy"', body)
    cover = meta.get("cover", "")
    return {
        "id": pid,
        "draft": meta.get("draft", "").lower() == "true",
        "title": meta["title"],
        "summary": meta.get("summary", ""),
        "date": date,
        "date_label": f"{date:%Y.%m.%d}（{WEEKDAYS[date.weekday()]}）",
        "year": iso_year,
        "week_label": f"WEEK {iso_week:02d}",
        "topic": topics[meta["topic"]],
        "cover_url": (img_dir + cover) if cover and not cover.startswith(("/", "http")) else cover,
        "youtube": meta.get("youtube", ""),
        "tags": [t.strip() for t in meta.get("tags", "").split(",") if t.strip()],
        "info": info,
        "info_title": meta.get("info_title") or INFO_TITLES.get(meta["topic"], "資訊"),
        "html": body,
        "url": f"/weekly/{pid}/",
    }


def group_by_year(posts):
    groups = {}
    for p in posts:
        groups.setdefault(p["year"], []).append(p)
    return [{"year": y, "posts": ps} for y, ps in groups.items()]


def write(rel, content):
    out = ROOT / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")


def main():
    site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
    topics = {t["slug"]: t for t in site["topics"]}
    posts = [parse_post(p, topics) for p in sorted((SRC / "posts").glob("*.md")) if not p.name.startswith("_")]
    posts = sorted((p for p in posts if not p["draft"]), key=lambda p: p["date"], reverse=True)
    for t in site["topics"]:
        t["count"] = sum(1 for p in posts if p["topic"]["slug"] == t["slug"])

    today = dt.date.today()
    y, w, _ = today.isocalendar()
    env = Environment(loader=FileSystemLoader(SRC / "templates"), autoescape=True,
                      undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
    contact = site["contact_form"] or f"mailto:{site['email']}"
    nav = [{"key": "weekly", "name": "週記", "url": "/weekly/"}]
    nav += [{"key": s, "name": topics[s]["name"], "url": f"/topics/{s}/"} for s in ("riding", "travel", "movie", "volunteer")]
    nav += [{"key": "works", "name": "影像作品", "url": "/works/"}, {"key": "about", "name": "關於我", "url": "/about/"}]
    common = dict(site=site, nav=nav, contact_url=contact, year=today.year,
                  build_id=dt.datetime.now().strftime("%Y%m%d%H%M"),
                  page_title="", page_desc="", og_type="website", og_image="", active="")

    def render(tpl, rel, url, **kw):
        write(rel, env.get_template(tpl).render(**{**common, "url": url, **kw}))

    for d in GENERATED_DIRS:
        shutil.rmtree(ROOT / d, ignore_errors=True)

    latest = posts[0] if posts else None
    badge = f"{latest['year']} · {latest['week_label']}" if latest else f"{y} · WEEK {w:02d}"
    render("home.html", "index.html", "/", posts=posts, latest=latest, recent=posts[:3],
           topics=site["topics"], hero_badge=badge,
           og_image=(latest["cover_url"] if latest and latest["cover_url"].startswith("/") else ""))
    render("list.html", "weekly/index.html", "/weekly/", active="weekly", page_title="全部週記",
           heading="全部週記", intro="每週一篇，依年份整理。", groups=group_by_year(posts))
    for t in site["topics"]:
        tp = [p for p in posts if p["topic"]["slug"] == t["slug"]]
        render("list.html", f"topics/{t['slug']}/index.html", f"/topics/{t['slug']}/", active=t["slug"],
               page_title=t["name"], page_desc=t["line"], heading=t["name"], intro=t["line"], groups=group_by_year(tp))
    works = [p for p in posts if p["topic"]["slug"] in ("photo", "video")]
    render("list.html", "works/index.html", "/works/", active="works", page_title="影像作品",
           heading="影像作品", intro="攝影與影片作品：光影之間，捕捉時光的故事。", groups=group_by_year(works))
    render("about.html", "about/index.html", "/about/", active="about", page_title="關於我")
    render("404.html", "404.html", "/404.html", page_title="找不到頁面")

    for i, p in enumerate(posts):
        render("post.html", f"weekly/{p['id']}/index.html", p["url"], p=p, active=p["topic"]["slug"],
               page_title=p["title"], page_desc=p["summary"], og_type="article",
               og_image=p["cover_url"] if p["cover_url"].startswith("/") else "",
               prev=posts[i + 1] if i + 1 < len(posts) else None, next=posts[i - 1] if i > 0 else None)

    base = site["base_url"].rstrip("/")
    items = "".join(
        f"<item><title>{html.escape(p['title'])}</title><link>{base}{p['url']}</link><guid>{base}{p['url']}</guid>"
        f"<pubDate>{dt.datetime.combine(p['date'], dt.time(12)).strftime('%a, %d %b %Y %H:%M:%S +0800')}</pubDate>"
        f"<category>{html.escape(p['topic']['name'])}</category><description>{html.escape(p['summary'])}</description></item>"
        for p in posts[:20])
    write("feed.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>{html.escape(site["title"])}</title>'
          f'<link>{base}/</link><description>{html.escape(site["description"])}</description><language>zh-TW</language>{items}</channel></rss>\n')
    urls = ["/", "/weekly/", "/works/", "/about/"] + [f"/topics/{t['slug']}/" for t in site["topics"]] + [p["url"] for p in posts]
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
          + "".join(f"<url><loc>{base}{u}</loc></url>" for u in urls) + "</urlset>\n")
    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n")
    print(f"完成：{len(posts)} 篇週記，{len(urls)} 個網址")


if __name__ == "__main__":
    main()
