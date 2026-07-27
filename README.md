# balance_inventory
A Club Equipment and Activity Manager

balance_inventory 是一套使用 Django 開發的社團器材與活動管理系統，專為校內社團、活動組織或器材管理單位設計，協助你快速管理器材庫存、活動借用、返還紀錄與財務相關資料。

## 專案簡介

這個系統整合了以下核心功能：

- 器材庫存管理：管理器材名稱、分類、狀態、總數量與可用數量
- 活動借用流程：建立活動、選擇器材、記錄出場與返場數量
- 自動庫存修正：依據活動借用紀錄自動計算目前實際可用庫存
- 器材照片管理：支援圖片上傳、壓縮與展示
- 財務/財產資料管理：可記錄財產標籤相關資訊與清冊資料
- 報表與匯出：可匯出活動相關資料供後續整理與報表使用

## 功能特色

- 直覺化的儀表板，快速檢視器材與活動概況
- 支援活動管理與器材出入場流程
- 可追蹤每個活動的器材借用情況
- 提供簡潔的管理介面，方便社團成員與管理者使用

## 技術堆疊

- Python
- Django
- SQLite（預設資料庫）
- Pillow（圖片處理）
- openpyxl（Excel 匯出）

## 安裝方式

1. Clone 此專案
   ```bash
   git clone https://github.com/your-username/balance_inventory.git
   cd balance_inventory
   ```

2. 建立虛擬環境
   ```bash
   python -m venv venv
   source venv/bin/activate  # Linux / macOS
   venv\Scripts\activate     # Windows
   ```

3. 安裝依賴套件
   ```bash
   pip install -r requirements.txt
   ```

4. 執行資料庫初始化
   ```bash
   python manage.py migrate
   ```

5. 建立管理員帳號
   ```bash
   python manage.py createsuperuser
   ```

6. 啟動開發伺服器
   ```bash
   python manage.py runserver
   ```

開啟瀏覽器後，前往 http://127.0.0.1:8000/ 即可使用。

若要正式部署請套用到 WSGI 或 ASGI 伺服器上(ex : nginx)，且記得把```Debug=True```改為```False```。

## 專案結構

- inventory/：器材、活動與借用相關模型與視圖
- templates/：前端頁面模板
- static/：靜態資源（CSS、JavaScript、圖片）
- config/：Django 設定與 URL 配置

## 未來開發方向

- 