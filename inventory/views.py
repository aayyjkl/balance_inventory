import re
import unicodedata
from urllib.parse import quote, urlparse
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.db import transaction
from django.db.models import Sum, F
from django.db.models.functions import Greatest
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.utils.dateparse import parse_date
from django.utils.http import content_disposition_header
from .models import Equipment, Event, EventEquipment, SiteSetting
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter


def _safe_excel_text(value):
    """防止匯出的文字欄位在 Excel 中被誤判為公式注入。"""
    if value is None:
        return ''
    text = str(value)
    if text and text[0] in ('=', '+', '-', '@', '\t', '\r'):
        return f"'{text}"
    return text


def _excel_display_width(value):
    """依全形與半形字元估算 Excel 儲存格顯示寬度。"""
    if value is None:
        return 0
    lines = str(value).splitlines() or ['']
    max_line_width = 0.0
    for line in lines:
        line_width = sum(
            2.2 if unicodedata.east_asian_width(ch) in ('F', 'W') else 1.1
            for ch in line
        )
        if line_width > max_line_width:
            max_line_width = line_width
    return max_line_width


def _event_wizard_data(post_data):
    return {
        'event_id': post_data.get('event_id', '').strip(),
        'name': post_data.get('name', '').strip(),
        'location': post_data.get('location', '').strip(),
        'date': post_data.get('date', ''),
        'return_date': post_data.get('return_date', ''),
        'manager': post_data.get('manager', '').strip(),
    }


def _validate_event_id(input_event_id, exclude_pk=None):
    """驗證活動編號長度、路徑安全性與唯一性，回傳錯誤訊息或 None。"""
    if len(input_event_id) > 50:
        return '活動編號長度不得超過 50 個字元。'
    if '/' in input_event_id:
        return '活動編號不可包含斜線「/」字元，請改用連字號「-」或其他符號。'
    qs = Event.objects.filter(event_id=input_event_id)
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    if qs.exists():
        return f'活動編號「{input_event_id}」已存在！'
    return None


def _get_event_id_lookup_context():
    """從系統參數單例安全讀取活動編號查詢連結與提示說明。"""
    cfg = SiteSetting.get_solo()
    raw_url = (cfg.event_id_lookup_url or '').strip()
    parsed = urlparse(raw_url) if raw_url else None
    is_safe_http_url = bool(
        parsed and parsed.scheme.lower() in ('http', 'https') and parsed.netloc
    )
    return {
        'event_id_lookup_url': raw_url if (cfg.event_id_lookup_enabled and is_safe_http_url) else '',
        'event_id_lookup_label': (cfg.event_id_lookup_label or '').strip() or '查詢活動編號',
        'event_id_lookup_note': (cfg.event_id_lookup_note or '').strip(),
    }


def _render_event_form_error(request, message, post_data, existing_ids):
    messages.error(request, message)
    return render(request, 'event_manage.html', {
        'wizard_data': _event_wizard_data(post_data),
        'existing_ids': existing_ids,
        **_get_event_id_lookup_context(),
    })

def auto_heal_inventory():
    # 計算每台器材未歸還的數量
    unreturned_stats = EventEquipment.objects.values('equipment_id').annotate(
        unreturned=Sum(Greatest(F('checkout_qty') - F('checkin_qty'), 0))
    )
    unreturned_map = {r['equipment_id']: r['unreturned'] or 0 for r in unreturned_stats}
    
    equipments = Equipment.objects.all()
    to_update = []
    
    for eq in equipments:
        unreturned = unreturned_map.get(eq.id, 0)
        real_available = max(eq.total_quantity - unreturned, 0)
        if eq.available_qty != real_available:
            eq.available_qty = real_available
            to_update.append(eq)
            
    if to_update:
        Equipment.objects.bulk_update(to_update, ['available_qty'])

