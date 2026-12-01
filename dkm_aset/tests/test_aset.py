# -*- coding: utf-8 -*-
from datetime import date

from odoo import fields
from unittest.mock import patch

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import Form, TransactionCase, tagged

from odoo.addons.dkm_approval_whatsapp.models import fonnte
from odoo.addons.dkm_approval_whatsapp.models.approval_token import PARAM_ENABLED, PARAM_TOKEN


@tagged('post_install', '-at_install')
class TestAsetPerawatan(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({
            'name': "Masjid Aset", 'country_id': cls.env.ref('base.id').id,
            'currency_id': cls.env.ref('base.IDR').id,
        })
        cls.env.user.company_ids |= cls.company
        cls.env['account.chart.template'].try_loading('id', cls.company, install_demo=False)
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=cls.company.ids))
        cls.env.company = cls.company
        Param = cls.env['ir.config_parameter'].sudo()
        Param.set_bool(PARAM_ENABLED, True)
        Param.set_str(PARAM_TOKEN, 'test-token')
        cls.marbot = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': "Marbot Uji", 'login': 'marbot_uji', 'dkm_whatsapp': '0812-1111-2222',
            'company_ids': [(6, 0, cls.company.ids)], 'company_id': cls.company.id,
            'group_ids': [(6, 0, cls.env.ref('dkm_aset.group_asset_manager').ids)],
        })
        # Like Iqbal and the division heads: full accounting user, not an
        # asset manager.
        cls.accountant = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': "Bendahara Uji", 'login': 'bdh_uji',
            'company_ids': [(6, 0, cls.company.ids)], 'company_id': cls.company.id,
            'group_ids': [(6, 0, cls.env.ref('account.group_account_user').ids)],
        })
        cls.division = cls.env['dkm.division'].create({
            'name': "Rumah Tangga Uji", 'head_id': cls.marbot.id})
        cls.category = cls.env['account.asset.category'].search([
            ('name', '=', "Peralatan Elektronik"), ('company_id', '=', cls.company.id)])
        form = Form(cls.env['account.asset.asset'])
        form.name = "AC Ruang Utama"
        form.code = "AC-01"
        form.category_id = cls.category
        form.value = 8000000.0
        cls.asset = form.save()
        cls.plan = cls.env['dkm.asset.maintenance'].create({
            'name': "Servis AC", 'asset_id': cls.asset.id, 'division_id': cls.division.id,
            'user_id': cls.marbot.id,
            'interval_number': 3, 'interval_type': 'month', 'last_date': '2026-09-15',
            'remind_days': 7,
        })

    def _run_cron(self, day):
        sent = []
        with patch.object(fonnte, 'send_message',
                          side_effect=lambda token, target, msg: sent.append((target, msg))
                          or (True, '1')):
            self.env['dkm.asset.maintenance']._cron_send_reminders(today=day)
        return sent

    def _todos(self):
        todo = self.env.ref('mail.mail_activity_data_todo')
        return self.plan.activity_ids.filtered(lambda a: a.activity_type_id == todo)

    def test_schedule_from_last_date(self):
        plan = self.plan
        self.assertEqual(plan.next_date, date(2026, 12, 15))
        plan.write({'interval_number': 12, 'interval_type': 'week'})
        self.assertEqual(plan.next_date, date(2026, 12, 8))
        self.assertEqual(plan.with_context(dkm_today=date(2026, 12, 1)).status, 'soon')
        self.assertEqual(plan.with_context(dkm_today=date(2026, 12, 9)).status, 'overdue')
        self.assertEqual(self.asset.dkm_maintenance_count, 1)
        self.assertEqual(self.asset.dkm_next_maintenance_date, date(2026, 12, 8))
        with Form(self.env['dkm.asset.maintenance']) as form:       # no last date yet
            form.name = "Kuras Toren"
            form.asset_id = self.asset
            self.assertTrue(form.next_date)

    def test_reminder_schedule(self):
        self.assertEqual(self._run_cron(date(2026, 12, 7)), [])     # H-8: too early

        sent = self._run_cron(date(2026, 12, 8))                    # H-7
        self.assertEqual(len(sent), 1)
        target, message = sent[0]
        self.assertEqual(target, '6281211112222')
        for text in ("Marbot Uji", "AC Ruang Utama (AC-01)", "Servis AC",
                     "15/12/2026 (7 hari lagi)", "15/09/2026", "/mail/view?model="):
            self.assertIn(text, message)
        self.assertEqual(len(self._todos()), 1)
        self.assertEqual(self._todos().user_id, self.marbot)
        self.assertEqual(self._todos().date_deadline, date(2026, 12, 15))

        self.assertEqual(self._run_cron(date(2026, 12, 9)), [])     # once per cycle
        sent = self._run_cron(date(2026, 12, 15))                   # due day
        self.assertIn("(hari ini)", sent[0][1])
        self.assertEqual(self._run_cron(date(2026, 12, 20)), [])
        sent = self._run_cron(date(2026, 12, 22))                   # overdue, weekly
        self.assertIn("(terlambat 7 hari)", sent[0][1])
        self.assertEqual(len(self._todos()), 1)
        self.assertIn("dikirim ke WhatsApp Marbot Uji",
                      self.plan.message_ids[0].body)

    def test_record_done_moves_schedule(self):
        self._run_cron(date(2026, 12, 8))
        self.assertTrue(self._todos())
        vendor = self.env['res.partner'].create({'name': "Teknisi AC Uji"})
        log = self.env['dkm.asset.maintenance.log'].create({
            'maintenance_id': self.plan.id, 'date': '2026-11-30', 'partner_id': vendor.id,
            'cost': 350000.0, 'description': "Cuci dan isi freon"})
        self.assertEqual(log.asset_id, self.asset)
        self.assertEqual(self.plan.last_date, date(2026, 11, 30))
        self.assertEqual(self.plan.next_date, date(2027, 2, 28))
        self.assertFalse(self._todos())                             # To-Do closed
        self.assertEqual(self._run_cron(date(2026, 12, 15)), [])    # next cycle not due

        # A backdated entry does not move the schedule back.
        self.env['dkm.asset.maintenance.log'].create({
            'maintenance_id': self.plan.id, 'date': '2026-06-01'})
        self.assertEqual(self.plan.last_date, date(2026, 11, 30))
        log.unlink()                                                # wrong entry removed
        self.assertEqual(self.plan.last_date, date(2026, 6, 1))
        with self.assertRaises(ValidationError):
            self.env['dkm.asset.maintenance.log'].create({
                'maintenance_id': self.plan.id, 'date': '2099-01-01'})

    def test_reminder_without_whatsapp(self):
        self.env['ir.config_parameter'].sudo().set_bool(PARAM_ENABLED, False)
        self.assertEqual(self._run_cron(date(2026, 12, 8)), [])
        self.assertEqual(len(self._todos()), 1)                     # Odoo To-Do still made
        self.assertIn("tidak terkirim", self.plan.message_ids[0].body)
        self.assertEqual(self.plan.reminder_for, date(2026, 12, 15))

    def test_closed_asset_not_reminded(self):
        self.asset.state = 'close'
        self.assertEqual(self._run_cron(date(2026, 12, 15)), [])

    def test_asset_categories_without_depreciation(self):
        Category = self.env['account.asset.category']
        categories = Category.search([('company_id', '=', self.company.id)])
        self.assertEqual(sorted(categories.mapped('name')),
                         ["Bangunan", "Kendaraan", "Peralatan Elektronik",
                          "Perlengkapan & Mebel", "Tanah"])
        self.assertTrue(all(categories.mapped('dkm_no_depreciation')))
        self.assertEqual(self.category.account_asset_id.code, '12210420')
        self.env['dkm.masjid.setup']._setup_asset_categories()       # idempotent
        self.assertEqual(Category.search_count([('company_id', '=', self.company.id)]), 5)

        self.assertTrue(self.asset.dkm_no_depreciation)
        self.asset.validate()
        self.assertEqual(self.asset.state, 'open')
        self.assertFalse(self.asset.depreciation_line_ids)
        self.assertEqual(self.asset.value_residual, 8000000.0)

    def test_bill_creates_asset(self):
        # The treasurer reads assets but does not record them by hand ...
        treasurer = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': "Bendahara Aset", 'login': 'bdh_aset',
            'company_ids': [(6, 0, self.company.ids)], 'company_id': self.company.id,
            'group_ids': [(6, 0, self.env.ref('account.group_account_user').ids)],
        })
        self.assertTrue(self.asset.with_user(treasurer).name)
        with self.assertRaises(AccessError):
            self.env['account.asset.asset'].with_user(treasurer).create({
                'name': "Lemari", 'category_id': self.category.id, 'value': 1.0})
        # ... while the bills they post still make their assets.
        vendor = self.env['res.partner'].create({'name': "Toko Elektronik Uji"})
        form = Form(self.env['account.move'].with_user(treasurer)
                    .with_context(default_move_type='in_invoice'))
        form.partner_id = vendor
        form.invoice_date = fields.Date.today()
        form.dkm_division_id = self.division
        with form.invoice_line_ids.new() as line:
            line.name = "Sound System Masjid"
            line.price_unit = 12000000.0
            line.asset_category_id = self.category
        bill = form.save()
        self.assertEqual(bill.invoice_line_ids.account_id.code, '12210420')
        bill.action_post()
        bill = bill.sudo()
        asset = self.env['account.asset.asset'].search([('invoice_id', '=', bill.id)])
        self.assertEqual(asset.name, "Sound System Masjid")
        self.assertEqual(asset.category_id, self.category)
        self.assertEqual(asset.state, 'open')
        self.assertTrue(asset.dkm_no_depreciation)
        self.assertFalse(asset.depreciation_line_ids)
        self.assertEqual(asset.value_residual, 12000000.0)

    def test_asset_manager_rights(self):
        bale = self.marbot
        Menu = self.env['ir.ui.menu'].with_user(bale)
        visible = Menu._visible_menu_ids()
        self.assertIn(self.env.ref('dkm_aset.menu_dkm_asset_root').id, visible)
        self.assertNotIn(self.env.ref('account.menu_finance').id, visible)

        # The asset form without accounting fields still makes a full asset.
        mebel = self.env['account.asset.category'].search([
            ('name', '=', "Perlengkapan & Mebel"), ('company_id', '=', self.company.id)])
        form = Form(self.env['account.asset.asset'].with_user(bale))
        form.name = "Karpet Ruang Utama"
        form.category_id = mebel.with_user(bale)
        form.value = 15000000.0
        self.assertNotIn('account_asset_id', form._view['fields'])
        asset = form.save()
        asset.validate()
        asset = asset.sudo()
        self.assertEqual(asset.account_asset_id.code, '12210500')
        self.assertEqual(asset.journal_id, mebel.journal_id)
        self.assertEqual(asset.state, 'open')

        with Form(self.env['dkm.asset.maintenance'].with_user(bale)) as plan_form:
            plan_form.name = "Vakum Karpet"
            plan_form.asset_id = asset.with_user(bale)
            plan_form.interval_type = 'week'
        plan = plan_form.record
        self.assertEqual(plan.user_id, bale)                       # creator by default
        with Form(self.env['dkm.asset.maintenance.log'].with_user(bale)
                  .with_context(default_maintenance_id=plan.id)) as log_form:
            log_form.date = date(2026, 11, 30)
            log_form.partner_id = self.env['res.partner'].with_user(bale).create(
                {'name': "Teknisi Karpet"})                        # new technician
            log_form.cost = 150000.0
        self.assertEqual(plan.last_date, date(2026, 11, 30))
        log_form.record.with_user(bale).unlink()

        # Only asset managers receive the reminders.
        with self.assertRaises(ValidationError):
            plan.user_id = self.accountant

    def test_other_users_only_read(self):
        """Iqbal and the division heads (accounting users) and plain users:
        read assets, schedules and records; no create, edit or delete."""
        plain = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': "Pengguna Biasa", 'login': 'biasa_uji',
            'company_ids': [(6, 0, self.company.ids)], 'company_id': self.company.id,
            'group_ids': [(6, 0, self.env.ref('base.group_user').ids)],
        })
        log = self.env['dkm.asset.maintenance.log'].create({
            'maintenance_id': self.plan.id, 'date': '2026-11-01'})
        models_ = {
            'account.asset.asset': self.asset,
            'dkm.asset.maintenance': self.plan,
            'dkm.asset.maintenance.log': log,
            'account.asset.category': self.category,
        }
        for user in (self.accountant, plain):
            for model, record in models_.items():
                if user == plain and model.startswith('account.asset'):
                    with self.assertRaises(AccessError, msg=model):
                        record.with_user(user).read(['name'])
                    continue
                with self.subTest(user=user.login, model=model):
                    record.with_user(user).read(['display_name'])
                    Model = self.env[model].with_user(user)
                    for operation in ('create', 'write', 'unlink'):
                        self.assertFalse(Model.has_access(operation), operation)
        with self.assertRaises(AccessError):
            self.env['dkm.asset.maintenance.log'].with_user(self.accountant).create({
                'maintenance_id': self.plan.id, 'date': '2026-11-30'})
        with self.assertRaises(AccessError):
            self.env['account.asset.asset'].with_user(self.accountant).create({
                'name': "Lemari", 'category_id': self.category.id, 'value': 1.0})

    def _arch(self, user, model, view_type):
        from lxml import etree
        views = self.env[model].with_user(user).get_views([(False, view_type)])
        return etree.fromstring(views['views'][view_type]['arch'])

    def test_buttons_per_role(self):
        bale, accountant = self.marbot, self.accountant
        for model in ('account.asset.asset', 'dkm.asset.maintenance',
                      'dkm.asset.maintenance.log'):
            for view_type in ('list', 'form'):
                arch = self._arch(accountant, model, view_type)
                self.assertIn(arch.get('create'), ('0', 'false', 'False'), (model, view_type))
                self.assertNotEqual(self._arch(bale, model, view_type).get('create'), '0')

        def buttons(user, model):
            return {b.get('name') for b in self._arch(user, model, 'form').xpath('//header/button')}
        self.assertFalse(buttons(accountant, 'dkm.asset.maintenance'))
        self.assertEqual(buttons(bale, 'dkm.asset.maintenance'),
                         {'action_record_done', 'action_send_reminder_now'})
        self.assertFalse(buttons(accountant, 'account.asset.asset'))
        self.assertEqual(buttons(bale, 'account.asset.asset'), {'validate', 'set_to_draft'})
        self.assertIn('set_to_close', buttons(self.env.user, 'account.asset.asset'))

        # Bale sees, but does not switch, "Tanpa Penyusutan"; no bill link.
        field = self._arch(bale, 'account.asset.asset', 'form').xpath(
            "//field[@name='dkm_no_depreciation']")
        self.assertEqual([f.get('readonly') for f in field], ['1'])
        self.assertFalse(self._arch(bale, 'dkm.asset.maintenance.log', 'form').xpath(
            "//field[@name='bill_id']"))

    def test_defaults_and_indonesian_labels(self):
        form = Form(self.env['account.asset.asset'])
        self.assertTrue(form.dkm_no_depreciation)                   # before a category
        self.assertTrue(self.env['account.asset.category'].new({}).dkm_no_depreciation)

        Asset = self.env['account.asset.asset'].with_context(lang='id_ID')
        fields_ = Asset.fields_get(['name', 'category_id', 'value', 'salvage_value',
                                    'account_asset_id', 'state'], ['string', 'selection'])
        self.assertEqual(fields_['name']['string'], "Nama Aset")
        self.assertEqual(fields_['category_id']['string'], "Kategori Aset")
        self.assertEqual(fields_['salvage_value']['string'], "Nilai Residu")
        self.assertEqual(fields_['account_asset_id']['string'], "Akun Aset")
        self.assertEqual(dict(fields_['state']['selection'])['open'], "Berjalan")

        from lxml import etree
        arch = etree.fromstring(Asset.get_views([(False, 'form')])['views']['form']['arch'])
        self.assertEqual(arch.xpath("//header/button[@name='validate']")[0].get('string'), "Konfirmasi")
        self.assertEqual(arch.xpath("//notebook/page[1]")[0].get('string'), "Akuntansi")
        self.assertIn("bulan", etree.tostring(arch, encoding='unicode'))
        self.assertNotIn("months", etree.tostring(arch, encoding='unicode'))

    def test_aset_app_before_karyawan(self):
        roots = self.env['ir.ui.menu'].search([('parent_id', '=', False)])
        order = [m.id for m in roots.sorted(lambda m: (m.sequence, m.id))]
        expected = [self.env.ref(x, raise_if_not_found=False) for x in (
            'account.menu_finance', 'dkm_aset.menu_dkm_asset_root', 'hr.menu_hr_root')]
        expected = [m.id for m in expected if m]
        self.assertEqual(order[:len(expected)], expected)
        aset = self.env.ref('dkm_aset.menu_dkm_asset_root').id
        # Bale (no finance app) gets the Aset app first after login.
        apps = self.env['ir.ui.menu'].with_user(self.marbot).load_menus_root()['children']
        self.assertEqual(apps[0]['id'], aset)
