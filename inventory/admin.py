from django import forms
from django.contrib import admin
from .models import Equipment, EquipmentImage, EquipmentProperty, Event, SiteSetting

admin.site.site_header = 'Balance 器材管理後台'
admin.site.site_title = 'Balance 器材管理後台'
admin.site.index_title = '系統資料與參數管理'
import unicodedata
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from django.http import HttpResponse
from django.utils.safestring import mark_safe
from django.utils.html import escape

# ... (DatalistWidget 保持不變) ...

# ==========================================
# 💡 新增 1：自訂的 HTML5 Datalist 小工具
# ==========================================
# 💡 改回原生 HTML5 <datalist> 呼叫方式，並設定寬度為 65px
class DatalistWidget(forms.TextInput):
    def __init__(self, datalist, *args, **kwargs):
        self.datalist = datalist
        super().__init__(*args, **kwargs)

    def render(self, name, value, attrs=None, renderer=None):
        if attrs is None:
            attrs = {}
            
        # 設定 datalist 的對應 ID
        list_id = f"{name}_datalist"
        attrs['list'] = list_id
        
        # 關閉瀏覽器歷史紀錄，減少原生選單閃爍的問題
        attrs['autocomplete'] = 'off'
        
        # 💡 放寬輸入框寬度，確保中文單位與瀏覽器下拉箭頭完整顯示
        current_style = attrs.get('style', '')
        attrs['style'] = f"{current_style} width: 90px;".strip()
        
        # 1. 取得原生輸入框的 HTML，並強制轉為標準字串 (str)
        input_html = str(super().render(name, value, attrs, renderer))
        
        # 2. 組裝 datalist 的 HTML
        options = ''.join([f'<option value="{escape(item)}">' for item in self.datalist])
        datalist_html = f'<datalist id="{list_id}">{options}</datalist>'
        
        # 3. 透過 mark_safe 宣告這段 HTML 是安全的
        return mark_safe(input_html + datalist_html)

# ==========================================
# 💡 新增 2：動態抓取資料庫中出現過的所有單位 + 預設單位
# ==========================================
def get_all_units():
    preset_units = ['台', '支', '顆', '條', '個', '捆', '組', '盒', '箱', '套', '盞', '具', '件', '張']
    try:
        from .models import Equipment, EquipmentProperty # 💡 修正查詢來源
        existing_units = list(Equipment.objects.values_list('unit', flat=True).distinct())
        existing_prop_units = list(EquipmentProperty.objects.values_list('unit', flat=True).distinct())
        all_units = set(preset_units + existing_units + existing_prop_units)
        return [u for u in all_units if u and str(u).strip()]
    except Exception:
        return preset_units

class EquipmentImageInline(admin.TabularInline):
    model = EquipmentImage
    extra = 3
    ordering = ['order']

# ==========================================
# 💡 新增：清冊資料的獨立表單與 Inline
# ==========================================
class EquipmentPropertyForm(forms.ModelForm):
    class Meta:
        model = EquipmentProperty
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # 為財產單位加上下拉選單
        available_units = get_all_units()
        self.fields['unit'].widget = DatalistWidget(datalist=available_units)

    def clean(self):
        cleaned_data = super().clean()
        has_tag = cleaned_data.get('has_property_tag')
        
        # 💡 防呆：如果勾了「包含財產標籤」，這些就變成必填
        if has_tag:
            required_fields = [
                'category_no', 'start_seq', 'end_seq', 'summary', 'brand', 
                'useful_life', 'unit', 'qty', 'account_date', 'purchase_date'
            ]
            for field in required_fields:
                if not cleaned_data.get(field):
                    self.add_error(field, '已勾選「包含財產標籤」，此欄位為必填。')
        return cleaned_data

# 使用 StackedInline 讓表單往下排列，比較好填寫
class EquipmentPropertyInline(admin.StackedInline):
    model = EquipmentProperty
    form = EquipmentPropertyForm
    extra = 0  # 預設不顯示空白表單，讓使用者按「新增」才跑出來

class EquipmentAdminForm(forms.ModelForm):
    # ==========================================
    # 💡 1. 補回：將分類設定為「多選核取方塊」
    # ==========================================
    category = forms.MultipleChoiceField(
        choices=Equipment.CATEGORY_CHOICES,
        widget=forms.CheckboxSelectMultiple,  
        label='器材分類',
        required=False
    )

    class Meta:
        model = Equipment
        fields = '__all__'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.category:
            # 💡 容錯處理：讓舊的損壞資料進入編輯介面時，核取方塊依然能正確打勾
            clean_cat = self.instance.category.replace('[', '').replace(']', '').replace("'", "").replace('"', '')
            self.initial['category'] = [c.strip() for c in clean_cat.split(',') if c.strip()]
        
        available_units = get_all_units()
        self.fields['unit'].widget = DatalistWidget(datalist=available_units)
    
    # ==========================================
    # 💡 2. 補回：存檔時，把打勾的陣列用逗號重新接回乾淨的字串
    # ==========================================
    def clean_category(self):
        category_list = self.cleaned_data.get('category')
        return ','.join(category_list) if category_list else ''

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


