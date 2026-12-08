# 更新日誌 (CHANGELOG)

本文件記錄「國立虎尾科技大學 Balance 音響控制社 — 器材管理系統」各版本之功能新增、介面優化與系統調整歷程。

---

## [v1.1.1] - 2026-12-08

### 新增功能 (Added)
- **活動器材列表顯示分類標籤**：於活動器材管理頁「已新增的器材列表」新增獨立「分類」欄位，顯示各器材彩色分類標籤（燈光／音響／常用／其他／未分類）。
- **活動出場器材多選批量加入**：將原本單選下拉升級為多選批量加入清單，支援逐項設定攜出數量（預設帶入可用庫存並防呆鎖定上限）、跨分類過濾與關鍵字搜尋保留已勾選項目與數量、提供「僅看已勾選」及「清除勾選」快捷按鈕，並加入「須完成返場點收才可於其他活動再次新增」之醒目提醒。
- **批量加入後端交易與庫存保護**：`event_manage` 視圖新增 `batch_add_equipment` 處理，使用 `transaction.atomic()` 與 `select_for_update()` 進行整批前置驗證，避免併發超借或產生負庫存。
- **橫向捲動動態溢出文字提示**：新增不限螢幕寬度斷點之動態偵測（`scrollWidth > clientWidth`），涵蓋儀表板、器材總表、活動清單與活動管理頁之篩選列與響應式表格；偵測溢出時於容器前方顯示一行文字提示，開始滑動或滑到底時柔和淡出且不造成版面跳動。

### 介面與體驗優化 (Changed)
- **多選清單與左右分割切換預覽**：多選清單內將「器材統稱」與「廠牌型號」分兩行呈現；預覽窗格移至「批量加入」按鈕列上方並改為「左右分割」切換（左清單、右預覽），再次點擊「收合」或右上角關閉鈕即恢復全寬清單。
- **深色模式對比度與 OLED 舒適度調校**：針對 `[data-bs-theme="dark"]` 調整「燈光／音響／常用」分類按鈕（懸停、聚焦、選取）與彩色標籤，統一採用降明度暖琥珀金、沉穩青藍與綠底搭純白字，兼具可讀性與夜間瀏覽舒適度。
- **高解析度與平板橫向滑動適配**：將 `.mobile-scroll-x` 單行橫向滑動與圓潤藥丸按鈕規則擴展至 `< 992px`，涵蓋高解析度手機、橫屏與平板排版。

### 報表與列印優化 (Excel)
- **統一列印版面與字體規格**：活動器材清冊與後台財產總清冊 Excel 匯出皆預設為 **A4 橫向**、**Excel 預設窄邊界**、單頁寬縮放、指定 `Noto Sans TC` 字體，並加上換頁自動重複標題列（`print_title_rows`）與底部置中頁碼（`第 &P 頁 / 共 &N 頁`）。
- **自動欄寬與手寫點收友善格式**：兩支匯出功能改依全形／半形字元自動計算各欄顯示寬度並啟用自動換行，避免文字被截斷；活動清冊中點收數量為 `0` 的儲存格改為留白並加上細框線與深色底線，方便印出後手寫點收。

### 資訊安全強化 (Security)
- **金鑰分離與環境變數設定**：移除 [settings.py](config/settings.py) 內硬編碼的預設金鑰，改由專案根目錄 `.env` 或環境變數讀取 `DJANGO_SECRET_KEY`，並新增 `.env.example` 設定範本與正式環境未設金鑰阻擋機制；同步補齊瀏覽器安全標頭（`SECURE_CONTENT_TYPE_NOSNIFF`、`X_FRAME_OPTIONS = 'DENY'`、`SESSION_COOKIE_HTTPONLY`、`SECURE_REFERRER_POLICY`）與 `DJANGO_SECURE_SSL` HTTPS 開關。
- **消除前端 XSS 與注入風險**：
  - `equipment_list` 改於後端組裝資料並以 Django `json_script` 安全序列化輸出，移除模板內手刻 JS 物件拼接與 `innerHTML` 圖片標籤插值，改用 `document.createElement` 與圖片路徑白名單驗證。
  - [base.html](templates/base.html) 系統提示改由純資料節點交由 `main.js` 讀取，移除行內 `<script>alert(...)</script>` 拼接；[event_manage.html](templates/event_manage.html) 狀態徽章改採 `textContent` 安全建構並驗證預覽圖片路徑。
- **Excel 公式注入防護與 AJAX 回應最佳化**：兩支 Excel 匯出功能新增 `_safe_excel_text` 防護開頭為 `=`、`+`、`-`、`@` 之文字被誤判為公式；`event_manage` 之 `update_row` AJAX 請求改回傳輕量 `JsonResponse`。

### 效能、測試與文件 (Performance, Tests & Docs)
- **查詢效能優化**：為 `event_manage` 與 `export_event_excel` 補齊 `select_related('equipment')` 及 `prefetch_related('images')`。
- **操作說明書同步更新**：全面更新 [manual.html](templates/manual.html) 四大章節內容以涵蓋本次所有新功能與列印／操作細節。
- **單元測試擴充**：於 `inventory/tests.py` 建立 11 項自動化單元測試，涵蓋批量加入交易保護、分類標籤渲染、預覽版面、Excel 框線／欄寬／A4 橫向設定、橫向滑動提示與操作說明書。

---

## [v1.1.0] - 2026-07-28 (Tag: `Releases-1.1.0`)

- 修復已知的安全漏洞。
- 更改 `equipment_list` 的標題列排版樣式。
- 更改 `event_manage` 選擇器材後出現的器材資料排版樣式。

---

## [v1.0.0] - 2026-07-28 (Tag: `Release`)

- 1.0 正式版發佈：具備器材總表（磚格／清單雙檢視、多圖 WEBP 壓縮輪播與財產清冊）、活動進出場管理、失焦自動存檔點收、儀表板統計、深淺色三模式切換、Excel 匯出與操作說明書。
