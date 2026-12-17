#!/usr/bin/env python3
"""熊老爹の生活週記 — 靜態網站產生器

用法：
  python3 build.py              產生網站（發布日已到的排程文章會正式發布）
  python3 build.py --autofill   同上；本週若沒有任何文章發布，從備用庫抽一篇補位（自動排程用）
  python3 build.py --today 2027-01-04   以指定日期模擬（測試用）
  python3 build.py --dry-run    只列出排程，不寫入任何檔案

文章三種狀態：
  已發布   記在 published.json，期數 No. 與網址永久固定
  排程區   有 publish 日期、尚未發布，發布日前可隨時更換或改期
  備用庫   沒有 publish 日期，補位時依 order（小的優先）、再依檔名挑選
檔名以 _ 開頭（範本）或 draft: true 的文章不會發布。
"""
import argparse
import datetime as dt
import html
import json
import re
import shutil
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import markdown
from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
LEDGER = ROOT / "published.json"
TZ = ZoneInfo("Asia/Taipei")
GENERATED_DIRS = ["weekly", "topics", "works", "about"]
INFO_TITLES = {"riding": "騎乘資訊", "travel": "行程資訊", "movie": "電影資訊",
               "volunteer": "活動資訊", "photo": "拍攝資訊", "video": "影片資訊", "life": "生活資訊"}
WEEKDAYS = "一二三四五六日"


def fail(msg):
    sys.exit(f"✗ 停止發布：{msg}")


def parse_post(path, topics):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    if not m:
        fail(f"{path.name} 缺少開頭的 --- 區塊")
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
    for req in ("title", "topic"):
        if not meta.get(req):
            fail(f"{path.name} 缺少欄位 {req}")
    if meta["topic"] not in topics:
        fail(f"{path.name} 主題 {meta['topic']} 不存在，可用：{', '.join(topics)}")
    publish = None
    if meta.get("publish"):
        try:
            publish = dt.date.fromisoformat(meta["publish"])
        except ValueError:
            fail(f"{path.name} 發布日 {meta['publish']} 格式錯誤，請用 YYYY-MM-DD")
    pid = path.stem
    img_dir = f"/assets/img/posts/{pid}/"
    body = markdown.markdown(m.group(2), extensions=["extra", "sane_lists"])
    body = re.sub(r'<img alt="([^"]*)" src="(?!/|https?:)([^"]+)"',
                  lambda x: f'<img alt="{x.group(1)}" src="{img_dir}{x.group(2)}" loading="lazy"', body)
    cover = meta.get("cover", "")
    if meta.get("when"):
        info.insert(0, ("時間", meta["when"]))
    return {
        "id": pid,
        "draft": meta.get("draft", "").lower() == "true",
        "memory": meta.get("memory", "").lower() == "true",
        "order": int(meta.get("order") or 999),
        "title": meta["title"],
        "summary": meta.get("summary", ""),
        "subtitle": meta.get("subtitle", ""),
        "planned": publish,
        "topic": topics[meta["topic"]],
        "cover_url": (img_dir + cover) if cover and not cover.startswith(("/", "http")) else cover,
        "youtube": meta.get("youtube", ""),
        "tags": [t.strip() for t in meta.get("tags", "").split(",") if t.strip()],
        "info": info,
        "info_title": meta.get("info_title") or INFO_TITLES.get(meta["topic"], "資訊"),
        "html": body,
    }


def week_slug(date, taken):
    y, w, _ = date.isocalendar()
    base = f"{y}-w{w:02d}"
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


