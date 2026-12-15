# Balance 器材管理系統 — 開發規範繁體中文對照版 (`docs/GEMINI.zh-TW.md`)

> 本文件為專案根目錄 [`GEMINI.md`](../GEMINI.md) 的繁體中文一對一對照閱讀版，僅供人工檢視與留存，不會被 AI 自動載入為系統規則（零額外 Token 消耗）。每次更新 `GEMINI.md` 時須同步更新本檔案。

## 1. 強制規範與安全紅線
- **回覆與風格**：一律使用台灣繁體中文回覆；維持 4 空格標準縮排，不保留除錯用註解或無用程式碼。
- **規劃先行**：編輯程式碼、寫入檔案或執行會變更狀態的指令前，必須先提出完整的「實作計畫（Implementation Plan）」與目標檔案清單，等待使用者明確同意後才能動手。
- **存取邊界**：未獲使用者針對特定路徑的單次明確授權，禁止讀取、修改或刪除專案資料夾以外的任何檔案。
- **資料庫與媒體唯讀保護**：除非明確核准執行 `migrate`，否則**嚴禁**透過任何 SQL、Python 腳本、`manage.py shell` 或 ORM 指令修改 `db.sqlite3`，亦不可刪除或覆蓋 `media/` 內現有照片；所有資料維護僅透過網頁前台或 Django Admin 進行。
- **規範對照檔同步**：`docs/GEMINI.zh-TW.md` 僅供人工閱讀——除非須與 `GEMINI.md` 進行 1 對 1 同步修改，否則 AI 不應讀取本檔。每次更新 `GEMINI.md` 時，必須一對一同步更新本繁體中文對照檔。

## 2. 技術堆疊、環境、安全設定與 Git 版控
- **技術堆疊**：Django + SQLite（`db.sqlite3`）、`openpyxl`、`Pillow`、Bootstrap 5、Bootstrap Icons、原生 JS。
- **虛擬環境**：直接沿用根目錄現有 `.venv/`（`.venv\Scripts\python.exe manage.py check` 與 `manage.py test inventory`）並同步維護 `requirements.txt`；除非環境損壞無法排除，否則勿刪除重建。
- **環境變數與金鑰（`config/settings.py`）**：透過 `_load_dotenv` 從 `.env` 或環境變數讀取 `DJANGO_SECRET_KEY`（禁止寫死預設金鑰；`DEBUG=False` 未設金鑰將拋出 `ImproperlyConfigured`）；以 `APP_VERSION` 搭配 `inventory.context_processors.app_version` 作為全站單一版號來源，`STORAGES['staticfiles']` 於正式環境（`DEBUG=False`）啟用 `ManifestStaticFilesStorage`、開發與測試維持 `StaticFilesStorage`，並掛載 `HtmlNoCacheMiddleware`（為 `text/html` 回應加上 `Cache-Control: no-cache, must-revalidate`）；維持安全標頭（`SECURE_CONTENT_TYPE_NOSNIFF`、`X_FRAME_OPTIONS='DENY'`、`SESSION_COOKIE_HTTPONLY`、`SameSite='Lax'`、`SECURE_REFERRER_POLICY='same-origin'`）與 `DJANGO_SECURE_SSL` 開關。
- **DEBUG 與部署習慣**：使用者習慣本地測試時手動將 `DEBUG` 改為 `True`（**切勿**將 `DEBUG = True` 提交至 Git，正式版維持 `False`）。正式環境部署於 PythonAnywhere，透過 `git pull` + `collectstatic --noinput` + Reload 更新；後台已開啟 **Force HTTPS**，伺服器 `.env` 僅需設定 `DJANGO_SECRET_KEY`（未設定代理標頭前勿開啟 `DJANGO_SECURE_SSL=True`）。
- **Git 與發佈**：**禁止直接修改 `main`**——需先建立 `feat/...` 功能分支再作業。納入追蹤 `migrations/`；`.gitignore` 排除 `db.sqlite3`、`media/`、`.venv/`、`.env`、`staticfiles/`、`*.bak`。遠端為 `origin`（`https://github.com/aayyjkl/balance_inventory.git`）。發佈須同步 `APP_VERSION`（`templates/base.html` 頁尾顯示 `版本v{{ APP_VERSION }}`）、`CHANGELOG.md` 與 `Releases-x.y.z` 標籤（目前為 `v1.2.0` / `Releases-1.2.0`）。自 `v1.1.2` 起，**`CHANGELOG.md` 與 GitHub Release 說明文皆統一採一般民眾／使用者視角撰寫**，並由 `/changelog/` 頁面動態解析 `CHANGELOG.md` 作為單一資料來源。GitHub Release 標題統一採用 `balance_inventory vx.y.z` 格式。發佈 Release 時，先檢查本機是否安裝 GitHub CLI（`gh`）：若有安裝則詢問使用者是否授權調用上傳；若未安裝則照舊提供可複製貼上的發佈說明，並知會使用者若安裝 GitHub CLI 即可協助直接上傳。

