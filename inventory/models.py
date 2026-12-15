import os
import re  # 💡 新增這行：匯入正則表達式模組
import uuid
from urllib.parse import urlparse
from django.core.exceptions import ValidationError
from django.db.models.signals import post_delete, pre_save
from django.dispatch import receiver
from django.db import models
from io import BytesIO
from PIL import Image, ImageOps  # 💡 補上 ImageOps
from django.core.files.base import ContentFile

class Equipment(models.Model):
    CATEGORY_CHOICES = [
        ('燈光', '燈光'), ('音響', '音響'), ('常用', '常用'), ('其他', '其他'),
    ]

    STATUS_CHOICES = [
        ('正常', '正常'), ('維修', '維修'), ('退休', '退休'),
    ]

    name = models.CharField('器材名稱(統稱)', max_length=100, help_text='例如：新年快樂、恭喜發財、喀哩喀哩')
    
    # 💡 修改這裡：加入 blank=True 讓此欄位不再強制必填，並調整了說明文字
    brand_model = models.CharField('廠牌與型號', max_length=100, default='', blank=True, help_text='例如：ALLEN&HEATH Qu-16、SHURE SM58（若無可留白）')
    
    category = models.CharField('器材分類', max_length=100, default='')
    status = models.CharField('器材狀態', max_length=10, choices=STATUS_CHOICES, default='正常')
    remark = models.TextField('備註', blank=True, null=True)
    
    total_quantity = models.PositiveIntegerField('總數量', default=0)
    available_qty = models.PositiveIntegerField('在庫可用數量', default=0)
    
    # 💡 2. 移除 unit 欄位的 choices=UNIT_CHOICES，讓它變成自由文字欄位
    unit = models.CharField('單位', max_length=10, help_text='例如：個、組、台、支、捆、盒等，可在清單選擇或自行輸入')
    
    # 💡 3. 財產標籤資料
    def __str__(self):
        return f"[{self.category}] {self.name} - {self.brand_model}"
    
    @property
    def category_list(self):
        if self.category:
            # ==========================================
            # 💡 容錯處理：把資料庫裡存錯的 [ ] ' " 符號全部清空
            # ==========================================
            clean_cat = re.sub(r'[\[\]\'"]', '', self.category)
            return [c.strip() for c in clean_cat.split(',') if c.strip()]
        return []

# ... (EquipmentImage 類別保持不變) ...

class EquipmentImage(models.Model):
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='images', verbose_name='所屬器材')
    image = models.ImageField('照片', upload_to='equipment_photos/')
    order = models.PositiveIntegerField('顯示順序', default=0, help_text='數字越小越優先，第一順位將作為封面圖')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['order', 'created_at']
        verbose_name = '器材照片'
        verbose_name_plural = '器材照片'

    @property
    def versioned_url(self):
        """附加檔案最後修改時間參數作為防快取網址，兼顧既有與新上傳照片。"""
        if not self.image:
            return ''
        url = self.image.url
        try:
            mtime = int(os.path.getmtime(self.image.path))
            return f'{url}?v={mtime}'
        except (OSError, ValueError, NotImplementedError):
            return url

    def save(self, *args, **kwargs):
        # 1. 判斷是否為「新上傳」或「變更」的圖片，避免編輯其它欄位時重複壓縮浪費效能
        is_new_image = False
        if not self.pk:
            is_new_image = True
        else:
            try:
                old_instance = EquipmentImage.objects.get(pk=self.pk)
                self._old_image = old_instance.image
                if old_instance.image != self.image:
                    is_new_image = True
            except EquipmentImage.DoesNotExist:
                is_new_image = True

        # 2. 如果有新圖片，開始進行壓縮與改名
        if is_new_image and self.image:
            img = Image.open(self.image)
            
            # ==========================================
            # 💡 修正：讀取並套用 EXIF 旋轉資訊，防止手機照片變橫
            # ==========================================
            img = ImageOps.exif_transpose(img)
            
            # 轉換模式以確保相容性 (WEBP 支援 RGBA，將其它特殊模式轉正)
            if img.mode not in ('RGB', 'RGBA'):
                img = img.convert('RGBA')

            # 限制最大長寬為 1200 (thumbnail 會保持原始長寬比，等比縮小)
            img.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
            
            # 3. 準備新檔名: 器材名稱_廠牌與型號_img_數字.webp
            # 清理名稱中可能造成路徑錯誤或網址亂碼的特殊符號
            # ==========================================
            # 💡 修正：使用正則表達式，過濾掉所有系統違法字元與空白
            # ==========================================
            safe_name = re.sub(r'[\\/*?:"<>|\s]', '_', self.equipment.name)
            safe_brand = re.sub(r'[\\/*?:"<>|\s]', '_', self.equipment.brand_model)
            
            # 決定流水號數字：若為新圖則取「目前這台器材的圖片總數 + 1」，舊圖換新則用 pk
            if not self.pk:
                num = EquipmentImage.objects.filter(equipment=self.equipment).count() + 1
            else:
                num = self.pk
            
            unique_token = uuid.uuid4().hex[:8]
            new_filename = f"{safe_name}_{safe_brand}_img_{num}_{unique_token}.webp"
            
            # 4. 寫入記憶體，格式轉為 WEBP，壓縮品質 85
            output = BytesIO()
            img.save(output, format='WEBP', quality=85)
            output.seek(0)
            
            # 5. 替換掉原本的 image 內容，讓 Django 存入這個新檔案
            self.image = ContentFile(output.read(), name=new_filename)

        # 執行原本的存檔動作
        super().save(*args, **kwargs)

