import csv
from django.http import HttpResponse
from django.utils.http import content_disposition_header
from django.shortcuts import render, get_object_or_404, redirect
from django.db.models import Sum
from django.contrib import messages
from .models import Equipment, Event, EventEquipment
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

def auto_heal_inventory():
    for eq in Equipment.objects.all():
        records = EventEquipment.objects.filter(equipment=eq)
        unreturned = 0
        for r in records:
            diff = r.checkout_qty - r.checkin_qty
            if diff > 0:
                unreturned += diff
        real_available = eq.total_quantity - unreturned
        if real_available < 0:
            real_available = 0
        if eq.available_qty != real_available:
            eq.available_qty = real_available
            eq.save(update_fields=['available_qty'])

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
    equipments = Equipment.objects.all().prefetch_related('images')
    return render(request, 'equipment_list.html', {'equipments': equipments})

# ==========================================
# 3. 建立新活動
# ==========================================
def event_new(request):
    existing_ids = list(Event.objects.values_list('event_id', flat=True))
    if request.method == 'POST':
        input_event_id = request.POST.get('event_id').strip()
        if Event.objects.filter(event_id=input_event_id).exists():
            messages.error(request, f'❌ 建立失敗：活動編號「{input_event_id}」已存在！')
            return render(request, 'event_manage.html', {
                'wizard_data': {
                    'event_id': input_event_id, 
                    'name': request.POST.get('name'),
                    'location': request.POST.get('location'), # 💡 記錄地點
                    'date': request.POST.get('date'), 
                    'return_date': request.POST.get('return_date'),
                    'manager': request.POST.get('manager'),
                },
                'existing_ids': existing_ids
            })

        event = Event.objects.create(
            event_id=input_event_id, 
            name=request.POST.get('name'), 
            location=request.POST.get('location'), # 💡 存入地點
            date=request.POST.get('date'), 
            return_date=request.POST.get('return_date'), 
            manager=request.POST.get('manager')
        )
        if request.POST.get('redirect_to') == 'dashboard':
            messages.success(request, f'✔️ 活動「{event.name}」已成功建立！')
            return redirect('dashboard')
        else:
            messages.success(request, '✅ 新活動單據已建立，請開始勾選出場器材')
            return redirect('event_manage', event_id=event.event_id)
            
    return render(request, 'event_manage.html', {'existing_ids': existing_ids})

# ==========================================
# 4. 活動進出場管理
# ==========================================
def event_manage(request, event_id):
    event = get_object_or_404(Event, event_id=event_id)
    existing_ids = list(Event.objects.exclude(event_id=event_id).values_list('event_id', flat=True))
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'save_event':
            event.name = request.POST.get('name')
            event.location = request.POST.get('location') # 💡 儲存變更的地點
            event.date = request.POST.get('date')
            event.return_date = request.POST.get('return_date')
            event.manager = request.POST.get('manager')
            event.save()
            if request.POST.get('redirect_to') == 'dashboard':
                messages.success(request, f'❗ 活動「{event.name}」資訊已變更')
                return redirect('dashboard')
            else:
                messages.success(request, '✔️ 活動基本資訊已儲存變更')
                return redirect('event_manage', event_id=event.event_id)
            
        elif action == 'add_equipment':
            eq_id = request.POST.get('equipment_id')
            checkout_qty = int(request.POST.get('checkout_qty', 1))
            equipment = get_object_or_404(Equipment, id=eq_id)
            if equipment.available_qty >= checkout_qty:
                record, created = EventEquipment.objects.get_or_create(
                    event=event, equipment=equipment,
                    defaults={'checkout_qty': checkout_qty, 'checkin_qty': 0, 'remark': ''}
                )
                if not created:
                    record.checkout_qty += checkout_qty
                    record.save()
                equipment.available_qty -= checkout_qty
                equipment.save()
            else:
                messages.error(request, f'加入失敗：{equipment.name} 當前可用庫存不足 ‼️')
                
        elif action == 'update_row':
            record = get_object_or_404(EventEquipment, id=request.POST.get('record_id'))
            old_checkin = record.checkin_qty
            new_checkin = int(request.POST.get('checkin_qty', 0))
            if new_checkin > record.checkout_qty:
                new_checkin = record.checkout_qty
            diff = new_checkin - old_checkin
            record.checkin_qty = new_checkin
            record.remark = request.POST.get('remark', '')
            record.save()
            equipment = record.equipment
            equipment.available_qty += diff
            equipment.save()
            
        elif action == 'delete_record':
            record = get_object_or_404(EventEquipment, id=request.POST.get('record_id'))
            equipment = record.equipment
            unreturned_qty = record.checkout_qty - record.checkin_qty
            equipment.available_qty += unreturned_qty
            equipment.save()
            record.delete()
            messages.warning(request, '✅ 已移除該器材項目，庫存已釋放') # 💡 字眼改為移除
            
        # 💡 新增：處理批量移除的後端邏輯
        elif action == 'batch_delete_records':
            record_ids = request.POST.getlist('record_ids')
            if record_ids:
                # 取得選中的所有紀錄
                records = EventEquipment.objects.filter(id__in=record_ids, event=event)
                count = 0
                for record in records:
                    equipment = record.equipment
                    unreturned_qty = record.checkout_qty - record.checkin_qty
                    equipment.available_qty += unreturned_qty
                    equipment.save()
                    record.delete()
                    count += 1
                messages.warning(request, f'✅ 已成功批量移除 {count} 項器材，庫存已釋放')

        return redirect('event_manage', event_id=event.event_id)

    records = EventEquipment.objects.filter(event=event)
    available_equipments = Equipment.objects.filter(available_qty__gt=0).exclude(status='維修')
    return render(request, 'event_manage.html', {
        'event': event, 'records': records, 'available_equipments': available_equipments, 'existing_ids': existing_ids
    })

