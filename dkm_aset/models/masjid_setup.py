# -*- coding: utf-8 -*-
from odoo import api, models

# (name, asset account, accumulated depreciation, depreciation expense).
# The depreciation accounts are required by the asset module; they stay
# unused while the category is "Tanpa Penyusutan".
ASSET_CATEGORIES = [
    ("Tanah", '12210100', '12281200', '67100010'),
    ("Bangunan", '12210200', '12281200', '67100010'),
    ("Peralatan Elektronik", '12210420', '12281420', '67100080'),
    ("Perlengkapan & Mebel", '12210500', '12281500', '67100100'),
    ("Kendaraan", '12210310', '12281310', '67100040'),
]


class DkmMasjidSetup(models.AbstractModel):
    _inherit = 'dkm.masjid.setup'

    @api.model
    def _setup_asset_categories(self, companies=None):
        """Asset categories without depreciation for every company on the
        Indonesian chart. Existing categories (by name) are left alone."""
        for company in companies or self.env['res.company'].search([]):
            env = self.with_company(company).env
            Account = env['account.account'].with_context(active_test=False)

            def account(code):
                return Account.search([('code', '=', code),
                                       ('company_ids', 'in', company.id)], limit=1)

            journals = env['account.journal'].search(
                [('type', '=', 'general'), ('company_id', '=', company.id)])
            journal = journals.filtered(lambda j: j.code == 'MISC')[:1] or journals[:1]
            Category = env['account.asset.category'].with_context(active_test=False)
            for name, asset_code, depr_code, expense_code in ASSET_CATEGORIES:
                accounts = account(asset_code), account(depr_code), account(expense_code)
                if not all(accounts) or not journal:
                    continue    # not the Indonesian chart
                if Category.search([('name', '=', name), ('company_id', '=', company.id)],
                                   limit=1):
                    continue
                Category.create({
                    'name': name, 'type': 'purchase', 'company_id': company.id,
                    'price': 0.0, 'journal_id': journal.id,
                    'account_asset_id': accounts[0].id,
                    'account_depreciation_id': accounts[1].id,
                    'account_depreciation_expense_id': accounts[2].id,
                    'dkm_no_depreciation': True, 'open_asset': True,
                    'method': 'linear', 'method_time': 'number',
                    'method_number': 1, 'method_period': 12,
                })

    def _setup_accounting(self, companies):
        res = super()._setup_accounting(companies)
        self._setup_asset_categories(companies)
        return res
