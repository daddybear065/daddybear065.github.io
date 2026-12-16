# 熊老爹の生活週記

個人網站原始碼，透過 GitHub Pages 發布。

## 資料夾說明

| 位置 | 用途 |
|---|---|
| `site.json` | 網站設定：標題、聯絡方式、YouTube、主題分類 |
| `src/posts/` | 週記原稿（Markdown），一週一個檔案，例如 `2026-w52.md` |
| `src/posts/_template.md` | 週記範本 |
| `src/templates/` | 頁面版型 |
| `assets/css/site.css` | 網站樣式 |
| `assets/img/posts/<檔名>/` | 各篇週記的照片 |
| `build.py` | 產生網站的程式 |

`index.html`、`weekly/`、`topics/`、`works/`、`about/`、`feed.xml`、`sitemap.xml` 都是 `build.py` 產生的，請不要直接修改。

## 新增一篇週記

1. 複製 `src/posts/_template.md`，改名為 `YYYY-wNN.md`。
2. 填寫標題、日期、主題與內文。
3. 照片（建議先轉成 WebP、寬度 1600px 以內、清除 GPS 資訊）放到 `assets/img/posts/YYYY-wNN/`。
4. 執行 `python3 build.py`（需要 `markdown`、`jinja2` 套件），提交所有變更。