# ==========================================
# 💡 新增：獨立的財產清冊資料表 (一對多關聯)
# ==========================================
class EquipmentProperty(models.Model):
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE, related_name='properties', verbose_name='所屬器材')
    
    has_property_tag = models.BooleanField('包含財產標籤', default=False, help_text='此項目若具有財產標籤，一定要勾選，然後下方財產資料皆為必填項')
    category_no = models.CharField('分類編號', max_length=50, blank=True, null=True)
    start_seq = models.CharField('(起始)序號', max_length=50, blank=True, null=True)
    end_seq = models.CharField('(結尾)序號', max_length=50, blank=True, null=True)
    summary = models.CharField('摘要', max_length=255, blank=True, null=True)
    brand = models.CharField('廠牌', max_length=100, blank=True, null=True)
    useful_life = models.CharField('耐用年限', max_length=50, blank=True, null=True)
    unit = models.CharField('財產單位', max_length=50, help_text='例如：個、組、台、支、捆、盒等，可在清單選擇或自行輸入', blank=True, null=True)
    qty = models.CharField('財產數量', max_length=50, blank=True, null=True)
    account_date = models.CharField('入帳日期', max_length=100, blank=True, null=True, help_text='預設不會顯示於前台，「購置日期」為空白時才會顯示')
    purchase_date = models.CharField('購置日期', max_length=100, blank=True, null=True, help_text='當此欄位為空白時，將不會顯示於前台')

    class Meta:
        verbose_name = '社團財務管理清冊資料'
        verbose_name_plural = '社團財務管理清冊資料'

    def __str__(self):
        return f"{self.equipment.name} - 清冊紀錄"

# ... (下方的 Event 類別等保持不變) ...

class Event(models.Model):
    event_id = models.CharField('活動編號', max_length=50, unique=True)
    name = models.CharField('活動名稱', max_length=255, default='未命名活動')
    location = models.CharField('活動地點', max_length=255, default='未指定')  # 💡 新增活動地點
    date = models.DateField('出場日期')
    return_date = models.DateField('預計返場日期', null=True, blank=True)
    manager = models.CharField('填表人', max_length=50)

    def __str__(self):
        return f"[{self.event_id}] {self.name}"

class EventEquipment(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    equipment = models.ForeignKey(Equipment, on_delete=models.CASCADE)
    checkout_qty = models.PositiveIntegerField('出場數量', default=1)
    checkin_qty = models.PositiveIntegerField('返場數量', default=0)
    remark = models.CharField('備註', max_length=255, blank=True, null=True)

    @property
    def is_returned(self):
        return self.checkin_qty >= self.checkout_qty
        
    class Meta:
        unique_together = ('event', 'equipment')


class SiteSetting(models.Model):
    """全站單例系統參數設定（固定 pk=1），供各社團或管理單位免改程式碼維護外部查詢連結。"""
    event_id_lookup_enabled = models.BooleanField(
        '開放活動編號查詢連結',
        default=False,
        help_text='勾選並填妥下方查詢網址後，將於活動建立、編輯與預覽頁面的「活動編號」旁顯示查詢超連結；學期初等待校方開放檢視前可先取消勾選。',
    )
    event_id_lookup_label = models.CharField(
        '查詢連結顯示文字',
        max_length=50,
        default='查詢活動編號',
        blank=True,
        help_text='留白時預設顯示「查詢活動編號」，各社團或單位可依需求自訂名稱。',
    )
    event_id_lookup_url = models.URLField(
        '活動編號查詢網址',
        max_length=500,
        blank=True,
        default='',
        help_text='請輸入以 http:// 或 https:// 開頭的完整網址。',
    )
    event_id_lookup_note = models.CharField(
        '活動編號填寫提示／公告',
        max_length=150,
        blank=True,
        default='',
        help_text='選填；可填寫編號格式提醒，或於學期交替等待校方開放期間填寫公告說明。',
    )

    class Meta:
        verbose_name = '系統參數設定'
        verbose_name_plural = '系統參數設定'

    def __str__(self):
        return '系統參數設定'

    def clean(self):
        super().clean()
        self.event_id_lookup_label = (self.event_id_lookup_label or '').strip()
        self.event_id_lookup_url = (self.event_id_lookup_url or '').strip()
        self.event_id_lookup_note = (self.event_id_lookup_note or '').strip()

        if self.event_id_lookup_url:
            parsed = urlparse(self.event_id_lookup_url)
            if parsed.scheme.lower() not in ('http', 'https') or not parsed.netloc:
                raise ValidationError({'event_id_lookup_url': '查詢網址必須以 http:// 或 https:// 開頭。'})

        if self.event_id_lookup_enabled and not self.event_id_lookup_url:
            raise ValidationError({'event_id_lookup_url': '已勾選「開放活動編號查詢連結」，請填寫有效的查詢網址。'})

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get_solo(cls):
        """取得系統參數單例；若資料表尚未建立資料則回傳未啟用的記憶體預設實例。"""
        obj = cls.objects.filter(pk=1).first()
        return obj if obj is not None else cls(pk=1)
# ==========================================
# 💡 自動刪除硬碟實體照片的 Signal 攔截器 (已移除原先 photo 的攔截器)
# ==========================================

@receiver(post_delete, sender=EquipmentImage)
def auto_delete_file_on_delete_image(sender, instance, **kwargs):
    if instance.image and os.path.isfile(instance.image.path):
        os.remove(instance.image.path)

@receiver(pre_save, sender=EquipmentImage)
def auto_delete_file_on_change_image(sender, instance, **kwargs):
    if not instance.pk:
        return
    
    old_file = getattr(instance, '_old_image', None)
    if not old_file:
        try:
            old_file = EquipmentImage.objects.get(pk=instance.pk).image
        except EquipmentImage.DoesNotExist:
            return
            
    if old_file and old_file != instance.image and os.path.isfile(old_file.path):
        os.remove(old_file.path)