# ==========================================
# 1. 主控台 Dashboard
# ==========================================
def dashboard(request):
    auto_heal_inventory()
    equipments = Equipment.objects.all()
    
    available_eqs = equipments.filter(status__in=['正常', '退休'])
    total_items = available_eqs.aggregate(Sum('total_quantity'))['total_quantity__sum'] or 0
    available_items = available_eqs.aggregate(Sum('available_qty'))['available_qty__sum'] or 0
    
    repair_eqs = equipments.filter(status='維修')
    bad_items = repair_eqs.aggregate(Sum('total_quantity'))['total_quantity__sum'] or 0
    
    out_items = total_items - available_items
    if out_items < 0:
        out_items = 0
    
    all_events = list(Event.objects.all().order_by('id'))
    for idx, ev in enumerate(all_events, start=1):
        ev.history_seq = idx
        
    recent_events = sorted(all_events, key=lambda x: x.id, reverse=True)[:15]
    
    return render(request, 'dashboard.html', {
        'total_items': total_items, 'available_items': available_items,
        'bad_items': bad_items, 'out_items': out_items, 'recent_events': recent_events,
    })

# ==========================================
# 2. 器材總表
# ==========================================
def equipment_list(request):
    auto_heal_inventory()
    equipments = list(Equipment.objects.all().prefetch_related('images', 'properties'))
    equipment_data = {}
    for eq in equipments:
        equipment_data[str(eq.id)] = {
            'id': str(eq.id),
            'name': eq.name,
            'brand_model': eq.brand_model,
            'status': eq.status,
            'available': str(eq.available_qty),
            'total': str(eq.total_quantity),
            'unit': eq.unit,
            'remark': eq.remark or '',
            'categories': eq.category_list,
            'images': [img.versioned_url for img in eq.images.all()],
            'prop': [
                {
                    'has_tag': 'true' if p.has_property_tag else 'false',
                    'category_no': p.category_no or 'N/A',
                    'start_seq': p.start_seq or 'N/A',
                    'end_seq': p.end_seq or 'N/A',
                    'summary': p.summary or 'N/A',
                    'brand': p.brand or 'N/A',
                    'useful_life': p.useful_life or 'N/A',
                    'unit': p.unit or 'N/A',
                    'qty': p.qty or 'N/A',
                    'account_date': p.account_date or 'N/A',
                    'purchase_date': p.purchase_date or 'N/A',
                }
                for p in eq.properties.all()
            ],
        }
    return render(request, 'equipment_list.html', {
        'equipments': equipments,
        'equipment_data': equipment_data,
    })

# ==========================================
# 3. 建立新活動
# ==========================================
@login_required
def event_new(request):
    existing_ids = list(Event.objects.values_list('event_id', flat=True))
    if request.method == 'POST':
        form_data = _event_wizard_data(request.POST)
        input_event_id = form_data['event_id']
        date_obj = parse_date(form_data['date'])
        return_date_obj = parse_date(form_data['return_date'])

        if not input_event_id or not form_data['name'] or not form_data['location'] or not form_data['manager']:
            return _render_event_form_error(
                request,
                '❌ 建立失敗：請把所有必填欄位填完整。',
                request.POST,
                existing_ids,
            )

        if not date_obj or not return_date_obj:
            return _render_event_form_error(
                request,
                '❌ 建立失敗：日期格式不正確。',
                request.POST,
                existing_ids,
            )
        
        # 💡 防呆：預定返場日期不能早於出場日期 (後端驗證)
        if return_date_obj < date_obj:
            return _render_event_form_error(
                request,
                '❌ 建立失敗：預定返場日期不能早於出場日期！',
                request.POST,
                existing_ids,
            )

        id_err = _validate_event_id(input_event_id)
        if id_err:
            return _render_event_form_error(
                request,
                f'❌ 建立失敗：{id_err}',
                request.POST,
                existing_ids,
            )

        event = Event.objects.create(
            event_id=input_event_id, 
            name=form_data['name'], 
            location=form_data['location'], # 💡 存入地點
            date=date_obj, 
            return_date=return_date_obj, 
            manager=form_data['manager']
        )
        if request.POST.get('redirect_to') == 'dashboard':
            messages.success(request, f'✔️ 活動「{event.name}」已成功建立！')
            return redirect('dashboard')
        else:
            messages.success(request, '✅ 新活動單據已建立，請開始勾選出場器材')
            return redirect('event_manage', event_id=event.event_id)
            
    return render(request, 'event_manage.html', {
        'existing_ids': existing_ids,
        **_get_event_id_lookup_context(),
    })

