# Balance 器材管理系統 — 專案記憶與開發規範 (GEMINI.md)

本文件彙整「國立虎尾科技大學 Balance 音響控制社 — 器材管理系統」的技術架構、資料庫結構、前端微互動細節與強制開發規範。開啟專案進行任何操作前請務必完整遵守。

## 1. 強制安全與執行規範
- **規劃先行**：任何涉及修改程式碼、執行終端機寫入指令或套用設定變更的任務，必須先輸出完整的「實作計畫（Implementation Plan）」與預計異動的檔案清單，等待使用者明確回覆同意後才能開始動手。
- **嚴格限制存取範圍**：未經使用者明確指定路徑與單次授權，禁止讀取、修改或刪除本專案資料夾以外的任何檔案。
- **資料庫唯讀保護（嚴禁腳本改庫）**：因目前尚未建置自動化備份機制，除非使用者明確核准執行 `migrate`，否則**嚴禁**透過任何原生 SQL、Python 腳本、`manage.py shell` 或 ORM 指令對 `db.sqlite3` 進行新增、修改或刪除資料，亦不可刪除或覆蓋 `media/` 內的現有照片。所有器材與活動資料維護一律透過網頁前台或 Django Admin 後台介面操作。
- **回覆語言與風格**：一律使用台灣繁體中文說明；修改檔案時須維持 4 空格標準縮排，不保留測試用註解或無用程式碼。

## 2. 技術堆疊、環境與版控規範
- **後端框架**：Django + SQLite（`db.sqlite3`）
- **必要 Python 套件**：`Django`、`openpyxl`（Excel 匯出）、`Pillow`（圖片轉正、縮放與 WEBP 轉檔）
- **前端技術**：Bootstrap 5、Bootstrap Icons、原生 JavaScript（DOM 操作、Fetch API 背景自動存檔）
- **虛擬環境（首次建立、後續沿用）**：
  - 舊虛擬環境已移除。初次接手時請先檢查專案根目錄是否存在 `.venv/`；若尚未建立，請建立新的 `.venv/`、安裝上述必要套件、維護 `requirements.txt`，並執行 `.venv\Scripts\python.exe manage.py check` 確認環境正常。
  - 建立完成後，後續所有開發與測試一律直接沿用該 `.venv/`；除非確認環境損壞或套件衝突無法排除，否則請勿刪除重建。
- **Git 版控規則**：
  - **禁止直接修改 `main` 分支**：開始修改任何檔案前，須先從基準點建立並切換至獨立功能分支（使用 `git switch -c feat/...`）。
  - `migrations/` 資料夾及內部遷移檔必須納入 Git 追蹤；`db.sqlite3`、`media/`、`.venv/`、`*.bak` 與快取檔已由 `.gitignore` 排除。

## 3. 資料庫模型架構 (`inventory/models.py`)
- **Equipment（器材主表）**：
  - 欄位：`name`（統稱）、`brand_model`（廠牌與型號，非強制必填 `blank=True`）、`category`（逗號分隔字串，透過 `category_list` 屬性解析並具容錯清理）、`status`（正常 / 維修 / 退休）、`total_quantity`、`available_qty`、`unit`（自由輸入文字欄位）、`remark`。
- **EquipmentImage（器材照片，一對多）**：
  - 依 `order` 與建立時間排序，第一順位為封面圖。
  - 存檔時自動套用 `ImageOps.exif_transpose` 轉正、等比縮放至最大 1200x1200、轉檔為 `WEBP`（品質 85）並以安全字元重命名。
  - 綁定 `post_delete` 與 `pre_save` Signal，刪除或更換圖片時自動清除硬碟舊檔。
- **EquipmentProperty（社團財務管理清冊，一對多）**：
  - 欄位：`has_property_tag`、分類編號、起訖序號、摘要、廠牌、耐用年限、財產單位、財產數量、入帳日期、購置日期。
  - 後台防呆：勾選「包含財產標籤」時，其餘清冊欄位強制為必填。
- **Event（活動紀錄）**：
  - 欄位：`event_id`（唯一）、`name`、`location`（活動地點，必填）、`date`（出場日期）、`return_date`（預計返場日期）、`manager`（填表人）。
- **EventEquipment（活動進出場與點收關聯）**：
  - 欄位：`event`、`equipment`、`checkout_qty`（攜出數量）、`checkin_qty`（返場數量）、`remark`，具 `unique_together = ('event', 'equipment')`。

## 4. 前台介面與微互動細節 (UI/UX)
- **主題與響應式設計 (`base.html`, `style.css`, `main.js`)**：
  - 支援「自動（系統）/ 淺色 / 深色」三模式切換，存於 `localStorage`（`balance_theme`），`<head>` 內含防閃白腳本。
  - `style.css` 包含 `[data-bs-theme="dark"]` 專屬對比度覆寫（須保護 `.badge.text-dark` 在深色模式下不被反白）與手機版 App 化觸控優化（`max-width: 767.98px`，按鈕高度 40-48px、輸入框 16px 防 iOS 放大、`.mobile-scroll-x` 橫向滑動列）。
- **儀表板 (`dashboard.html`)**：
  - 統計「維修中」、「在庫可用 / 總數（含正常與退休）」、「出場外流」三張卡片。
  - 顯示最近 15 筆活動（含活動地點），支援表頭點擊動態排序（`sortTable`）與匯出 Excel。
- **器材總表 (`equipment_list.html`)**：
  - 支援磚格 / 清單雙檢視模式並記憶於 `localStorage`（`balance_inventory_view`）。
  - 預設排序為「購置/入帳日期 (新→舊)」：前端將民國年（小於 1000）自動加 1911 轉為 `YYYYMMDD` 比對，無日期者不論升降冪皆固定墊底（依 ID 排序）。
  - 支援分類與狀態多選疊加篩選、詳細資訊 Modal（圖片輪播、左右切換前後器材、多筆財產清冊顯示），右上角「管理器材」開新分頁連至 `/admin/inventory/equipment/`。
- **活動清單與進出場管理 (`event_list.html`, `event_manage.html`)**：
  - `event_list.html` 顯示完整活動紀錄與「管理活動」後台按鈕（`/admin/inventory/event/`）。
  - `event_manage.html` 具活動編號即時查重、日期防呆、分類與關鍵字搜尋、器材預覽、數量上限鎖定、輸入框聚焦全選（Auto-select）。
  - **點收自動存檔**：修改返場數量或備註失去焦點（`onchange`）時透過 Fetch API 背景儲存並即時切換狀態（✅ 齊全 / ⚠️ 缺 N）。
  - 所有刪除字眼統一為「移除」，並具備全選 Checkbox 與「批量移除」功能，移除後自動歸還未返場庫存。

## 5. 後端邏輯、報表與操作說明書 (`views.py`, `admin.py`, `manual.html`)
- **庫存自動校正**：進入儀表板與器材總表時執行 `auto_heal_inventory()` 重新核對 `available_qty`。
- **Excel 報表匯出**：活動清冊（`export_event_excel`）與後台總清冊（`export_equipment_to_excel`）皆以 `openpyxl` 產出 `.xlsx`，並透過 Django `content_disposition_header` 處理中文檔名編碼。
- **後台自訂工具**：`DatalistWidget` 動態彙整資料庫與預設常用單位；器材分類採多選核取方塊。
- **操作說明書同步**：`templates/manual.html` 採 Bootstrap Accordion 呈現四大模組說明；每次新增或變更前台功能後，必須同步更新對應章節內容。