# ==========================================
# 💡 匯出 Excel 邏輯 (修正中文檔名編碼問題)
# ==========================================
def export_event_excel(request, event_id):
    event = get_object_or_404(Event, event_id=event_id)
    records = EventEquipment.objects.filter(event=event)
    
    # 設定回應為 Excel 格式
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    
    # 💡 修正：使用 Django 內建的 header 處理工具來支援中文檔名，防止變成「下載」
    from django.utils.http import content_disposition_header
    filename = f"{event.event_id}_器材清冊.xlsx"
    response["Content-Disposition"] = content_disposition_header(
        as_attachment=True,
        filename=filename,
    )
    
    # 建立活頁簿與工作表
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "活動器材清冊"
    
    # 1. 寫入活動基本資訊
    ws.append(['活動單號', event.event_id])
    ws.append(['活動名稱', event.name])
    ws.append(['活動地點', event.location])
    ws.append(['出場日期', str(event.date)])
    ws.append(['預定返場', str(event.return_date)])
    ws.append(['填表人', event.manager])
    ws.append([]) # 空行分隔
    
    # 2. 寫入表格標題列
    headers = ['器材名稱', '廠牌與型號', '攜出數量', '點收返場', '清點狀態', '備註說明']
    ws.append(headers)
    
    # 3. 美化表格標題列
    header_font = Font(bold=True)
    header_fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")
    for cell in ws[8]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center")
        
    # 4. 設定合適的欄寬
    ws.column_dimensions['A'].width = 25  # 器材名稱
    ws.column_dimensions['B'].width = 30  # 廠牌型號
    ws.column_dimensions['C'].width = 12  # 攜出數量
    ws.column_dimensions['D'].width = 12  # 點收返場
    ws.column_dimensions['E'].width = 12  # 狀態
    ws.column_dimensions['F'].width = 35  # 備註
    
    # 5. 寫入器材資料
    for r in records:
        status = '齊全' if r.checkout_qty <= r.checkin_qty else f'缺少 {r.checkout_qty - r.checkin_qty}'
        ws.append([
            r.equipment.name, 
            r.equipment.brand_model, 
            r.checkout_qty, 
            r.checkin_qty, 
            status, 
            r.remark or ''
        ])
        
        # 讓數字與狀態置中對齊
        current_row = ws.max_row
        ws.cell(row=current_row, column=3).alignment = Alignment(horizontal="center")
        ws.cell(row=current_row, column=4).alignment = Alignment(horizontal="center")
        ws.cell(row=current_row, column=5).alignment = Alignment(horizontal="center")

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
# 6. 系統操作說明書
# ==========================================
def manual_view(request):
    return render(request, 'manual.html')