# ==========================================
# 4. 活動進出場管理（未登入為唯讀預覽，登入後可清點編輯）
# ==========================================
def event_manage(request, event_id):
    event = get_object_or_404(Event, event_id=event_id)
    if request.method == 'POST':
        if not request.user.is_authenticated:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'ok': False, 'error': 'authentication_required'}, status=403)
            return redirect_to_login(request.get_full_path())

        action = request.POST.get('action')
        if action == 'save_event':
            form_data = _event_wizard_data(request.POST)
            input_event_id = form_data['event_id']
            date_obj = parse_date(form_data['date'])
            return_date_obj = parse_date(form_data['return_date'])

            if not input_event_id or not form_data['name'] or not form_data['location'] or not form_data['manager']:
                messages.error(request, '❌ 儲存失敗：請把所有必填欄位填完整。')
                return redirect('event_manage', event_id=event.event_id)

            if not date_obj or not return_date_obj:
                messages.error(request, '❌ 儲存失敗：日期格式不正確。')
                return redirect('event_manage', event_id=event.event_id)
            
            # 💡 防呆：預定返場日期不能早於出場日期 (後端驗證)
            if return_date_obj < date_obj:
                messages.error(request, '❌ 儲存失敗：預定返場日期不能早於出場日期！已恢復原設定。')
                return redirect('event_manage', event_id=event.event_id)

            id_err = _validate_event_id(input_event_id, exclude_pk=event.pk)
            if id_err:
                messages.error(request, f'❌ 儲存失敗：{id_err}')
                return redirect('event_manage', event_id=event.event_id)

            with transaction.atomic():
                if Event.objects.select_for_update().filter(event_id=input_event_id).exclude(pk=event.pk).exists():
                    messages.error(request, f'❌ 儲存失敗：活動編號「{input_event_id}」已存在！')
                    return redirect('event_manage', event_id=event.event_id)

                event.event_id = input_event_id
                event.name = form_data['name']
                event.location = form_data['location'] # 💡 儲存變更的地點
                event.date = date_obj
                event.return_date = return_date_obj
                event.manager = form_data['manager']
                event.save()

            if request.POST.get('redirect_to') == 'dashboard':
                messages.success(request, f'❗ 活動「{event.name}」資訊已變更')
                return redirect('dashboard')
            else:
                messages.success(request, '✔️ 活動基本資訊已儲存變更')
                return redirect('event_manage', event_id=event.event_id)
            
        elif action == 'add_equipment':
            eq_id = request.POST.get('equipment_id')
            try:
                checkout_qty = int(request.POST.get('checkout_qty', 1))
            except (TypeError, ValueError):
                messages.error(request, '加入失敗：數量格式不正確。')
                return redirect('event_manage', event_id=event.event_id)

            if checkout_qty <= 0:
                messages.error(request, '加入失敗：數量必須大於 0。')
                return redirect('event_manage', event_id=event.event_id)

            with transaction.atomic():
                equipment = Equipment.objects.select_for_update().get(id=eq_id)
                if equipment.available_qty >= checkout_qty:
                    record, created = EventEquipment.objects.get_or_create(
                        event=event, equipment=equipment,
                        defaults={'checkout_qty': checkout_qty, 'checkin_qty': 0, 'remark': ''}
                    )
                    if not created:
                        EventEquipment.objects.filter(id=record.id).update(checkout_qty=F('checkout_qty') + checkout_qty)
                    equipment.available_qty = equipment.available_qty - checkout_qty
                    equipment.save(update_fields=['available_qty'])
                else:
                    messages.error(request, f'加入失敗：{equipment.name} 當前可用庫存不足 ‼️')

        elif action == 'batch_add_equipment':
            raw_ids = request.POST.getlist('equipment_ids')
            eq_ids = []
            seen_ids = set()
            for raw_id in raw_ids:
                cleaned_id = raw_id.strip()
                if not cleaned_id:
                    continue
                try:
                    eq_id = int(cleaned_id)
                except (TypeError, ValueError):
                    messages.error(request, '加入失敗：器材編號格式不正確。')
                    return redirect('event_manage', event_id=event.event_id)
                if eq_id not in seen_ids:
                    seen_ids.add(eq_id)
                    eq_ids.append(eq_id)

            if not eq_ids:
                messages.error(request, '加入失敗：請至少勾選一項器材。')
                return redirect('event_manage', event_id=event.event_id)

            qty_map = {}
            for eq_id in eq_ids:
                try:
                    qty = int(request.POST.get(f'qty_{eq_id}', 0))
                except (TypeError, ValueError):
                    messages.error(request, '加入失敗：部分器材的數量格式不正確。')
                    return redirect('event_manage', event_id=event.event_id)
                if qty <= 0:
                    messages.error(request, '加入失敗：每項勾選器材的攜出數量皆須大於 0。')
                    return redirect('event_manage', event_id=event.event_id)
                qty_map[eq_id] = qty

            with transaction.atomic():
                locked_eqs = {
                    eq.id: eq
                    for eq in Equipment.objects.select_for_update()
                    .filter(id__in=eq_ids)
                    .order_by('id')
                }
                errors = []
                for eq_id, qty in qty_map.items():
                    eq = locked_eqs.get(eq_id)
                    if not eq or eq.status == '維修':
                        errors.append(f'器材 #{eq_id} 目前不可借出')
                    elif eq.available_qty < qty:
                        errors.append(f'{eq.name}（需求 {qty}，僅剩 {eq.available_qty} {eq.unit}）')

                if errors:
                    messages.error(request, '加入失敗，以下項目庫存不足或不可借出：' + '、'.join(errors))
                    return redirect('event_manage', event_id=event.event_id)

                for eq_id, qty in qty_map.items():
                    eq = locked_eqs[eq_id]
                    record, created = EventEquipment.objects.get_or_create(
                        event=event,
                        equipment=eq,
                        defaults={'checkout_qty': qty, 'checkin_qty': 0, 'remark': ''},
                    )
                    if not created:
                        EventEquipment.objects.filter(id=record.id).update(
                            checkout_qty=F('checkout_qty') + qty
                        )
                    eq.available_qty = eq.available_qty - qty
                    eq.save(update_fields=['available_qty'])

            messages.success(request, f'✅ 已成功批量加入 {len(qty_map)} 項器材！')
                
        elif action == 'update_row':
            with transaction.atomic():
                record = EventEquipment.objects.select_for_update().select_related('equipment').get(id=request.POST.get('record_id'))
                equipment = Equipment.objects.select_for_update().get(id=record.equipment_id)
                old_checkin = record.checkin_qty
                try:
                    new_checkin = int(request.POST.get('checkin_qty', 0))
                except (TypeError, ValueError):
                    new_checkin = 0
                if new_checkin > record.checkout_qty:
                    new_checkin = record.checkout_qty
                if new_checkin < 0:
                    new_checkin = 0
                diff = new_checkin - old_checkin
                record.checkin_qty = new_checkin
                record.remark = request.POST.get('remark', '')
                record.save(update_fields=['checkin_qty', 'remark'])
                equipment.available_qty = max(equipment.available_qty + diff, 0)
                equipment.save(update_fields=['available_qty'])
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'ok': True,
                    'record_id': record.id,
                    'checkin_qty': record.checkin_qty,
                    'version': getattr(settings, 'APP_VERSION', ''),
                })
            
        elif action == 'delete_record':
            with transaction.atomic():
                record = EventEquipment.objects.select_for_update().select_related('equipment').get(id=request.POST.get('record_id'))
                equipment = Equipment.objects.select_for_update().get(id=record.equipment_id)
                unreturned_qty = record.checkout_qty - record.checkin_qty
                equipment.available_qty = max(equipment.available_qty + unreturned_qty, 0)
                equipment.save(update_fields=['available_qty'])
                record.delete()
            messages.warning(request, '✅ 已移除該器材項目，庫存已釋放') # 💡 字眼改為移除
            
        # 💡 新增：處理批量移除的後端邏輯
        elif action == 'batch_delete_records':
            record_ids = request.POST.getlist('record_ids')
            if record_ids:
                # 取得選中的所有紀錄
                records = EventEquipment.objects.filter(id__in=record_ids, event=event)
                count = 0
                with transaction.atomic():
                    for record in records:
                        equipment = Equipment.objects.select_for_update().get(id=record.equipment_id)
                        unreturned_qty = record.checkout_qty - record.checkin_qty
                        equipment.available_qty = max(equipment.available_qty + unreturned_qty, 0)
                        equipment.save(update_fields=['available_qty'])
                        record.delete()
                        count += 1
                messages.warning(request, f'✅ 已成功批量移除 {count} 項器材，庫存已釋放')

        return redirect('event_manage', event_id=event.event_id)

    records = list(
        EventEquipment.objects.filter(event=event)
        .select_related('equipment')
        .prefetch_related('equipment__images')
    )
    record_equipment_data = {}
    for r in records:
        r.missing_qty = max(r.checkout_qty - r.checkin_qty, 0)
        eq = r.equipment
        eq_key = str(eq.id)
        if eq_key not in record_equipment_data:
            record_equipment_data[eq_key] = {
                'id': eq_key,
                'name': eq.name,
                'brand_model': eq.brand_model,
                'status': eq.status,
                'unit': eq.unit,
                'remark': eq.remark or '',
                'categories': eq.category_list,
                'images': [img.versioned_url for img in eq.images.all()],
            }

    if request.user.is_authenticated:
        is_readonly_preview = False
        existing_ids = list(Event.objects.exclude(event_id=event_id).values_list('event_id', flat=True))
        available_equipments = Equipment.objects.filter(available_qty__gt=0).exclude(status='維修').prefetch_related('images')
    else:
        is_readonly_preview = True
        existing_ids = []
        available_equipments = []

    return render(request, 'event_manage.html', {
        'event': event,
        'records': records,
        'available_equipments': available_equipments,
        'existing_ids': existing_ids,
        'is_readonly_preview': is_readonly_preview,
        'record_equipment_data': record_equipment_data,
        **_get_event_id_lookup_context(),
    })

