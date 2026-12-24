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

1. 複製 `src/posts/_template.md`，改成英數檔名，例如 `kagawa-peach.md`。
2. 填寫標題、主題與內文：
   - 填了 `publish`（週一日期）→ 進入**排程區**，到日自動發布。
   - `publish` 留空 → 放進**備用庫**，週一沒有排程時自動補位（依 `order` 由小到大）。
   - 舊回憶設 `memory: true`，會加上「回憶抽屜」標籤；`when` 填實際活動時間。
3. 照片（建議轉成 WebP、寬度 1600px 以內、清除 GPS 資訊）放到 `assets/img/posts/<檔名>/`。
4. 執行 `python3 build.py --dry-run` 檢查排程，確認後提交。

## 編號規則

- **期數 No.001**：發布當下依序配發，永久不變，記錄在 `published.json`。
- **年週 2027 · W01**：依發布日的 ISO 週數計算，同週第二篇的網址加上 `-2`。
- 已發布的文章不能刪除或改檔名，否則產生器會停止發布。

## 自動發布

`.github/workflows/publish.yml`：每週一 06:20（台北時間）自動執行，08:20 再補跑一次（避免 GitHub 排程漏跑，不會重複發文）；平常推送更新時也會重新部署。非週一的加碼文章要在 `publish.yml` 另加當天的 cron（例如 2027-02-05 除夕），加碼日不會從備用庫補位。