## 3. 前端安全與 UI/UX 不可變規格
- **前端零注入（Zero-XSS）**：後端資料一律透過 Django `json_script` 或 `data-*` 屬性傳遞，禁止在模板內手刻 `<script>` 字串拼接或使用動態 `innerHTML`；前端一律採用 `createElement` / `textContent` / `replaceChildren` 搭配站內相對路徑或 `http(s)` 圖片白名單。
- **主題與 OLED 深色調校（`style.css`）**：支援三段主題（`balance_theme`：auto/light/dark）及 `<head>` 防閃白腳本。深色模式 `[data-bs-theme="dark"]` 下，「燈光」（`#b07400`）、「音響」（`#097d99`）與「常用」（`#198754`）的分類按鈕（懸停／聚焦／選取）及標籤皆使用 `#ffffff` 純白字確保 OLED 舒適度（淺色模式維持原樣）。
- **響應式、防快取更新與滑動提示（`main.js`、`base.html`）**：支援動態溢出收合導覽列（Priority+ Navigation：`#primaryNavTrack` ＋ `#navOverflowToggler` ＋ `#mainNavbarCollapse`，`<768px` 為緊湊雙層社名＋單行分頁列、`>=768px` 為單一列，透過 `initPriorityNavbar()` 僅將超出寬度項目收進下方展開抽屜）與手機直式頁面標題列編排，並於導覽列與頁尾版號提供 `/changelog/` 雙入口；`templates/base.html` 頁尾系統設計／協作署名行須維持全英文（`System Designed by Balance 21st Activity Director & Powered with Google Antigravity`）。`initAppVersionWatcher()` 於頁面載入當下寫入跨分頁共用的 `localStorage`（`balance_version_last_check_ts`）作為 12 小時靜默期，逾時後才於 `visibilitychange`／`pageshow` 向 `/version/`（`no-store`）查詢版號，並公開 `window.notifyServerAppVersion()` 供 `update_row` AJAX 回應順便比對，若 `APP_VERSION` 更新則以 `textContent` 顯示 `#appUpdateBanner` 溫和提示；器材照片採用 `EquipmentImage.versioned_url`（`?v=<mtime>`）與存檔唯一 8 碼雜湊檔名避免舊圖快取殘留。手機觸控熱區（`max-width: 767.98px` 下按鈕 40–48px、輸入框 16px）。`.mobile-scroll-x` 擴展至 `<992px`。於篩選列與 `.table-responsive` 前方配置 `.mobile-scroll-hint`；`initMobileScrollHints()` 不限螢幕寬度斷點，依實際 `scrollWidth > clientWidth + 2` 動態顯示並附帶圖示微動畫（`scrollHintNudge`），滑入中段時延遲透過 `opacity`/`visibility` 淡出，滑至最右端時靠右重新浮現（`.is-at-end`，全程不跳版），支援 `ResizeObserver` 與檢視切換重算。
- **`equipment_list.html`**：磚格／清單切換（`balance_inventory_view`）、民國／西元日期預設排序（無日期者固定墊底依 ID 排）、多選疊加篩選、Modal 輪播與左右切換、多筆 `EquipmentProperty` 顯示。
- **`event_manage.html`**：未登入 GET 顯示 6 欄唯讀預覽（`is_readonly_preview`），附帶登入引導按鈕、Excel 匯出與單項器材照片／備註 Modal（`#eventEqDetailModal`）；所有未登入 POST 異動一律阻擋（一般表單 `302` 導向登入頁、AJAX 回傳 `403` JSON）。已登入模式開放修改 `event_id`（含查重與禁止 `/` 字元驗證並以 `transaction.atomic()` 存檔）、日期防呆、數字框聚焦全選；多選批量加入（`Map` 跨分類與搜尋保留勾選與數量，預設帶入並鎖定上限 `available_qty`；提供「僅看已勾選／清除勾選」與返場提醒；統稱與型號分兩行；預覽窗格置於批量加入上方並支援左右分割切換，一分二時 4:3 照片採 `flex-shrink: 0` 貼齊上下分界線且下方備註為獨立可捲動區 `overflow-y: auto`）；已新增列表含獨立分類標籤欄（`colspan="8"`）與照片／備註預覽按鈕、失焦 Fetch AJAX `JsonResponse` 自動存檔（✅ 齊全 / ⚠️ 缺 N ＋ `version`），以及「移除」字眼與批量移除歸還未返場庫存。唯讀預覽與登入表單皆會顯示由後台 `SiteSetting`（`pk=1`）設定的 `event_id_lookup_url`/`label`/`note`（嚴格驗證 `http(s)`，絕不寫死於 Git）。
- **Django 後台客製（`templates/admin/base_site.html`、`admin_custom.css`、`admin_custom.js`、`admin.py`）**：補齊網站 `favicon.ico`、深色模式輸入框／聚焦／自動填入／核取方塊高對比外框、橫向 `#id_category` 膠囊選項、`90px` `DatalistWidget`、欄位補填即時消除紅字紅框（含取消勾選 `has_property_tag` 連動清除），以及單例 `SiteSettingAdmin`（存在後禁止新增、禁止刪除）。

## 4. 後端、Excel、測試與操作說明書
- **一致性與查詢**：進入儀表板與器材總表時執行 `auto_heal_inventory()`；進出場異動（加入／點收／移除）皆以 `transaction.atomic()` + `select_for_update()` 鎖定庫存，並搭配 `select_related('equipment')` 與 `prefetch_related`。
- **Excel（`views.py`, `admin.py`）**：使用 `content_disposition_header` 處理中文檔名；統一為 **A4 橫向**、**Excel 預設窄邊界**（左右 `0.25"`、上下 `0.75"`、頁首／頁尾 `0.3"`）、單頁寬縮放、`Noto Sans TC` 字體、`print_title_rows` 重複標題列、底部置中頁碼 `第 &P 頁 / 共 &N 頁`、`_excel_display_width` 自動欄寬＋自動換行，以及 `_safe_excel_text` 公式注入防護；活動清冊於 `checkin_qty == 0` 時儲存格留白並加上深色底線。
- **測試與說明書**：修改後須通過 `.venv\Scripts\python.exe manage.py test inventory`（34 項測試）；前台功能異動須同步更新 `templates/manual.html`。

## 5. 後續版本規劃
- 直接讀取根目錄 [`README.md`](../README.md) 中的「未來開發方向」區塊作為後續版本規劃的單一事實來源（不在此重複維護）。