# ==========================================
# 💡 匯出 Excel 邏輯 (修正中文檔名編碼問題)
# ==========================================
def export_event_excel(request, event_id):
    event = get_object_or_404(Event, event_id=event_id)
    records = EventEquipment.objects.filter(event=event).select_related('equipment')
    
    # 設定回應為 Excel 格式
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    
    # 💡 修正：使用 Django 內建的 header 處理工具來支援中文檔名，防止變成「下載」
    filename = f"{event.event_id}_器材清冊.xlsx"
    response["Content-Disposition"] = content_disposition_header(
        as_attachment=True,
        filename=filename,
    )
    
    # 建立活頁簿與工作表
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "活動器材清冊"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = '8:8'
    ws.oddFooter.center.text = "第 &P 頁 / 共 &N 頁"
    ws.oddFooter.center.size = 10
    ws.oddFooter.center.font = "Noto Sans TC"
    ws.page_margins.left = 0.25
    ws.page_margins.right = 0.25
    ws.page_margins.top = 0.75
    ws.page_margins.bottom = 0.75
    ws.page_margins.header = 0.3
    ws.page_margins.footer = 0.3
    
    # 1. 寫入活動基本資訊
    base_font = Font(name="Noto Sans TC")
    header_font = Font(name="Noto Sans TC", bold=True)

    ws.append(['活動單號', _safe_excel_text(event.event_id)])
    ws.append(['活動名稱', _safe_excel_text(event.name)])
    ws.append(['活動地點', _safe_excel_text(event.location)])
    ws.append(['出場日期', str(event.date)])
    ws.append(['預定返場', str(event.return_date)])
    ws.append(['填表人', _safe_excel_text(event.manager)])
    for row_idx in range(1, 7):
        ws.cell(row=row_idx, column=1).font = base_font
        ws.cell(row=row_idx, column=2).font = base_font
    ws.append([]) # 空行分隔
    
    # 2. 寫入表格標題列
    headers = ['器材名稱', '廠牌與型號', '攜出數量', '點收返場', '清點狀態', '備註說明']
    ws.append(headers)
    
    # 3. 美化表格標題列與框線
    header_fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")
    thin_gray = Side(style='thin', color='BFBFBF')
    thin_dark = Side(style='thin', color='595959')
    table_border = Border(left=thin_gray, right=thin_gray, top=thin_gray, bottom=thin_gray)
    blank_checkin_border = Border(left=thin_gray, right=thin_gray, top=thin_gray, bottom=thin_dark)

    for cell in ws[8]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = table_border
        
    # 4. 寫入器材資料
    for r in records:
        status = '齊全' if r.checkout_qty <= r.checkin_qty else f'缺少 {r.checkout_qty - r.checkin_qty}'
        checkin_val = None if r.checkin_qty == 0 else r.checkin_qty
        ws.append([
            _safe_excel_text(r.equipment.name),
            _safe_excel_text(r.equipment.brand_model),
            r.checkout_qty,
            checkin_val,
            _safe_excel_text(status),
            _safe_excel_text(r.remark or ''),
        ])
        
        # 讓數字與狀態置中對齊，並套用表格框線與字體
        current_row = ws.max_row
        for col_idx in range(1, 7):
            cell = ws.cell(row=current_row, column=col_idx)
            cell.font = base_font
            cell.border = blank_checkin_border if (col_idx == 4 and r.checkin_qty == 0) else table_border
            if col_idx in (3, 4, 5):
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.alignment = Alignment(vertical="center", wrap_text=True)

    # 5. 依內容自動調整欄寬（保留合理最小值與手寫備註空間）
    col_bounds = {
        1: (12, 50),
        2: (14, 50),
        3: (12, 20),
        4: (12, 20),
        5: (12, 24),
        6: (20, 50),
    }
    for col_idx, (min_w, max_w) in col_bounds.items():
        content_w = max(
            _excel_display_width(ws.cell(row=row_idx, column=col_idx).value)
            for row_idx in range(1, ws.max_row + 1)
        )
        col_letter = get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = round(min(max(content_w + 4, min_w), max_w), 1)

    wb.save(response)
    return response

