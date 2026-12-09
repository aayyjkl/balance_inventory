# balance_inventory
A Club Equipment and Activity Manager

balance_inventory 是一套使用 Django 開發的社團器材與活動管理系統，專為校內社團、活動組織或器材管理單位設計，協助快速管理器材庫存、活動借用、返還紀錄與財務清冊資料。

## 專案簡介

這個系統整合了以下核心功能：

- 器材庫存管理：管理器材名稱、廠牌型號、分類、狀態、總數量與可用數量
- 活動借用與批量選取：建立活動、支援跨分類／關鍵字多選批量加入出場器材，並提供左右分割圖文預覽與上限防呆
- 返場點收與庫存修正：支援失焦背景自動存檔點收、批量移除釋放庫存，並依據活動紀錄自動校正實際可用庫存
- 器材照片管理：支援多圖上傳、EXIF 自動轉正、等比縮放與 WEBP 轉檔展示
- 財務/財產資料管理：可記錄財產標籤相關資訊與多筆清冊資料
- A4 橫向即印 Excel 報表：活動器材清冊與後台總清冊皆預設 A4 橫向窄邊界、自動欄寬、換頁重複標題列與頁碼，並針對未點收項目留白加底線方便紙本手寫

## 功能特色

- 直覺化的儀表板，快速檢視器材狀態統計與最近活動概況
- 支援磚格／清單雙檢視與深色／淺色／自動三種護眼主題（經深色模式與 OLED 舒適度調校）
- 橫向篩選列與寬表格內建動態溢出偵測文字提示，兼顧各尺寸手機、平板與桌面瀏覽體驗
- 支援活動器材免登入唯讀預覽與單項器材照片／備註檢視，登入後無縫接軌清點與編輯
- 內建「系統操作說明書」（`/manual/`）與「更新日誌」（`/changelog/`），方便社團幹部與管理者快速上手並掌握版本演進
- 強化前後端資料序列化與安全設定（`.env` 金鑰分離、`json_script` 防 XSS 注入、Excel 公式注入防護與安全標頭）

## 技術堆疊

- Python 3
- Django
- SQLite（預設資料庫）
- Pillow（圖片轉正、縮放與 WEBP 處理）
- openpyxl（Excel 報表匯出與列印排版）
- Bootstrap 5 / Bootstrap Icons / 原生 JavaScript

## 安裝方式

1. Clone 此專案
   ```bash
   git clone https://github.com/aayyjkl/balance_inventory.git
   cd balance_inventory
   ```

2. 建立並啟用虛擬環境
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Linux / macOS
   .venv\Scripts\activate     # Windows
   ```

3. 安裝依賴套件
   ```bash
   pip install -r requirements.txt
   ```

4. 設定環境變數（金鑰分離）
   ```bash
   cp .env.example .env       # Windows CMD 可用 copy .env.example .env
   ```
   請編輯 `.env` 並填入隨機產生的 `DJANGO_SECRET_KEY`（可用下列指令產生）：
   ```bash
   python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
   ```

5. 執行資料庫初始化
   ```bash
   python manage.py migrate
   ```

6. 建立管理員帳號
   ```bash
   python manage.py createsuperuser
   ```

7. 啟動開發伺服器
   ```bash
   python manage.py runserver
   ```

開啟瀏覽器後，前往 http://127.0.0.1:8000/ 即可使用。

> **正式部署提醒**：請務必在 WSGI / ASGI 伺服器（如 nginx + gunicorn / PythonAnywhere）環境設定高強度 `DJANGO_SECRET_KEY`（若全站採 HTTPS 請設 `DJANGO_SECURE_SSL=True`），確認 `config/settings.py` 的 `DEBUG = False`，並重新執行 `python manage.py collectstatic` 生成 `staticfiles` 資料夾。

## 專案結構

- `inventory/`：器材、活動與借用相關模型、視圖、後台設定與單元測試
- `templates/`：前端頁面模板（儀表板、器材總表、活動管理與操作說明書）
- `static/`：靜態資源（CSS、JavaScript、圖片）
- `config/`：Django 設定與 URL 配置

## 未來開發方向

- **v1.1.3（已於本版完成）**
  - 靜態資源內容雜湊與頁面防快取自動更新（免手動重整即套用新版）
  - 器材照片更換防快取即時同步顯示
  - 前景切換新版本無打擾提示條
- **v1.1.2（已於前版完成）**
  - 活動器材免登入預覽
  - 新增更新日誌（Changelog）頁面
  - 優化手機版直式標題列編排
- **v1.2.0 — 框架與相依套件將全面迎來升級**
