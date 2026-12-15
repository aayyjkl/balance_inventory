from datetime import date
from io import BytesIO
import json
import os
import re
import tempfile
import openpyxl
from PIL import Image
from django.conf import settings
from django.contrib import admin as django_admin
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import RequestFactory, TestCase
from django.urls import reverse
from config.settings import get_staticfiles_backend
from .admin import DatalistWidget, SiteSettingAdmin, export_equipment_to_excel
from .models import Equipment, EquipmentImage, EquipmentProperty, Event, EventEquipment, SiteSetting
from .views import _parse_changelog_markdown


class EventManageBatchAndCategoryTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='tester', password='password123')
        self.client.force_login(self.user)

        self.event = Event.objects.create(
            event_id='115B-T001',
            name='測試音樂會',
            location='學生活動中心',
            date=date(2026, 12, 10),
            return_date=date(2026, 12, 11),
            manager='測試員',
        )
        self.url = reverse('event_manage', kwargs={'event_id': self.event.event_id})

        self.eq_light = Equipment.objects.create(
            name='PAR 燈',
            brand_model='LED-64',
            category='燈光,常用',
            status='正常',
            total_quantity=10,
            available_qty=10,
            unit='盞',
        )
        self.eq_audio = Equipment.objects.create(
            name='無線麥克風',
            brand_model='MIPRO ACT-58B',
            category='音響',
            status='正常',
            total_quantity=6,
            available_qty=6,
            unit='支',
        )
        self.eq_other = Equipment.objects.create(
            name='延長線',
            brand_model='10M',
            category='其他',
            status='正常',
            total_quantity=5,
            available_qty=5,
            unit='條',
        )
        self.eq_uncategorized = Equipment.objects.create(
            name='工具箱',
            brand_model='',
            category='',
            status='正常',
            total_quantity=2,
            available_qty=2,
            unit='箱',
        )
        self.eq_repair = Equipment.objects.create(
            name='故障擴大機',
            brand_model='AMP-X',
            category='音響',
            status='維修',
            total_quantity=3,
            available_qty=3,
            unit='台',
        )

    def test_empty_records_table_uses_colspan_8(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<th class="minw-110">分類</th>', html=True)
        self.assertContains(response, 'colspan="8"')

    def test_added_records_display_category_badges_matching_equipment_list(self):
        EventEquipment.objects.create(event=self.event, equipment=self.eq_light, checkout_qty=2)
        EventEquipment.objects.create(event=self.event, equipment=self.eq_audio, checkout_qty=1)
        EventEquipment.objects.create(event=self.event, equipment=self.eq_other, checkout_qty=1)
        EventEquipment.objects.create(event=self.event, equipment=self.eq_uncategorized, checkout_qty=1)

        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<span class="badge bg-warning text-dark">燈光</span>', html=True)
        self.assertContains(response, '<span class="badge bg-success text-white">常用</span>', html=True)
        self.assertContains(response, '<span class="badge bg-info text-dark">音響</span>', html=True)
        self.assertContains(response, '<span class="badge bg-secondary text-white">其他</span>', html=True)
        self.assertContains(response, '<span class="badge bg-secondary text-white">未分類</span>', html=True)

    def test_batch_add_equipment_success_and_accumulate_existing_record(self):
        response = self.client.post(self.url, {
            'action': 'batch_add_equipment',
            'equipment_ids': [str(self.eq_light.id), str(self.eq_audio.id)],
            f'qty_{self.eq_light.id}': '3',
            f'qty_{self.eq_audio.id}': '2',
        })
        self.assertEqual(response.status_code, 302)

        self.eq_light.refresh_from_db()
        self.eq_audio.refresh_from_db()
        self.assertEqual(self.eq_light.available_qty, 7)
        self.assertEqual(self.eq_audio.available_qty, 4)

        rec_light = EventEquipment.objects.get(event=self.event, equipment=self.eq_light)
        rec_audio = EventEquipment.objects.get(event=self.event, equipment=self.eq_audio)
        self.assertEqual(rec_light.checkout_qty, 3)
        self.assertEqual(rec_audio.checkout_qty, 2)

        # 同活動再次加入相同器材應累加 checkout_qty 並扣減剩餘庫存
        response2 = self.client.post(self.url, {
            'action': 'batch_add_equipment',
            'equipment_ids': [str(self.eq_light.id), str(self.eq_other.id)],
            f'qty_{self.eq_light.id}': '2',
            f'qty_{self.eq_other.id}': '4',
        })
        self.assertEqual(response2.status_code, 302)

        self.eq_light.refresh_from_db()
        self.eq_other.refresh_from_db()
        rec_light.refresh_from_db()
        rec_other = EventEquipment.objects.get(event=self.event, equipment=self.eq_other)
        self.assertEqual(rec_light.checkout_qty, 5)
        self.assertEqual(self.eq_light.available_qty, 5)
        self.assertEqual(rec_other.checkout_qty, 4)
        self.assertEqual(self.eq_other.available_qty, 1)

    def test_batch_add_rolls_back_all_when_any_equipment_insufficient_or_in_repair(self):
        # 其中一項足夠 (eq_light=3)，另一項超限 (eq_audio=99) -> 整批應全部拒絕
        response = self.client.post(self.url, {
            'action': 'batch_add_equipment',
            'equipment_ids': [str(self.eq_light.id), str(self.eq_audio.id)],
            f'qty_{self.eq_light.id}': '3',
            f'qty_{self.eq_audio.id}': '99',
        })
        self.assertEqual(response.status_code, 302)

        self.eq_light.refresh_from_db()
        self.eq_audio.refresh_from_db()
        self.assertEqual(self.eq_light.available_qty, 10)
        self.assertEqual(self.eq_audio.available_qty, 6)
        self.assertFalse(EventEquipment.objects.filter(event=self.event).exists())

        msgs = [str(m) for m in get_messages(response.wsgi_request)]
        self.assertTrue(any('庫存不足' in m for m in msgs))

        # 含維修中器材亦應整批拒絕
        response_repair = self.client.post(self.url, {
            'action': 'batch_add_equipment',
            'equipment_ids': [str(self.eq_light.id), str(self.eq_repair.id)],
            f'qty_{self.eq_light.id}': '1',
            f'qty_{self.eq_repair.id}': '1',
        })
        self.assertEqual(response_repair.status_code, 302)
        self.eq_light.refresh_from_db()
        self.eq_repair.refresh_from_db()
        self.assertEqual(self.eq_light.available_qty, 10)
        self.assertEqual(self.eq_repair.available_qty, 3)
        self.assertFalse(EventEquipment.objects.filter(event=self.event).exists())

    def test_batch_add_rejects_empty_and_invalid_inputs(self):
        # 空勾選
        resp_empty = self.client.post(self.url, {'action': 'batch_add_equipment'})
        self.assertEqual(resp_empty.status_code, 302)
        self.assertFalse(EventEquipment.objects.filter(event=self.event).exists())

        # 非數字數量
        resp_nan = self.client.post(self.url, {
            'action': 'batch_add_equipment',
            'equipment_ids': [str(self.eq_light.id)],
            f'qty_{self.eq_light.id}': 'abc',
        })
        self.assertEqual(resp_nan.status_code, 302)

        # 數量 <= 0
        resp_zero = self.client.post(self.url, {
            'action': 'batch_add_equipment',
            'equipment_ids': [str(self.eq_light.id)],
            f'qty_{self.eq_light.id}': '0',
        })
        self.assertEqual(resp_zero.status_code, 302)

        # 非數字 ID
        resp_bad_id = self.client.post(self.url, {
            'action': 'batch_add_equipment',
            'equipment_ids': ['invalid'],
        })
        self.assertEqual(resp_bad_id.status_code, 302)

        self.eq_light.refresh_from_db()
        self.assertEqual(self.eq_light.available_qty, 10)
        self.assertFalse(EventEquipment.objects.filter(event=self.event).exists())

    def test_existing_update_row_and_batch_delete_records_still_work(self):
        # 先批量加入兩筆
        self.client.post(self.url, {
            'action': 'batch_add_equipment',
            'equipment_ids': [str(self.eq_light.id), str(self.eq_audio.id)],
            f'qty_{self.eq_light.id}': '4',
            f'qty_{self.eq_audio.id}': '3',
        })
        rec_light = EventEquipment.objects.get(event=self.event, equipment=self.eq_light)
        rec_audio = EventEquipment.objects.get(event=self.event, equipment=self.eq_audio)

        # 模擬失焦點收返場 (update_row)
        resp_update = self.client.post(self.url, {
            'action': 'update_row',
            'record_id': str(rec_light.id),
            'checkin_qty': '2',
            'remark': '先歸還2盞',
        })
        self.assertEqual(resp_update.status_code, 302)
        rec_light.refresh_from_db()
        self.eq_light.refresh_from_db()
        self.assertEqual(rec_light.checkin_qty, 2)
        self.assertEqual(rec_light.remark, '先歸還2盞')
        self.assertEqual(self.eq_light.available_qty, 8)

        # 模擬批量移除 (batch_delete_records)，應釋放未歸還數量
        resp_del = self.client.post(self.url, {
            'action': 'batch_delete_records',
            'record_ids': [str(rec_light.id), str(rec_audio.id)],
        })
        self.assertEqual(resp_del.status_code, 302)
        self.eq_light.refresh_from_db()
        self.eq_audio.refresh_from_db()
        self.assertEqual(self.eq_light.available_qty, 10)
        self.assertEqual(self.eq_audio.available_qty, 6)
        self.assertFalse(EventEquipment.objects.filter(event=self.event).exists())

    def test_event_manage_preview_position_and_return_reminder(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertIn('⚠️ 提醒：活動使用中之器材須完成返場點收後，才可於其他活動再次新增', html)
        self.assertIn('id="eqPickerWorkspace"', html)
        self.assertIn('id="btnClosePreview"', html)

        workspace_idx = html.index('id="eqPickerWorkspace"')
        preview_idx = html.index('id="equipmentPreview"')
        batch_btn_idx = html.index('id="btnBatchAdd"')
        self.assertLess(workspace_idx, preview_idx)
        self.assertLess(preview_idx, batch_btn_idx)

    def test_export_event_excel_blank_zero_checkin_with_border(self):
        long_event_eq = Equipment.objects.create(
            name='超長測試器材名稱一二三四五六七八九十',
            brand_model='SHURE ULXD4Q Quad-Channel Receiver',
            category='音響',
            status='正常',
            total_quantity=4,
            available_qty=4,
            unit='台',
        )
        EventEquipment.objects.create(
            event=self.event, equipment=long_event_eq, checkout_qty=3, checkin_qty=0,
            remark='活動結束後請優先收回天線與電源線配件包'
        )
        EventEquipment.objects.create(
            event=self.event, equipment=self.eq_audio, checkout_qty=4, checkin_qty=2
        )

        export_url = reverse('export_event_excel', kwargs={'event_id': self.event.event_id})
        response = self.client.get(export_url)
        self.assertEqual(response.status_code, 200)

        wb = openpyxl.load_workbook(BytesIO(response.content))
        ws = wb.active

        # 第 8 列為標題列，第 9、10 列為資料列，D 欄(第4欄)為點收返場
        self.assertIsNone(ws['D9'].value)
        self.assertEqual(ws['D9'].border.bottom.style, 'thin')
        self.assertEqual(ws['D9'].border.left.style, 'thin')
        self.assertEqual(ws['D9'].border.right.style, 'thin')
        self.assertEqual(ws['D9'].border.top.style, 'thin')

        self.assertEqual(ws['D10'].value, 2)
        self.assertEqual(ws['D10'].border.bottom.style, 'thin')

        self.assertEqual(str(ws.page_setup.paperSize), str(ws.PAPERSIZE_A4))
        self.assertEqual(ws.page_setup.orientation, ws.ORIENTATION_LANDSCAPE)
        self.assertTrue(ws.sheet_properties.pageSetUpPr.fitToPage)
        self.assertEqual(ws.page_setup.fitToWidth, 1)
        self.assertEqual(ws.page_setup.fitToHeight, 0)
        self.assertEqual(ws['A1'].font.name, 'Noto Sans TC')
        self.assertEqual(ws['A8'].font.name, 'Noto Sans TC')
        self.assertEqual(ws['A9'].font.name, 'Noto Sans TC')
        self.assertEqual(ws.print_title_rows, '$8:$8')
        self.assertEqual(ws.oddFooter.center.text, '第 &P 頁 / 共 &N 頁')

        # 驗證自動欄寬與 Excel 預設窄邊界
        self.assertGreater(ws.column_dimensions['A'].width, 30)
        self.assertGreater(ws.column_dimensions['B'].width, 35)
        self.assertGreater(ws.column_dimensions['F'].width, 35)
        self.assertAlmostEqual(ws.page_margins.left, 0.25)
        self.assertAlmostEqual(ws.page_margins.right, 0.25)
        self.assertAlmostEqual(ws.page_margins.top, 0.75)
        self.assertAlmostEqual(ws.page_margins.bottom, 0.75)
        self.assertAlmostEqual(ws.page_margins.header, 0.3)
        self.assertAlmostEqual(ws.page_margins.footer, 0.3)

    def test_admin_export_equipment_excel_uses_a4_landscape_fit_to_width(self):
        long_eq = Equipment.objects.create(
            name='數位混音機主控台測試長名稱',
            brand_model='ALLEN&HEATH SQ-5 Digital Mixer',
            category='音響',
            status='正常',
            total_quantity=1,
            available_qty=1,
            unit='台',
        )
        EquipmentProperty.objects.create(
            equipment=long_eq,
            has_property_tag=True,
            category_no='3100801-01',
            start_seq='0001',
            end_seq='0001',
            summary='社團專用數位音控台及附屬電源線材',
            brand='ALLEN&HEATH',
            useful_life='5年',
            unit='台',
            qty='1',
            account_date='113.09.01',
            purchase_date='113.08.25',
        )

        response = export_equipment_to_excel(None, None, Equipment.objects.filter(id=long_eq.id))
        self.assertEqual(response.status_code, 200)

        wb = openpyxl.load_workbook(BytesIO(response.content))
        ws = wb.active

        self.assertEqual(str(ws.page_setup.paperSize), str(ws.PAPERSIZE_A4))
        self.assertEqual(ws.page_setup.orientation, ws.ORIENTATION_LANDSCAPE)
        self.assertTrue(ws.sheet_properties.pageSetUpPr.fitToPage)
        self.assertEqual(ws.page_setup.fitToWidth, 1)
        self.assertEqual(ws.page_setup.fitToHeight, 0)
        self.assertEqual(ws['A1'].font.name, 'Noto Sans TC')
        self.assertEqual(ws['A2'].font.name, 'Noto Sans TC')
        self.assertEqual(ws.print_title_rows, '$1:$1')
        self.assertEqual(ws.oddFooter.center.text, '第 &P 頁 / 共 &N 頁')

        for col_idx in range(1, 14):
            col_letter = openpyxl.utils.get_column_letter(col_idx)
            col_width = ws.column_dimensions[col_letter].width
            self.assertIsNotNone(col_width)
            self.assertGreaterEqual(col_width, 10)

        # 長名稱、廠牌型號與摘要欄寬應依內容自動撐開
        self.assertGreater(ws.column_dimensions['A'].width, 20)
        self.assertGreater(ws.column_dimensions['B'].width, 25)
        self.assertGreater(ws.column_dimensions['G'].width, 25)
        self.assertAlmostEqual(ws.page_margins.left, 0.25)
        self.assertAlmostEqual(ws.page_margins.right, 0.25)
        self.assertAlmostEqual(ws.page_margins.top, 0.75)
        self.assertAlmostEqual(ws.page_margins.bottom, 0.75)
        self.assertAlmostEqual(ws.page_margins.header, 0.3)
        self.assertAlmostEqual(ws.page_margins.footer, 0.3)

    def test_mobile_scroll_hints_rendered_across_pages(self):
        for route_name, kwargs in [
            ('dashboard', None),
            ('equipment_list', None),
            ('event_list', None),
            ('event_manage', {'event_id': self.event.event_id}),
        ]:
            url = reverse(route_name, kwargs=kwargs)
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertContains(resp, 'mobile-scroll-hint')

        eq_resp = self.client.get(reverse('equipment_list'))
        self.assertContains(eq_resp, 'data-scroll-for="eqCatChips"')
        self.assertContains(eq_resp, 'data-scroll-for="eqStatusChips"')

        ev_resp = self.client.get(self.url)
        self.assertContains(ev_resp, 'data-scroll-for="evCatFilterChips"')

    def test_manual_page_renders_updated_sections(self):
        resp = self.client.get(reverse('manual'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '多選批量加入')
        self.assertContains(resp, '左右分割')
        self.assertContains(resp, '左右滑動')
        self.assertContains(resp, 'A4 橫向')

    def test_equipment_list_uses_json_script_and_escapes_xss_payload(self):
        xss_eq = Equipment.objects.create(
            name='</script><script>alert("xss")</script>',
            brand_model='Model"\'\\',
            category='音響',
            status='正常',
            total_quantity=2,
            available_qty=2,
            unit='支"',
            remark='備註<img src=x onerror=alert(1)>',
        )
        resp = self.client.get(reverse('equipment_list'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertNotIn('<script>alert("xss")</script>', html)
        self.assertIn('id="equipment-data"', html)

        match = re.search(
            r'<script id="equipment-data" type="application/json">(.*?)</script>',
            html,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        parsed = json.loads(match.group(1))
        self.assertEqual(parsed[str(xss_eq.id)]['name'], '</script><script>alert("xss")</script>')
        self.assertEqual(parsed[str(xss_eq.id)]['unit'], '支"')

    def test_update_row_ajax_returns_json_response(self):
        self.client.post(self.url, {
            'action': 'batch_add_equipment',
            'equipment_ids': [str(self.eq_light.id)],
            f'qty_{self.eq_light.id}': '3',
        })
        rec = EventEquipment.objects.get(event=self.event, equipment=self.eq_light)
        resp = self.client.post(
            self.url,
            {
                'action': 'update_row',
                'record_id': str(rec.id),
                'checkin_qty': '2',
                'remark': 'AJAX點收',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertTrue(payload['ok'])
        self.assertEqual(payload['record_id'], rec.id)
        self.assertEqual(payload['checkin_qty'], 2)

    def test_excel_exports_neutralize_formula_injection(self):
        formula_eq = Equipment.objects.create(
            name='=CMD|\' /C calc\'!A0',
            brand_model='+1+1',
            category='其他',
            status='正常',
            total_quantity=2,
            available_qty=2,
            unit='個',
        )
        EventEquipment.objects.create(
            event=self.event,
            equipment=formula_eq,
            checkout_qty=1,
            checkin_qty=1,
            remark='@SUM(1,1)',
        )

        event_resp = self.client.get(reverse('export_event_excel', kwargs={'event_id': self.event.event_id}))
        event_ws = openpyxl.load_workbook(BytesIO(event_resp.content)).active
        self.assertEqual(event_ws['A9'].value, "'=CMD|' /C calc'!A0")
        self.assertEqual(event_ws['B9'].value, "'+1+1")
        self.assertEqual(event_ws['F9'].value, "'@SUM(1,1)")
        self.assertNotEqual(event_ws['A9'].data_type, 'f')

        admin_resp = export_equipment_to_excel(None, None, Equipment.objects.filter(id=formula_eq.id))
        admin_ws = openpyxl.load_workbook(BytesIO(admin_resp.content)).active
        self.assertEqual(admin_ws['A2'].value, "'=CMD|' /C calc'!A0")
        self.assertEqual(admin_ws['B2'].value, "'+1+1")
        self.assertNotEqual(admin_ws['A2'].data_type, 'f')


class V112FeatureTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='officer', password='password123')
        self.event = Event.objects.create(
            event_id='115B-P001',
            name='迎新晚會',
            location='演藝廳',
            date=date(2026, 12, 15),
            return_date=date(2026, 12, 16),
            manager='器材長',
        )
        self.eq_light = Equipment.objects.create(
            name='LED PAR',
            brand_model='LP-18',
            category='燈光,常用',
            status='正常',
            total_quantity=8,
            available_qty=5,
            unit='盞',
            remark='附電源線與吊鉤',
        )
        self.record = EventEquipment.objects.create(
            event=self.event,
            equipment=self.eq_light,
            checkout_qty=3,
            checkin_qty=1,
            remark='燈架另附',
        )
        self.event_url = reverse('event_manage', kwargs={'event_id': self.event.event_id})

    def test_unauthenticated_event_manage_renders_readonly_preview_and_modal_data(self):
        resp = self.client.get(self.event_url)
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')

        self.assertIn('id="readonlyPreviewBanner"', html)
        self.assertIn('登入以清點／編輯', html)
        self.assertIn('?next=/events/115B-P001/', html)
        self.assertIn('LED PAR', html)
        self.assertIn('燈光', html)
        self.assertIn('⚠️ 缺 2', html)
        self.assertIn('id="eventEqDetailModal"', html)
        self.assertIn('id="event-record-eq-data"', html)

        self.assertNotIn('id="addEqForm"', html)
        self.assertNotIn('id="btnBatchRemove"', html)
        self.assertNotIn('value="save_event"', html)

        match = re.search(
            r'<script id="event-record-eq-data" type="application/json">(.*?)</script>',
            html,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        parsed = json.loads(match.group(1))
        self.assertEqual(parsed[str(self.eq_light.id)]['name'], 'LED PAR')
        self.assertEqual(parsed[str(self.eq_light.id)]['remark'], '附電源線與吊鉤')

        empty_event = Event.objects.create(
            event_id='115B-EMPTY',
            name='空活動',
            location='社辦',
            date=date(2026, 12, 20),
            return_date=date(2026, 12, 20),
            manager='幹部',
        )
        empty_resp = self.client.get(reverse('event_manage', kwargs={'event_id': empty_event.event_id}))
        self.assertEqual(empty_resp.status_code, 200)
        self.assertContains(empty_resp, 'colspan="6"')

    def test_unauthenticated_event_manage_blocks_all_post_mutations(self):
        for payload in [
            {'action': 'save_event', 'name': '篡改', 'location': '外地', 'date': '2026-12-15', 'return_date': '2026-12-16', 'manager': '陌生人'},
            {'action': 'batch_add_equipment', 'equipment_ids': [str(self.eq_light.id)], f'qty_{self.eq_light.id}': '2'},
            {'action': 'delete_record', 'record_id': str(self.record.id)},
            {'action': 'batch_delete_records', 'record_ids': [str(self.record.id)]},
        ]:
            resp = self.client.post(self.event_url, payload)
            self.assertEqual(resp.status_code, 302)
            self.assertIn('/admin/login/', resp['Location'])

        ajax_resp = self.client.post(
            self.event_url,
            {
                'action': 'update_row',
                'record_id': str(self.record.id),
                'checkin_qty': '3',
                'remark': '未登入偷改',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(ajax_resp.status_code, 403)
        self.assertFalse(ajax_resp.json()['ok'])

        self.event.refresh_from_db()
        self.eq_light.refresh_from_db()
        self.record.refresh_from_db()
        self.assertEqual(self.event.name, '迎新晚會')
        self.assertEqual(self.eq_light.available_qty, 5)
        self.assertEqual(self.record.checkin_qty, 1)
        self.assertEqual(self.record.remark, '燈架另附')

    def test_unauthenticated_event_new_still_requires_login(self):
        resp = self.client.get(reverse('event_new'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/admin/login/', resp['Location'])

    def test_dashboard_and_event_list_toggle_action_label_by_auth_state(self):
        for url in [reverse('dashboard'), reverse('event_list')]:
            anon_resp = self.client.get(url)
            self.assertEqual(anon_resp.status_code, 200)
            self.assertContains(anon_resp, '查看器材')
            self.assertNotContains(anon_resp, '清點/編輯')

        self.client.force_login(self.user)
        for url in [reverse('dashboard'), reverse('event_list')]:
            auth_resp = self.client.get(url)
            self.assertEqual(auth_resp.status_code, 200)
            self.assertContains(auth_resp, '清點/編輯')
            self.assertNotContains(auth_resp, '查看器材')

    def test_changelog_page_renders_versions_from_markdown(self):
        resp = self.client.get(reverse('changelog'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '系統版本更新日誌')
        self.assertContains(resp, 'v1.1.2')
        self.assertContains(resp, '最新版本')
        self.assertContains(resp, 'v1.1.1')
        self.assertContains(resp, 'v1.1.0')
        self.assertContains(resp, 'v1.0.0')

    def test_changelog_markdown_parser_and_template_escape_xss(self):
        xss_md = (
            "系統說明\n\n"
            "## [v9.9.9] - 2026-12-31\n\n"
            "### 新增功能\n"
            "- **<img src=x onerror=alert(1)>**：測試 `<script>alert('xss')</script>` 與 **安全文字**\n"
        )
        parsed = _parse_changelog_markdown(xss_md)
        self.assertEqual(len(parsed['releases']), 1)
        release = parsed['releases'][0]
        self.assertEqual(release['version'], 'v9.9.9')
        self.assertTrue(release['is_latest'])

        from django.template.loader import render_to_string
        rendered = render_to_string('changelog.html', parsed)
        self.assertNotIn('<script>alert', rendered)
        self.assertNotIn('<img src=x', rendered)
        self.assertIn('&lt;script&gt;alert', rendered)
        self.assertIn('&lt;img src=x onerror=alert(1)&gt;', rendered)

    def test_navbar_hamburger_and_changelog_dual_entry_links(self):
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('id="primaryNavTrack"', html)
        self.assertIn('id="navOverflowToggler"', html)
        self.assertIn('id="mainNavbarCollapse"', html)
        self.assertIn('data-nav-item="equipment"', html)
        self.assertIn('data-overflow-item="changelog"', html)
        self.assertIn(f'版本v{settings.APP_VERSION}', html)
        changelog_url = reverse('changelog')
        self.assertGreaterEqual(html.count(f'href="{changelog_url}"'), 2)

        css_text = (settings.BASE_DIR / 'static' / 'css' / 'style.css').read_text(encoding='utf-8')
        self.assertIn('.site-navbar-track .dropdown-menu', css_text)
        self.assertIn('position: absolute !important;', css_text)

    def test_event_manage_split_preview_has_flush_media_and_scrollable_remark(self):
        self.client.force_login(self.user)
        resp = self.client.get(self.event_url)
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('eq-picker-preview-header', html)
        self.assertIn('eq-picker-preview-media', html)
        self.assertIn('eq-picker-preview-remark', html)
        self.assertIn('js-open-event-eq-modal', html)

        workspace_idx = html.index('id="eqPickerWorkspace"')
        preview_idx = html.index('id="equipmentPreview"')
        batch_btn_idx = html.index('id="btnBatchAdd"')
        self.assertLess(workspace_idx, preview_idx)
        self.assertLess(preview_idx, batch_btn_idx)


class V113CacheAndUpdateTests(TestCase):
    def setUp(self):
        self.event = Event.objects.create(
            event_id='115B-C001',
            name='快取測試活動',
            location='社辦',
            date=date(2026, 12, 10),
            return_date=date(2026, 12, 11),
            manager='測試員',
        )

    def test_version_endpoint_returns_app_version_with_no_store(self):
        resp = self.client.get(reverse('app_version'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {'version': settings.APP_VERSION})
        cache_control = resp.get('Cache-Control', '')
        self.assertIn('no-store', cache_control)
        self.assertIn('no-cache', cache_control)

    def test_html_pages_include_no_cache_header_while_excel_export_keeps_own_headers(self):
        for url in [reverse('dashboard'), reverse('equipment_list'), reverse('changelog')]:
            resp = self.client.get(url)
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.get('Cache-Control'), 'no-cache, must-revalidate')

        export_resp = self.client.get(
            reverse('export_event_excel', kwargs={'event_id': self.event.event_id})
        )
        self.assertEqual(export_resp.status_code, 200)
        self.assertNotEqual(export_resp.get('Cache-Control'), 'no-cache, must-revalidate')

    def test_base_template_renders_app_version_meta_and_update_banner(self):
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')
        self.assertIn('id="appUpdateBanner"', html)
        self.assertIn('id="btnAppUpdateReload"', html)
        self.assertIn('id="appVersionMeta"', html)
        self.assertIn(f'data-app-version="{settings.APP_VERSION}"', html)
        self.assertIn(f'data-version-url="{reverse("app_version")}"', html)
        self.assertIn(f'版本v{settings.APP_VERSION}', html)

    def test_production_staticfiles_storage_uses_manifest_backend(self):
        self.assertEqual(
            get_staticfiles_backend(debug=False, is_dev_cli=False),
            'django.contrib.staticfiles.storage.ManifestStaticFilesStorage',
        )
        self.assertEqual(
            get_staticfiles_backend(debug=True, is_dev_cli=False),
            'django.contrib.staticfiles.storage.StaticFilesStorage',
        )
        self.assertEqual(
            get_staticfiles_backend(debug=False, is_dev_cli=True),
            'django.contrib.staticfiles.storage.StaticFilesStorage',
        )

    def _make_test_upload(self, color, filename):
        buf = BytesIO()
        Image.new('RGB', (40, 30), color=color).save(buf, format='PNG')
        return SimpleUploadedFile(filename, buf.getvalue(), content_type='image/png')

    def test_equipment_image_unique_filename_and_versioned_url_busts_media_cache(self):
        eq = Equipment.objects.create(
            name='測試音箱',
            brand_model='M-100',
            category='音響',
            status='正常',
            total_quantity=2,
            available_qty=2,
            unit='顆',
        )
        with tempfile.TemporaryDirectory() as tmp_media_dir:
            with self.settings(MEDIA_ROOT=tmp_media_dir):
                img_obj = EquipmentImage.objects.create(
                    equipment=eq,
                    image=self._make_test_upload((200, 40, 40), 'first.png'),
                )
                first_name = img_obj.image.name
                first_path = img_obj.image.path
                first_url = img_obj.versioned_url
                self.assertRegex(first_name, r'_img_1_[0-9a-f]{8}\.webp$')
                self.assertRegex(first_url, r'\?v=\d+$')
                self.assertTrue(os.path.isfile(first_path))

                # 替換同一筆 EquipmentImage 的照片，必須產生新檔名與新 versioned_url，並清除舊檔
                img_obj.image = self._make_test_upload((40, 90, 200), 'second.png')
                img_obj.save()
                second_name = img_obj.image.name
                second_url = img_obj.versioned_url
                self.assertNotEqual(first_name, second_name)
                self.assertNotEqual(first_url, second_url)
                self.assertRegex(second_url, r'\?v=\d+$')
                self.assertFalse(os.path.isfile(first_path))
                self.assertTrue(os.path.isfile(img_obj.image.path))

                # 前台器材總表亦須輸出帶 ?v= 的圖片網址
                resp = self.client.get(reverse('equipment_list'))
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, second_url)
                img_obj.delete()

    def test_changelog_accordion_collapse_and_github_release_links(self):
        resp = self.client.get(reverse('changelog'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode('utf-8')

        self.assertIn('id="changelogAccordion"', html)
        self.assertNotIn('data-bs-parent="#changelogAccordion"', html)
        self.assertIn('id="changelogCollapse1"', html)
        self.assertIn('class="accordion-collapse collapse show"', html)
        self.assertIn('aria-expanded="true"', html)
        self.assertIn('id="changelogCollapse2"', html)
        self.assertIn('aria-expanded="false"', html)

        for tag in ['Releases-1.1.3', 'Releases-1.1.2', 'Releases-1.1.1', 'Releases-1.1.0', 'Release']:
            self.assertIn(f'https://github.com/aayyjkl/balance_inventory/releases/tag/{tag}', html)
        self.assertIn('rel="noopener noreferrer"', html)

        fallback_parsed = _parse_changelog_markdown("## [v2.0.0] - 2027-01-01\n- 新版功能\n")
        self.assertEqual(fallback_parsed['releases'][0]['tag'], 'Releases-2.0.0')
        self.assertEqual(
            fallback_parsed['releases'][0]['release_url'],
            'https://github.com/aayyjkl/balance_inventory/releases/tag/Releases-2.0.0',
        )


class V120UpgradeAndFeatureTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff_user = User.objects.create_user(
            username='admin_tester',
            password='password123',
            is_staff=True,
            is_superuser=True,
        )
        self.event = Event.objects.create(
            event_id='115B-E001',
            name='校慶演唱會',
            location='演藝廳',
            date=date(2026, 12, 15),
            return_date=date(2026, 12, 16),
            manager='活動長',
        )
        self.other_event = Event.objects.create(
            event_id='115B-E002',
            name='期末成發',
            location='活動中心',
            date=date(2026, 12, 20),
            return_date=date(2026, 12, 21),
            manager='器材長',
        )
        self.eq = Equipment.objects.create(
            name='監聽喇叭',
            brand_model='QSC K12.2',
            category='音響',
            status='正常',
            total_quantity=4,
            available_qty=2,
            unit='顆',
        )
        self.record = EventEquipment.objects.create(
            event=self.event,
            equipment=self.eq,
            checkout_qty=2,
            checkin_qty=1,
            remark='含電源線',
        )
        self.event_url = reverse('event_manage', kwargs={'event_id': self.event.event_id})

    def test_event_manage_allows_renaming_event_id_and_preserves_records(self):
        self.client.force_login(self.staff_user)
        get_resp = self.client.get(self.event_url)
        self.assertEqual(get_resp.status_code, 200)
        html = get_resp.content.decode('utf-8')
        self.assertNotIn('readonly', html.split('id="event_id_input"')[1].split('>')[0])

        post_resp = self.client.post(self.event_url, {
            'action': 'save_event',
            'event_id': '115B-E999',
            'name': '校慶音樂祭',
            'location': '大禮堂',
            'date': '2026-12-15',
            'return_date': '2026-12-17',
            'manager': '副社長',
            'redirect_to': 'stay',
        })
        new_url = reverse('event_manage', kwargs={'event_id': '115B-E999'})
        self.assertRedirects(post_resp, new_url)

        self.event.refresh_from_db()
        self.record.refresh_from_db()
        self.eq.refresh_from_db()
        self.assertEqual(self.event.event_id, '115B-E999')
        self.assertEqual(self.event.name, '校慶音樂祭')
        self.assertEqual(self.record.event_id, self.event.id)
        self.assertEqual(self.record.checkout_qty, 2)
        self.assertEqual(self.record.checkin_qty, 1)
        self.assertEqual(self.eq.available_qty, 2)

        export_resp = self.client.get(reverse('export_event_excel', kwargs={'event_id': '115B-E999'}))
        self.assertEqual(export_resp.status_code, 200)
        ws = openpyxl.load_workbook(BytesIO(export_resp.content)).active
        self.assertEqual(ws['B1'].value, '115B-E999')

    def test_event_id_validation_allows_unchanged_and_blocks_duplicate_or_slash(self):
        self.client.force_login(self.staff_user)

        same_resp = self.client.post(self.event_url, {
            'action': 'save_event',
            'event_id': self.event.event_id,
            'name': '原編號更新',
            'location': '演藝廳',
            'date': '2026-12-15',
            'return_date': '2026-12-16',
            'manager': '活動長',
            'redirect_to': 'stay',
        })
        self.assertRedirects(same_resp, self.event_url)
        self.event.refresh_from_db()
        self.assertEqual(self.event.name, '原編號更新')

        dup_resp = self.client.post(self.event_url, {
            'action': 'save_event',
            'event_id': self.other_event.event_id,
            'name': '嘗試撞號',
            'location': '演藝廳',
            'date': '2026-12-15',
            'return_date': '2026-12-16',
            'manager': '活動長',
        })
        self.assertRedirects(dup_resp, self.event_url)
        self.event.refresh_from_db()
        self.assertEqual(self.event.event_id, '115B-E001')

        slash_edit_resp = self.client.post(self.event_url, {
            'action': 'save_event',
            'event_id': '115B/BAD',
            'name': '含斜線編號',
            'location': '演藝廳',
            'date': '2026-12-15',
            'return_date': '2026-12-16',
            'manager': '活動長',
        })
        self.assertRedirects(slash_edit_resp, self.event_url)
        self.event.refresh_from_db()
        self.assertEqual(self.event.event_id, '115B-E001')

        slash_new_resp = self.client.post(reverse('event_new'), {
            'event_id': '115B/NEW',
            'name': '新建斜線',
            'location': '社辦',
            'date': '2026-12-18',
            'return_date': '2026-12-18',
            'manager': '幹部',
        })
        self.assertEqual(slash_new_resp.status_code, 200)
        self.assertFalse(Event.objects.filter(event_id='115B/NEW').exists())
        msgs = [str(m) for m in get_messages(slash_new_resp.wsgi_request)]
        self.assertTrue(any('斜線' in m for m in msgs))

    def test_site_setting_singleton_and_url_validation(self):
        cfg = SiteSetting.objects.create(
            event_id_lookup_enabled=True,
            event_id_lookup_label='查詢活動編號',
            event_id_lookup_url='https://example.edu.tw/events-roster',
            event_id_lookup_note='請依校方核定編號填寫',
        )
        self.assertEqual(cfg.pk, 1)

        second = SiteSetting(
            event_id_lookup_enabled=False,
            event_id_lookup_url='https://example.edu.tw/other',
        )
        second.save()
        self.assertEqual(SiteSetting.objects.count(), 1)
        self.assertEqual(SiteSetting.get_solo().event_id_lookup_url, 'https://example.edu.tw/other')

        factory = RequestFactory()
        req = factory.get('/admin/')
        req.user = self.staff_user
        site_admin = SiteSettingAdmin(SiteSetting, django_admin.site)
        self.assertFalse(site_admin.has_add_permission(req))
        self.assertFalse(site_admin.has_delete_permission(req, cfg))

        bad_js = SiteSetting(
            event_id_lookup_enabled=True,
            event_id_lookup_url='javascript:alert(1)',
        )
        with self.assertRaises(ValidationError):
            bad_js.clean()

        missing_url = SiteSetting(event_id_lookup_enabled=True, event_id_lookup_url='')
        with self.assertRaises(ValidationError):
            missing_url.clean()

    def test_event_id_lookup_link_and_note_rendering_modes(self):
        # 1. 學期交替尚未開放：關閉連結但顯示公告提示
        SiteSetting.objects.create(
            event_id_lookup_enabled=False,
            event_id_lookup_label='學務處活動編號表',
            event_id_lookup_url='https://example.edu.tw/events-roster',
            event_id_lookup_note='本學期編號表待校方開放檢視後更新',
        )
        anon_resp = self.client.get(self.event_url)
        self.assertEqual(anon_resp.status_code, 200)
        self.assertNotIn('https://example.edu.tw/events-roster', anon_resp.content.decode('utf-8'))
        self.assertContains(anon_resp, '本學期編號表待校方開放檢視後更新')

        # 2. 開放查詢連結後：未登入預覽、登入編輯與建立活動皆顯示安全連結與提示
        cfg = SiteSetting.get_solo()
        cfg.event_id_lookup_enabled = True
        cfg.save()

        anon_enabled = self.client.get(self.event_url)
        anon_html = anon_enabled.content.decode('utf-8')
        self.assertIn('href="https://example.edu.tw/events-roster"', anon_html)
        self.assertIn('學務處活動編號表', anon_html)
        self.assertIn('rel="noopener noreferrer"', anon_html)

        self.client.force_login(self.staff_user)
        for url in [self.event_url, reverse('event_new')]:
            auth_resp = self.client.get(url)
            self.assertEqual(auth_resp.status_code, 200)
            auth_html = auth_resp.content.decode('utf-8')
            self.assertIn('href="https://example.edu.tw/events-roster"', auth_html)
            self.assertIn('學務處活動編號表', auth_html)
            self.assertIn('本學期編號表待校方開放檢視後更新', auth_html)

        # 3. 防禦即使資料庫直接被寫入非 http(s) 協議網址也不得輸出
        SiteSetting.objects.filter(pk=1).update(event_id_lookup_url='javascript:alert(1)')
        xss_resp = self.client.get(self.event_url)
        self.assertNotIn('javascript:alert(1)', xss_resp.content.decode('utf-8'))

    def test_version_watcher_mode1_and_scroll_hint_right_end_assets(self):
        self.client.force_login(self.staff_user)
        ajax_resp = self.client.post(
            self.event_url,
            {
                'action': 'update_row',
                'record_id': str(self.record.id),
                'checkin_qty': '2',
                'remark': '全部歸還',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(ajax_resp.status_code, 200)
        self.assertEqual(ajax_resp.json()['version'], settings.APP_VERSION)

        main_js = (settings.BASE_DIR / 'static' / 'js' / 'main.js').read_text(encoding='utf-8')
        self.assertIn('balance_version_last_check_ts', main_js)
        self.assertIn('12 * 60 * 60 * 1000', main_js)
        self.assertIn('notifyServerAppVersion', main_js)
        self.assertIn('is-at-end', main_js)

        style_css = (settings.BASE_DIR / 'static' / 'css' / 'style.css').read_text(encoding='utf-8')
        self.assertIn('.mobile-scroll-hint.is-at-end', style_css)
        self.assertIn('scrollHintNudge', style_css)

    def test_admin_templates_include_favicon_custom_assets_and_wider_datalist(self):
        login_resp = self.client.get('/admin/login/')
        self.assertEqual(login_resp.status_code, 200)
        login_html = login_resp.content.decode('utf-8')
        self.assertIn('favicon.ico', login_html)
        self.assertIn('admin_custom.css', login_html)
        self.assertIn('admin_custom.js', login_html)
        self.assertIn('Balance 器材管理後台', login_html)

        self.client.force_login(self.staff_user)
        add_eq_resp = self.client.get('/admin/inventory/equipment/add/')
        self.assertEqual(add_eq_resp.status_code, 200)
        add_eq_html = add_eq_resp.content.decode('utf-8')
        self.assertIn('favicon.ico', add_eq_html)
        self.assertIn('admin_custom.css', add_eq_html)
        self.assertIn('admin_custom.js', add_eq_html)

        widget_html = DatalistWidget(datalist=['台', '支']).render('unit', '台')
        self.assertIn('width: 90px;', widget_html)
        self.assertNotIn('width: 35px;', widget_html)

        admin_css = (settings.BASE_DIR / 'static' / 'css' / 'admin_custom.css').read_text(encoding='utf-8')
        self.assertIn(':where(:not(', admin_css)
        self.assertIn('#ff6b6b', admin_css)
        self.assertIn('.form-row ul.errorlist ~', admin_css)
        self.assertIn('.errors select', admin_css)
        self.assertIn('.errors textarea', admin_css)
        self.assertIn('.login #site-name', admin_css)

        style_css = (settings.BASE_DIR / 'static' / 'css' / 'style.css').read_text(encoding='utf-8')
        self.assertIn('orientation: landscape', style_css)
        self.assertIn('.equipment-topbar-actions', style_css)
        self.assertIn('flex-wrap: wrap', style_css)