@admin.action(description="匯出選取的器材為 Excel (含財產標籤)")
def export_equipment_to_excel(modeladmin, request, queryset):
    # --- 1. 建立 HTTP 檔案下載回應 ---
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="equipment_inventory.xlsx"'

    # --- 2. 建立 Excel 活頁簿與標題列 ---
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "器材與財產清冊"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_title_rows = '1:1'
    ws.oddFooter.center.text = "第 &P 頁 / 共 &N 頁"
    ws.oddFooter.center.size = 10
    ws.oddFooter.center.font = "Noto Sans TC"
    ws.page_margins.left = 0.25
    ws.page_margins.right = 0.25
    ws.page_margins.top = 0.75
    ws.page_margins.bottom = 0.75
    ws.page_margins.header = 0.3
    ws.page_margins.footer = 0.3

    # 定義表格的第一行標題
    headers = [
        "器材名稱", "廠牌與型號", "狀態", 
        "分類編號", "起始序號", "結尾序號", 
        "摘要", "廠牌", "耐用年限", 
        "單位", "數量", "入帳日期", "購置日期"
    ]
    ws.append(headers)

    # 美化標題列：粗體與淺灰底色
    base_font = Font(name="Noto Sans TC")
    header_font = Font(name="Noto Sans TC", bold=True)
    header_fill = PatternFill(start_color="E0E0E0", end_color="E0E0E0", fill_type="solid")
    for cell in ws[1]:
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")

    # --- 3. 處理資料與寫入 ---
    # 如果一台機器有多筆清冊紀錄，會分開輸出成多列
    for obj in queryset:
        properties = obj.properties.all()
        if properties.exists():
            for p in properties:
                row = [
                    _safe_excel_text(obj.name),
                    _safe_excel_text(obj.brand_model),
                    _safe_excel_text(obj.status),
                    _safe_excel_text(p.category_no),
                    _safe_excel_text(p.start_seq),
                    _safe_excel_text(p.end_seq),
                    _safe_excel_text(p.summary),
                    _safe_excel_text(p.brand),
                    _safe_excel_text(p.useful_life),
                    _safe_excel_text(p.unit),
                    _safe_excel_text(p.qty),
                    _safe_excel_text(p.account_date),
                    _safe_excel_text(p.purchase_date),
                ]
                ws.append(row)
        else:
            # 若無財產標籤資料，則後面留空
            row = [
                _safe_excel_text(obj.name),
                _safe_excel_text(obj.brand_model),
                _safe_excel_text(obj.status),
                "", "", "", "", "", "", "", "", "", "",
            ]
            ws.append(row)

    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.font = base_font
            cell.alignment = Alignment(vertical="center", wrap_text=True)

    # --- 4. 依儲存格內容自動調整欄寬（避免文字被截斷） ---
    for col_idx in range(1, len(headers) + 1):
        max_w = max(
            _excel_display_width(ws.cell(row=row_idx, column=col_idx).value)
            for row_idx in range(1, ws.max_row + 1)
        )
        col_letter = get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = round(min(max(max_w + 4, 10), 50), 1)

    # 將生成的 Excel 存入 response 中回傳給瀏覽器下載
    wb.save(response)
    return response

@admin.register(Equipment)
class EquipmentAdmin(admin.ModelAdmin):
    form = EquipmentAdminForm  
    list_display = ('name', 'brand_model', 'category', 'status', 'total_quantity', 'unit')
    search_fields = ('name', 'brand_model', 'category')
    list_filter = ('status', 'category')
    
    # 💡 將新的 EquipmentPropertyInline 加入子表單
    inlines = [EquipmentImageInline, EquipmentPropertyInline]
    
    # 💡 刪除原本的「財產標籤資料」區塊
    fieldsets = (
        ('基本資訊', {
            'fields': ('name', 'brand_model', 'category', 'status', 'total_quantity', 'available_qty', 'unit', 'remark')
        }),
    )
    actions = [export_equipment_to_excel]

# ... (最下方的 EventAdmin 保持不變) ...

# 💡 將這段補回檔案的最下方，讓「活動」重新顯示在 Django 後台
@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    # 💡 將 location 加入列表
    list_display = ('event_id', 'name', 'location', 'date', 'manager')
    search_fields = ('event_id', 'name', 'location', 'manager')
    list_filter = ('date',)


@admin.register(SiteSetting)
class SiteSettingAdmin(admin.ModelAdmin):
    list_display = ('__str__', 'event_id_lookup_enabled', 'event_id_lookup_label', 'event_id_lookup_note')
    fieldsets = (
        ('活動編號查詢與提示設定', {
            'fields': (
                'event_id_lookup_enabled',
                'event_id_lookup_label',
                'event_id_lookup_url',
                'event_id_lookup_note',
            ),
            'description': '供社團或器材管理單位設定外部活動編號查詢連結與提示說明；每學期可隨時於此更新網址或切換開放狀態，無需修改程式碼。',
        }),
    )

    def has_add_permission(self, request):
        if SiteSetting.objects.exists():
            return False
        return super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False