# ==========================================
# 5. 活動清單總表 (完整紀錄)
# ==========================================
def event_list(request):
    all_events = list(Event.objects.all().order_by('id'))
    
    for idx, ev in enumerate(all_events, start=1):
        ev.history_seq = idx
        
    all_events_sorted = sorted(all_events, key=lambda x: x.id, reverse=True)
    
    return render(request, 'event_list.html', {
        'events': all_events_sorted
    })

# ==========================================
# 6. 系統操作說明書與更新日誌
# ==========================================
_INLINE_MD_PATTERN = re.compile(r'(\*\*[^*]+\*\*|`[^`]+`)')
_MD_LINK_PATTERN = re.compile(r'\[([^\]]+)\]\([^)]+\)')
_VERSION_HEADER_PATTERN = re.compile(
    r'^##\s+\[([^\]]+)\]\s*-\s*([^\(\n]+?)(?:\s*\(Tag:\s*`?([^`\)]+)`?\))?\s*$'
)
_SECTION_HEADER_PATTERN = re.compile(r'^###\s+(.+)$')
_SUB_BULLET_PATTERN = re.compile(r'^\s{2,}-\s+(.+)$')
_TOP_BULLET_PATTERN = re.compile(r'^-\s+(.+)$')
_LEAD_BOLD_PATTERN = re.compile(r'^\*\*([^*]+)\*\*[：:]\s*(.*)$')


