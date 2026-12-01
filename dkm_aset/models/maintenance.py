# -*- coding: utf-8 -*-
import logging

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import html2plaintext

from odoo.addons.dkm_approval_whatsapp.models import fonnte

_logger = logging.getLogger(__name__)

INTERVAL_TYPES = [('day', "Hari"), ('week', "Minggu"), ('month', "Bulan"), ('year', "Tahun")]
OVERDUE_REPEAT_DAYS = 7
CLOSED_ASSET_STATES = ('close', 'cancelled')


class DkmAssetMaintenance(models.Model):
    """A recurring maintenance job for one asset (servis AC tiap 3 bulan, ...).

    Recording a done job (a log) moves the schedule forward; a daily cron
    reminds the person in charge on WhatsApp and with an Odoo To-Do."""
    _name = 'dkm.asset.maintenance'
    _description = "Jadwal Perawatan Aset"
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'next_date, id'

    name = fields.Char("Perawatan", required=True, tracking=True,
                       help="mis. Servis AC, Kuras Toren, Ganti Oli Genset")
    asset_id = fields.Many2one('account.asset.asset', string="Aset", required=True,
                               ondelete='cascade', index=True, tracking=True)
    company_id = fields.Many2one(related='asset_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    active = fields.Boolean(default=True)
    division_id = fields.Many2one('dkm.division', string="Divisi")
    user_id = fields.Many2one(
        'res.users', string="Petugas", required=True, tracking=True,
        default=lambda self: self._dkm_default_user(),
        domain=lambda self: [('share', '=', False),
                             ('all_group_ids', 'in', self._dkm_manager_group().ids)],
        help="Pengelola Aset yang menerima pengingat lewat WhatsApp dan aktivitas "
             "To-Do di Odoo.")
    interval_number = fields.Integer("Setiap", default=1, required=True)
    interval_type = fields.Selection(INTERVAL_TYPES, string="Satuan", default='month',
                                     required=True)
    last_date = fields.Date("Terakhir Dilakukan", tracking=True)
    next_date = fields.Date(
        "Jadwal Berikutnya", required=True, tracking=True,
        compute='_compute_next_date', store=True, readonly=False, precompute=True,
        help="Dihitung dari tanggal terakhir + interval; bisa diubah manual.")
    remind_days = fields.Integer("Ingatkan Sebelumnya (hari)", default=7,
                                 help="Pengingat pertama dikirim sekian hari sebelum jadwal.")
    note = fields.Text("Petunjuk / Catatan")
    log_ids = fields.One2many('dkm.asset.maintenance.log', 'maintenance_id', string="Riwayat")
    log_count = fields.Integer(compute='_compute_log_count')
    status = fields.Selection([('planned', "Terjadwal"), ('soon', "Segera"),
                               ('overdue', "Terlambat")],
                              string="Status", compute='_compute_status')
    days_left = fields.Integer("Sisa Hari", compute='_compute_status')
    reminder_date = fields.Date("Pengingat Terakhir", readonly=True, copy=False)
    reminder_for = fields.Date(readonly=True, copy=False,
                               help="Jadwal yang sudah diingatkan pada pengingat terakhir.")

    _interval_positive = models.Constraint(
        'CHECK (interval_number > 0)', "Interval perawatan harus lebih dari 0.")
    _remind_positive = models.Constraint(
        'CHECK (remind_days >= 0)', "Hari pengingat tidak boleh negatif.")

    def _dkm_manager_group(self):
        return self.env.ref('dkm_aset.group_asset_manager')

    def _dkm_default_user(self):
        user = self.env.user
        return user if user.has_group('dkm_aset.group_asset_manager') else False

    @api.constrains('user_id')
    def _check_user_id(self):
        group = self._dkm_manager_group()
        for plan in self:
            if group not in plan.user_id.sudo().all_group_ids:
                raise ValidationError(_(
                    "Petugas perawatan harus Pengelola Aset; %s belum memiliki hak itu.",
                    plan.user_id.name))

    def _dkm_interval(self):
        self.ensure_one()
        return relativedelta(**{self.interval_type + 's': self.interval_number})

    @api.depends('last_date', 'interval_number', 'interval_type')
    def _compute_next_date(self):
        for plan in self:
            if plan.last_date and plan.interval_number > 0:
                plan.next_date = plan.last_date + plan._dkm_interval()
            elif not plan.next_date:
                plan.next_date = fields.Date.context_today(plan)

    @api.depends('log_ids')
    def _compute_log_count(self):
        for plan in self:
            plan.log_count = len(plan.log_ids)

    @api.depends('next_date', 'remind_days')
    @api.depends_context('dkm_today')
    def _compute_status(self):
        today = self._dkm_today()
        for plan in self:
            if not plan.next_date:
                plan.status, plan.days_left = 'planned', 0
                continue
            plan.days_left = (plan.next_date - today).days
            if plan.days_left < 0:
                plan.status = 'overdue'
            elif plan.days_left <= plan.remind_days:
                plan.status = 'soon'
            else:
                plan.status = 'planned'

    def _dkm_today(self):
        return self.env.context.get('dkm_today') or fields.Date.context_today(self)

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def action_record_done(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Catat Perawatan"),
            'res_model': 'dkm.asset.maintenance.log',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_maintenance_id': self.id},
        }

    def action_view_logs(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Riwayat Perawatan"),
            'res_model': 'dkm.asset.maintenance.log',
            'view_mode': 'list,form',
            'domain': [('maintenance_id', '=', self.id)],
            'context': {'default_maintenance_id': self.id},
        }

    def action_send_reminder_now(self):
        for plan in self:
            plan._dkm_send_reminder(plan._dkm_reminder_kind(force=True))
        return True

    def _dkm_after_log_change(self, recorded=False):
        """Keep the last date in step with the history; a newly recorded job
        also closes the open To-Do. A backdated entry never moves the last
        date backwards, a corrected or deleted one may."""
        todo = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        for plan in self:
            dates = plan.log_ids.mapped('date')
            if not dates:
                continue
            latest = max(dates)
            if recorded and plan.last_date:
                latest = max(latest, plan.last_date)
            if latest != plan.last_date:
                plan.last_date = latest
            if recorded and todo:
                plan.activity_ids.filtered(
                    lambda a: a.activity_type_id == todo
                ).action_feedback(feedback=_("Perawatan dicatat."))

    # ------------------------------------------------------------------
    # Reminders
    # ------------------------------------------------------------------

    def _dkm_reminder_kind(self, force=False):
        """'soon', 'today' or 'overdue' when a reminder is due today, else None."""
        self.ensure_one()
        today = self._dkm_today()
        due = self.next_date
        kind = 'overdue' if today > due else ('today' if today == due else 'soon')
        if force:
            return kind
        if self.asset_id.state in CLOSED_ASSET_STATES:
            return None
        if today < due - relativedelta(days=self.remind_days):
            return None
        if self.reminder_for != due or not self.reminder_date:
            return kind                                # first reminder of this cycle
        if kind == 'today' and self.reminder_date < due:
            return kind                                # due-day reminder
        if kind == 'overdue' and (today - self.reminder_date).days >= OVERDUE_REPEAT_DAYS:
            return kind
        return None

    @api.model
    def _cron_send_reminders(self, today=None):
        plans = self.with_context(dkm_today=today) if today else self
        plans = plans.search([('asset_id.state', 'not in', CLOSED_ASSET_STATES)])
        for plan in plans:
            kind = plan._dkm_reminder_kind()
            if kind:
                plan._dkm_send_reminder(kind)

    def _dkm_when_label(self, kind):
        days = abs((self.next_date - self._dkm_today()).days)
        if kind == 'today':
            return "hari ini"
        if kind == 'overdue':
            return "terlambat %s hari" % days
        return "%s hari lagi" % days

    def _dkm_reminder_message(self, kind):
        self.ensure_one()
        asset = self.asset_id
        asset_name = asset.name + (" (%s)" % asset.code if asset.code else "")
        lines = [
            "Assalamu'alaikum %s," % self.user_id.name,
            "",
            "Pengingat jadwal perawatan aset %s:" % self.company_id.name,
            "• Aset: %s" % asset_name,
            "• Perawatan: %s" % self.name,
            "• Jadwal: %s (%s)" % (self.next_date.strftime('%d/%m/%Y'),
                                   self._dkm_when_label(kind)),
        ]
        if self.last_date:
            lines.append("• Terakhir: %s" % self.last_date.strftime('%d/%m/%Y'))
        if self.note:
            lines.append("• Catatan: %s" % html2plaintext(self.note).strip())
        lines += [
            "",
            "Setelah selesai, catat di aplikasi agar jadwal berikutnya diperbarui:",
            "%s/mail/view?model=%s&res_id=%s" % (self.get_base_url(), self._name, self.id),
        ]
        return "\n".join(lines)

    def _dkm_schedule_todo(self, kind):
        self.ensure_one()
        todo = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        if not todo:
            return
        summary = "%s: %s" % (self.name, self.asset_id.name)
        activity = self.activity_ids.filtered(lambda a: a.activity_type_id == todo)[:1]
        if activity:
            activity.write({'date_deadline': self.next_date, 'user_id': self.user_id.id})
        else:
            self.activity_schedule('mail.mail_activity_data_todo', date_deadline=self.next_date,
                                   summary=summary, user_id=self.user_id.id)

    def _dkm_send_reminder(self, kind):
        self.ensure_one()
        self._dkm_schedule_todo(kind)
        Token = self.env['dkm.approval.token']
        if not Token._dkm_is_enabled():
            ok, detail = False, _("WhatsApp belum diaktifkan di Pengaturan.")
        else:
            ok, detail = fonnte.send_message(
                Token._dkm_api_token(), self.user_id._dkm_whatsapp_target(),
                self._dkm_reminder_message(kind))
        when = self._dkm_when_label(kind)
        if ok:
            body = _("Pengingat perawatan (%(when)s) dikirim ke WhatsApp %(user)s.",
                     when=when, user=self.user_id.name)
        else:
            body = _("Pengingat perawatan (%(when)s) untuk %(user)s tidak terkirim ke "
                     "WhatsApp: %(detail)s Aktivitas To-Do tetap dibuat.",
                     when=when, user=self.user_id.name, detail=detail)
            _logger.warning("Maintenance reminder %s not sent: %s", self.id, detail)
        self.message_post(body=body, subtype_xmlid='mail.mt_note')
        self.write({'reminder_date': self._dkm_today(), 'reminder_for': self.next_date})


class DkmAssetMaintenanceLog(models.Model):
    _name = 'dkm.asset.maintenance.log'
    _description = "Riwayat Perawatan Aset"
    _order = 'date desc, id desc'

    maintenance_id = fields.Many2one('dkm.asset.maintenance', string="Jadwal Perawatan",
                                     required=True, ondelete='cascade', index=True)
    asset_id = fields.Many2one(related='maintenance_id.asset_id', store=True)
    company_id = fields.Many2one(related='maintenance_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date = fields.Date("Tanggal", required=True, default=fields.Date.context_today)
    description = fields.Text("Hasil / Keterangan")
    partner_id = fields.Many2one('res.partner', string="Dikerjakan oleh",
                                 help="Teknisi atau vendor yang mengerjakan.")
    cost = fields.Monetary("Biaya")
    bill_id = fields.Many2one(
        'account.move', string="Tagihan",
        domain="[('move_type', '=', 'in_invoice'), ('company_id', '=', company_id)]",
        help="Tagihan yang membayar perawatan ini, bila ada.")
    user_id = fields.Many2one('res.users', string="Dicatat oleh",
                              default=lambda self: self.env.user, readonly=True)

    @api.onchange('bill_id')
    def _onchange_bill_id(self):
        if self.bill_id:
            self.cost = self.bill_id.amount_total
            self.partner_id = self.bill_id.partner_id

    @api.model_create_multi
    def create(self, vals_list):
        logs = super().create(vals_list)
        logs.maintenance_id._dkm_after_log_change(recorded=True)
        return logs

    def write(self, vals):
        res = super().write(vals)
        if 'date' in vals:
            self.maintenance_id._dkm_after_log_change()
        return res

    def unlink(self):
        plans = self.maintenance_id
        res = super().unlink()
        plans.exists()._dkm_after_log_change()
        return res

    @api.constrains('date')
    def _check_date(self):
        for log in self:
            if log.date > fields.Date.context_today(log):
                raise ValidationError(_("Tanggal perawatan tidak boleh di masa depan."))
