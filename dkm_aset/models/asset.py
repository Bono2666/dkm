# -*- coding: utf-8 -*-
from odoo import _, api, fields, models


class AccountAssetAsset(models.Model):
    _inherit = 'account.asset.asset'

    dkm_maintenance_ids = fields.One2many('dkm.asset.maintenance', 'asset_id',
                                          string="Jadwal Perawatan")
    dkm_maintenance_count = fields.Integer(compute='_compute_dkm_maintenance')
    dkm_next_maintenance_date = fields.Date("Perawatan Berikutnya",
                                            compute='_compute_dkm_maintenance')

    @api.depends('dkm_maintenance_ids.next_date', 'dkm_maintenance_ids.active')
    def _compute_dkm_maintenance(self):
        for asset in self:
            plans = asset.dkm_maintenance_ids
            asset.dkm_maintenance_count = len(plans)
            dates = plans.mapped('next_date')
            asset.dkm_next_maintenance_date = min(dates) if dates else False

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