def _tokenize_changelog_inline(text):
    """將行內粗體與行內標記拆解為結構化安全片段，避免使用 raw HTML。"""
    cleaned = _MD_LINK_PATTERN.sub(r'\1', text)
    segments = []
    for part in _INLINE_MD_PATTERN.split(cleaned):
        if not part:
            continue
        if part.startswith('**') and part.endswith('**') and len(part) > 4:
            segments.append({'type': 'bold', 'value': part[2:-2]})
        elif part.startswith('`') and part.endswith('`') and len(part) > 2:
            segments.append({'type': 'code', 'value': part[1:-1]})
        else:
            segments.append({'type': 'text', 'value': part})
    return segments


def _parse_changelog_item(raw_text):
    """解析單條更新日誌項目，抽離前置粗體標題與行內片段。"""
    cleaned = _MD_LINK_PATTERN.sub(r'\1', raw_text.strip())
    lead_match = _LEAD_BOLD_PATTERN.match(cleaned)
    if lead_match:
        return {
            'lead': lead_match.group(1).strip(),
            'segments': _tokenize_changelog_inline(lead_match.group(2).strip()),
            'children': [],
        }
    return {
        'lead': '',
        'segments': _tokenize_changelog_inline(cleaned),
        'children': [],
    }


def _section_meta(title):
    """依據小節標題回傳對應圖示與徽章樣式。"""
    if '新增' in title or 'Added' in title:
        return 'bi-stars', 'bg-success text-white'
    if '介面' in title or '體驗' in title or 'Changed' in title:
        return 'bi-layout-text-window-reverse', 'bg-primary text-white'
    if '報表' in title or '列印' in title or 'Excel' in title:
        return 'bi-file-earmark-spreadsheet-fill', 'bg-info text-dark'
    if '安全' in title or 'Security' in title:
        return 'bi-shield-lock-fill', 'bg-warning text-dark'
    if '效能' in title or '測試' in title or '修復' in title or 'Fixed' in title:
        return 'bi-wrench-adjustable-circle-fill', 'bg-secondary text-white'
    return 'bi-check2-circle', 'bg-secondary text-white'


