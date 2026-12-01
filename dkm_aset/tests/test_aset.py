# -*- coding: utf-8 -*-
from datetime import date
from unittest.mock import patch

from odoo.exceptions import ValidationError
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
        Account = cls.env['account.account']
        Param = cls.env['ir.config_parameter'].sudo()
        Param.set_bool(PARAM_ENABLED, True)
        Param.set_str(PARAM_TOKEN, 'test-token')
        cls.marbot = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': "Marbot Uji", 'login': 'marbot_uji', 'dkm_whatsapp': '0812-1111-2222',
            'company_ids': [(6, 0, cls.company.ids)], 'company_id': cls.company.id,
            'group_ids': [(6, 0, cls.env.ref('account.group_account_invoice').ids)],
        })
        cls.division = cls.env['dkm.division'].create({
            'name': "Rumah Tangga Uji", 'head_id': cls.marbot.id})
        cls.asset = cls.env['account.asset.asset'].create({
            'name': "AC Ruang Utama", 'code': "AC-01", 'value': 8000000.0,
            'company_id': cls.company.id,
            'account_asset_id': Account.search([('account_type', '=', 'asset_fixed'),
                                                ('company_ids', 'in', cls.company.id)], limit=1).id,
            'account_depreciation_id': Account.search([('account_type', '=', 'asset_fixed'),
                                                       ('company_ids', 'in', cls.company.id)], limit=1).id,
            'account_depreciation_expense_id': Account.search(
                [('account_type', '=', 'expense_depreciation'),
                 ('company_ids', 'in', cls.company.id)], limit=1).id,
            'journal_id': cls.env['account.journal'].search(
                [('type', '=', 'general'), ('company_id', '=', cls.company.id)], limit=1).id,
        })
        cls.plan = cls.env['dkm.asset.maintenance'].create({
            'name': "Servis AC", 'asset_id': cls.asset.id, 'division_id': cls.division.id,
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
        self.assertEqual(plan.user_id, self.marbot)                 # division head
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
