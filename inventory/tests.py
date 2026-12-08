from datetime import date
from io import BytesIO
import openpyxl
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse
from .admin import export_equipment_to_excel
from .models import Equipment, Event, EventEquipment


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
        EventEquipment.objects.create(
            event=self.event, equipment=self.eq_light, checkout_qty=3, checkin_qty=0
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
        self.assertEqual(ws.page_setup.orientation, ws.ORIENTATION_PORTRAIT)
        self.assertTrue(ws.sheet_properties.pageSetUpPr.fitToPage)
        self.assertEqual(ws.page_setup.fitToWidth, 1)
        self.assertEqual(ws.page_setup.fitToHeight, 0)
        self.assertEqual(ws['A1'].font.name, 'Noto Sans TC')
        self.assertEqual(ws['A8'].font.name, 'Noto Sans TC')
        self.assertEqual(ws['A9'].font.name, 'Noto Sans TC')

    def test_admin_export_equipment_excel_uses_a4_landscape_fit_to_width(self):
        response = export_equipment_to_excel(None, None, Equipment.objects.filter(id=self.eq_light.id))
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
        EventEquipment.objects.create(
            event=self.event, equipment=self.eq_light, checkout_qty=3, checkin_qty=0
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
        self.assertEqual(ws.page_setup.orientation, ws.ORIENTATION_PORTRAIT)
        self.assertTrue(ws.sheet_properties.pageSetUpPr.fitToPage)
        self.assertEqual(ws.page_setup.fitToWidth, 1)
        self.assertEqual(ws.page_setup.fitToHeight, 0)
        self.assertEqual(ws['A1'].font.name, 'Noto Sans TC')
        self.assertEqual(ws['A8'].font.name, 'Noto Sans TC')
        self.assertEqual(ws['A9'].font.name, 'Noto Sans TC')

    def test_admin_export_equipment_excel_uses_a4_landscape_fit_to_width(self):
        response = export_equipment_to_excel(None, None, Equipment.objects.filter(id=self.eq_light.id))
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