def schedule(posts, ledger, today, autofill):
    """依帳本與日期決定哪些文章發布；新發布的文章配發期數並寫入帳本。"""
    by_id = {p["id"]: p for p in posts}
    for pid in ledger:
        if pid not in by_id:
            fail(f"帳本記錄的已發布文章 {pid}.md 找不到原稿。已發布的文章不能刪除或改檔名。")
    taken = {v["url"].strip("/").split("/")[-1] for v in ledger.values()}
    next_no = max((v["no"] for v in ledger.values()), default=0) + 1
    newly = []
    due = sorted((p for p in posts if p["id"] not in ledger and not p["draft"]
                  and p["planned"] and p["planned"] <= today), key=lambda p: (p["planned"], p["id"]))
    for p in due:
        slug = week_slug(p["planned"], taken)
        taken.add(slug)
        ledger[p["id"]] = {"no": next_no, "publish": p["planned"].isoformat(), "url": f"/weekly/{slug}/"}
        newly.append(p["id"])
        next_no += 1
    if autofill:
        this_week = today.isocalendar()[:2]
        published_this_week = any(dt.date.fromisoformat(v["publish"]).isocalendar()[:2] == this_week
                                  for v in ledger.values())
        if not published_this_week:
            pool = sorted((p for p in posts if p["id"] not in ledger and not p["draft"] and not p["planned"]),
                          key=lambda p: (p["order"], p["id"]))
            if pool:
                p = pool[0]
                slug = week_slug(today, taken)
                ledger[p["id"]] = {"no": next_no, "publish": today.isoformat(), "url": f"/weekly/{slug}/"}
                newly.append(p["id"] + "（備用庫補位）")
    for p in posts:
        rec = ledger.get(p["id"])
        if rec:
            d = dt.date.fromisoformat(rec["publish"])
            y, w, _ = d.isocalendar()
            p.update(no=rec["no"], no_label=f"No.{rec['no']:03d}", url=rec["url"], date=d,
                     year=y, week_label=f"W{w:02d}", date_label=f"{d:%Y.%m.%d}（{WEEKDAYS[d.weekday()]}）")
    nos = sorted(v["no"] for v in ledger.values())
    if nos != list(range(1, len(nos) + 1)):
        fail(f"期數不連續或重複：{nos}")
    return newly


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
    ap = argparse.ArgumentParser()
    ap.add_argument("--autofill", action="store_true")
    ap.add_argument("--today")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    today = dt.date.fromisoformat(args.today) if args.today else dt.datetime.now(TZ).date()

    site = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
    topics = {t["slug"]: t for t in site["topics"]}
    posts = [parse_post(p, topics) for p in sorted((SRC / "posts").glob("*.md")) if not p.name.startswith("_")]
    ledger = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else {}
    newly = schedule(posts, ledger, today, args.autofill)

    live = sorted((p for p in posts if p["id"] in ledger), key=lambda p: p["no"], reverse=True)
    queued = sorted((p for p in posts if p["id"] not in ledger and not p["draft"] and p["planned"]),
                    key=lambda p: p["planned"])
    pool = sorted((p for p in posts if p["id"] not in ledger and not p["draft"] and not p["planned"]),
                  key=lambda p: (p["order"], p["id"]))
    print(f"今天 {today}｜已發布 {len(live)} 篇｜排程區 {len(queued)} 篇｜備用庫 {len(pool)} 篇")
    for pid in newly:
        print(f"  ＋ 本次發布：{pid}")
    for p in queued:
        print(f"  ⏳ {p['planned']} 排程：{p['id']}《{p['title']}》")
    for p in pool:
        print(f"  📦 備用：{p['id']}《{p['title']}》")
    for d in sorted({p["planned"] for p in queued}):
        if sum(q["planned"] == d for q in queued) > 1:
            print(f"  ⚠ {d} 排了不只一篇，會在同一週一起發布")
    if args.dry_run:
        return

    if newly:
        LEDGER.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for t in site["topics"]:
        t["count"] = sum(1 for p in live if p["topic"]["slug"] == t["slug"])

    env = Environment(loader=FileSystemLoader(SRC / "templates"), autoescape=True,
                      undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)
    contact = site["contact_form"] or f"mailto:{site['email']}"
    nav = [{"key": "weekly", "name": "週記", "url": "/weekly/"}]
    nav += [{"key": s, "name": topics[s]["name"], "url": f"/topics/{s}/"} for s in ("riding", "travel", "movie", "volunteer")]
    nav += [{"key": "works", "name": "影像作品", "url": "/works/"}, {"key": "about", "name": "關於我", "url": "/about/"}]
    common = dict(site=site, nav=nav, contact_url=contact, year=today.year,
                  build_id=dt.datetime.now(TZ).strftime("%Y%m%d%H%M"),
                  page_title="", page_desc="", og_type="website", og_image="", active="")

    def render(tpl, rel, url, **kw):
        write(rel, env.get_template(tpl).render(**{**common, "url": url, **kw}))

    for d in GENERATED_DIRS:
        shutil.rmtree(ROOT / d, ignore_errors=True)

    latest = live[0] if live else None
    y, w, _ = today.isocalendar()
    badge = f"{latest['no_label']}｜{latest['year']} · {latest['week_label']}" if latest else f"{y} · W{w:02d}"
    render("home.html", "index.html", "/", posts=live, latest=latest, recent=live[:3],
           topics=site["topics"], hero_badge=badge,
           og_image=(latest["cover_url"] if latest and latest["cover_url"].startswith("/") else ""))
    render("list.html", "weekly/index.html", "/weekly/", active="weekly", page_title="全部週記",
           heading="全部週記", intro="每週一篇，依年份整理。", groups=group_by_year(live))
    for t in site["topics"]:
        tp = [p for p in live if p["topic"]["slug"] == t["slug"]]
        render("list.html", f"topics/{t['slug']}/index.html", f"/topics/{t['slug']}/", active=t["slug"],
               page_title=t["name"], page_desc=t["line"], heading=t["name"], intro=t["line"], groups=group_by_year(tp))
    works = [p for p in live if p["topic"]["slug"] in ("photo", "video")]
    render("list.html", "works/index.html", "/works/", active="works", page_title="影像作品",
           heading="影像作品", intro="攝影與影片作品：光影之間，捕捉時光的故事。", groups=group_by_year(works))
    render("about.html", "about/index.html", "/about/", active="about", page_title="關於我")
    render("404.html", "404.html", "/404.html", page_title="找不到頁面")

    for i, p in enumerate(live):
        render("post.html", p["url"].strip("/") + "/index.html", p["url"], p=p, active=p["topic"]["slug"],
               page_title=f"{p['no_label']} {p['title']}", page_desc=p["summary"], og_type="article",
               og_image=p["cover_url"] if p["cover_url"].startswith("/") else "",
               prev=live[i + 1] if i + 1 < len(live) else None, next=live[i - 1] if i > 0 else None)

    base = site["base_url"].rstrip("/")
    items = "".join(
        f"<item><title>{html.escape(p['no_label'] + ' ' + p['title'])}</title><link>{base}{p['url']}</link><guid>{base}{p['url']}</guid>"
        f"<pubDate>{dt.datetime.combine(p['date'], dt.time(6, 20)).strftime('%a, %d %b %Y %H:%M:%S +0800')}</pubDate>"
        f"<category>{html.escape(p['topic']['name'])}</category><description>{html.escape(p['summary'])}</description></item>"
        for p in live[:20])
    write("feed.xml", f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>{html.escape(site["title"])}</title>'
          f'<link>{base}/</link><description>{html.escape(site["description"])}</description><language>zh-TW</language>{items}</channel></rss>\n')
    urls = ["/", "/weekly/", "/works/", "/about/"] + [f"/topics/{t['slug']}/" for t in site["topics"]] + [p["url"] for p in live]
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
          + "".join(f"<url><loc>{base}{u}</loc></url>" for u in urls) + "</urlset>\n")
    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n")


if __name__ == "__main__":
    main()
