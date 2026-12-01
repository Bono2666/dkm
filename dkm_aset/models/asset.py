# -*- coding: utf-8 -*-
from odoo import Command, _, api, fields, models


class AccountAssetCategory(models.Model):
    _inherit = 'account.asset.category'

    dkm_no_depreciation = fields.Boolean(
        "Tanpa Penyusutan", default=True,
        help="Aset kategori ini hanya dicatat sebagai inventaris dengan nilai "
             "perolehan; tidak ada jurnal beban penyusutan.")


class AccountAssetAsset(models.Model):
    _inherit = 'account.asset.asset'

    dkm_no_depreciation = fields.Boolean(
        "Tanpa Penyusutan", compute='_compute_dkm_no_depreciation', store=True,
        readonly=False, precompute=True,
        help="Aset hanya dicatat sebagai inventaris dengan nilai perolehan; "
             "tidak ada jurnal beban penyusutan.")
    dkm_maintenance_ids = fields.One2many('dkm.asset.maintenance', 'asset_id',
                                          string="Jadwal Perawatan")
    dkm_maintenance_count = fields.Integer(compute='_compute_dkm_maintenance')
    dkm_next_maintenance_date = fields.Date("Perawatan Berikutnya",
                                            compute='_compute_dkm_maintenance')

    @api.model_create_multi
    def create(self, vals_list):
        """The asset manager's form leaves out the accounting fields: take
        the accounts and journal from the category."""
        for vals in vals_list:
            if vals.get('category_id') and not vals.get('account_asset_id'):
                defaults = self.onchange_category_id_values(vals['category_id'])['value']
                for key, value in defaults.items():
                    vals.setdefault(key, value)
        return super().create(vals_list)

    @api.depends('category_id', 'type')
    def _compute_dkm_no_depreciation(self):
        """From the category; without one, assets are not depreciated (the
        mosque's choice), revenue recognition always runs."""
        for asset in self:
            if asset.type == 'sale':
                asset.dkm_no_depreciation = False
            elif asset.category_id:
                asset.dkm_no_depreciation = asset.category_id.dkm_no_depreciation
            else:
                asset.dkm_no_depreciation = True

    @api.depends('dkm_maintenance_ids.next_date', 'dkm_maintenance_ids.active')
    def _compute_dkm_maintenance(self):
        for asset in self:
            plans = asset.dkm_maintenance_ids
            asset.dkm_maintenance_count = len(plans)
            dates = plans.mapped('next_date')
            asset.dkm_next_maintenance_date = min(dates) if dates else False

    def compute_depreciation_board(self):
        if self.dkm_no_depreciation:
            unposted = self.depreciation_line_ids.filtered(lambda l: not l.move_check)
            if unposted:
                self.write({'depreciation_line_ids': [Command.delete(l.id) for l in unposted]})
            return True
        return super().compute_depreciation_board()

    def action_dkm_view_maintenance(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Jadwal Perawatan"),
            'res_model': 'dkm.asset.maintenance',
            'view_mode': 'list,calendar,form',
            'domain': [('asset_id', '=', self.id)],
            'context': {'default_asset_id': self.id},
        }


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def asset_create(self):
        """A posted bill line with an asset category makes its asset even
        when the treasurer or approver posting it may only read assets."""
        return super(AccountMoveLine, self.sudo()).asset_create()