GITHUB_RELEASES_TAG_BASE = 'https://github.com/aayyjkl/balance_inventory/releases/tag/'


def _parse_changelog_markdown(md_text):
    """將 CHANGELOG.md 安全解析為版本卡片與分類清單結構。"""
    intro_lines = []
    releases = []
    current_release = None
    current_section = None
    last_top_item = None

    for raw_line in (md_text or '').splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped == '---':
            continue

        ver_match = _VERSION_HEADER_PATTERN.match(stripped)
        if ver_match:
            version = ver_match.group(1).strip()
            explicit_tag = (ver_match.group(3) or '').strip()
            if explicit_tag:
                tag = explicit_tag
            else:
                clean_ver = version[1:] if version.lower().startswith('v') else version
                tag = f'Releases-{clean_ver}' if clean_ver else ''
            release_url = f'{GITHUB_RELEASES_TAG_BASE}{quote(tag, safe="")}' if tag else ''
            current_release = {
                'version': version,
                'date': ver_match.group(2).strip(),
                'tag': tag,
                'release_url': release_url,
                'is_latest': len(releases) == 0,
                'sections': [],
            }
            releases.append(current_release)
            current_section = None
            last_top_item = None
            continue

        if current_release is None:
            if not stripped.startswith('#'):
                intro_lines.append(_MD_LINK_PATTERN.sub(r'\1', stripped))
            continue

        sec_match = _SECTION_HEADER_PATTERN.match(stripped)
        if sec_match:
            sec_title = sec_match.group(1).strip()
            icon, badge_class = _section_meta(sec_title)
            current_section = {
                'title': sec_title,
                'icon': icon,
                'badge_class': badge_class,
                'items': [],
            }
            current_release['sections'].append(current_section)
            last_top_item = None
            continue

        sub_match = _SUB_BULLET_PATTERN.match(raw_line)
        if sub_match and last_top_item is not None:
            last_top_item['children'].append(_parse_changelog_item(sub_match.group(1)))
            continue

        top_match = _TOP_BULLET_PATTERN.match(stripped)
        if top_match:
            if current_section is None:
                icon, badge_class = _section_meta('版本更新重點')
                current_section = {
                    'title': '版本更新重點',
                    'icon': icon,
                    'badge_class': badge_class,
                    'items': [],
                }
                current_release['sections'].append(current_section)
            item = _parse_changelog_item(top_match.group(1))
            current_section['items'].append(item)
            last_top_item = item

    return {
        'intro': ' '.join(intro_lines),
        'releases': releases,
    }


def manual_view(request):
    return render(request, 'manual.html')


def changelog_view(request):
    changelog_path = settings.BASE_DIR / 'CHANGELOG.md'
    md_text = changelog_path.read_text(encoding='utf-8') if changelog_path.is_file() else ''
    parsed = _parse_changelog_markdown(md_text)
    return render(request, 'changelog.html', {
        'intro': parsed['intro'],
        'releases': parsed['releases'],
    })


def app_version_view(request):
    """回傳目前系統版本號（禁止快取），供長期開啟分頁的前端背景偵測新版。"""
    response = JsonResponse({'version': getattr(settings, 'APP_VERSION', '')})
    response['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    return response