# Balance Inventory — Project Rules (GEMINI.md)

## 1. Mandatory Rules & Safety
- **Response & Style**: Always respond in Traditional Chinese (Taiwan). Keep 4-space indentation; leave no debug comments or dead code.
- **Plan First**: Before editing code, writing files, or running state-changing commands, output a full Implementation Plan and target file list, and wait for explicit user approval.
- **Workspace Boundary**: Never read, modify, or delete files outside this project directory without explicit per-path user authorization.
- **Read-Only DB & Media**: Unless `migrate` is explicitly approved, NEVER modify `db.sqlite3` via SQL, scripts, `manage.py shell`, or ORM, and NEVER delete/overwrite files in `media/`. Maintain data only via the web UI or Django Admin.
- **Rule Mirror Sync**: Whenever updating `GEMINI.md`, always sync the 1-to-1 Traditional Chinese human-reference file `docs/GEMINI.zh-TW.md`.

## 2. Stack, Env, Security & Git
- **Stack**: Django + SQLite (`db.sqlite3`), `openpyxl`, `Pillow`, Bootstrap 5, Bootstrap Icons, Vanilla JS.
- **Venv**: Reuse root `.venv/` (`.venv\Scripts\python.exe manage.py check` and `manage.py test inventory`); keep `requirements.txt` synced. Never recreate `.venv/` unless unrecoverable.
- **Env & Secrets (`config/settings.py`)**: Load `DJANGO_SECRET_KEY` from `.env` / env vars via `_load_dotenv` (never hardcode keys; `DEBUG=False` raises `ImproperlyConfigured` if missing). Keep security headers (`SECURE_CONTENT_TYPE_NOSNIFF`, `X_FRAME_OPTIONS='DENY'`, `SESSION_COOKIE_HTTPONLY`, `SameSite='Lax'`, `SECURE_REFERRER_POLICY='same-origin'`) and `DJANGO_SECURE_SSL` toggle.
- **DEBUG & Deploy**: User toggles `DEBUG = True` locally for testing (NEVER commit `DEBUG = True`; production stays `False`). Deployed on PythonAnywhere via `git pull` + `collectstatic --noinput` + Reload; Force HTTPS is enabled in dashboard, so server `.env` sets only `DJANGO_SECRET_KEY` (do NOT enable `DJANGO_SECURE_SSL=True` without proxy headers).
- **Git & Releases**: NEVER edit `main` directly—branch off `feat/...` first. Track `migrations/`; ignore `db.sqlite3`, `media/`, `.venv/`, `.env`, `staticfiles/`, `*.bak`. Remote is `origin` (`https://github.com/aayyjkl/balance_inventory.git`). Sync `templates/base.html` footer version, `CHANGELOG.md` (developer perspective), and `Releases-x.y.z` tag (current: `v1.1.1` / `Releases-1.1.1`); write GitHub Release notes from an end-user / general-audience perspective.

## 3. Frontend Security & UI Invariants
- **Zero-XSS**: Pass backend data only via Django `json_script` or `data-*` attributes; forbid inline `<script>` string interpolation and dynamic `innerHTML`. Render with `createElement`/`textContent`/`replaceChildren` and relative-path or `http(s)` image URL allowlisting.
- **Themes & OLED Dark Mode (`style.css`)**: Three-state theme (`balance_theme`: auto/light/dark) with no-flash head script. Under `[data-bs-theme="dark"]`, `燈光` (`#b07400`), `音響` (`#097d99`), and `常用` (`#198754`) filter buttons (hover/focus/active) and badges use `#ffffff` text for OLED comfort (preserve light-mode colors).
- **Responsive & Scroll Hints (`main.js`)**: Mobile touch targets (40–48px, 16px inputs under `max-width: 767.98px`). `.mobile-scroll-x` covers `<992px`. Place `.mobile-scroll-hint` before filter bars & `.table-responsive`; `initMobileScrollHints()` detects `scrollWidth > clientWidth + 2` regardless of viewport width, fades via `opacity`/`visibility` when scrolled/at-end (no layout shift), and supports `ResizeObserver` + view toggle.
- **`equipment_list.html`**: Grid/list toggle (`balance_inventory_view`), default ROC/AD date sort (date-less items always last by ID), multi-select filters, modal carousel/navigation, multi-row `EquipmentProperty`.
- **`event_manage.html`**: Duplicate `event_id` check, date guard, auto-select inputs. Multi-select batch picker (`Map` preserves checked items & qty across category/search filters; defaults to & caps at `available_qty`; "only selected"/"clear" controls; return reminder; name/brand on 2 lines; split-pane preview above batch-add button). Added table includes category badge column (`colspan="8"`), blur-save Fetch `JsonResponse` (`✅ 齊全`/`⚠️ 缺 N`), and "移除" wording with batch remove returning unreturned stock.

## 4. Backend, Excel, Tests & Manual
- **Consistency & Queries**: Run `auto_heal_inventory()` on dashboard/equipment list; wrap checkout/checkin/remove actions in `transaction.atomic()` + `select_for_update()`. Use `select_related('equipment')` and `prefetch_related`.
- **Excel (`views.py`, `admin.py`)**: Export `.xlsx` with `content_disposition_header`, **A4 Landscape**, **Excel Narrow margins** (L/R `0.25"`, T/B `0.75"`, H/F `0.3"`), fit-to-1-page-wide, `Noto Sans TC`, `print_title_rows`, centered footer `第 &P 頁 / 共 &N 頁`, `_excel_display_width` auto-width + `wrap_text`, and `_safe_excel_text` formula-injection guard. Leave `checkin_qty == 0` cells blank with dark bottom border.
- **Tests & Manual**: Keep `inventory/tests.py` (14 tests) passing via `.venv\Scripts\python.exe manage.py test inventory`. Sync `templates/manual.html` Accordion whenever UI features change.

## 5. Roadmap
- Read the "未來開發方向" section in `README.md` as the single source of truth for upcoming version plans.
