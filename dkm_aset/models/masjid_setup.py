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

    @api.model
    def _app_order(self):
        """Aset right after Keuangan: the asset manager, who has no finance
        app, lands on it after login."""
        order = super()._app_order()
        finance = 'account.menu_finance'
        index = order.index(finance) + 1 if finance in order else 0
        order.insert(index, 'dkm_aset.menu_dkm_asset_root')
        return order

    def _setup_accounting(self, companies):
        res = super()._setup_accounting(companies)
        self._setup_asset_categories(companies)
        return res


# Indonesian labels of the asset fields (base_accounting_kit is English
# only). Upgrading a module that extends these models resets the field
# translations, so they are written again on every install/upgrade of
# dkm_aset (data/setup.xml), after the models are loaded.
_ACCOUNT_LABELS = {
    'account_asset_id': ("Akun Aset", "Akun aset tetap di Laporan Posisi Keuangan, "
                                      "dicatat sebesar nilai perolehan."),
    'account_depreciation_id': ("Akun Akumulasi Penyusutan",
                                "Akun pengurang nilai aset pada jurnal penyusutan."),
    'account_depreciation_expense_id': ("Akun Beban Penyusutan",
                                        "Akun beban pada jurnal penyusutan setiap periode."),
    'account_disposal_id': ("Akun Laba/Rugi Pelepasan",
                            "Akun selisih nilai saat aset dijual atau dibuang."),
    'account_analytic_id': ("Akun Analitik", None),
    'journal_id': ("Jurnal", None),
    'company_id': ("Masjid", None),
    'currency_id': ("Mata Uang", None),
    'active': ("Aktif", None),
    'type': ("Jenis", None),
    'method': ("Metode Penyusutan", "Garis Lurus: nilai dibagi rata per periode. "
                                    "Saldo Menurun: nilai sisa dikali faktor."),
    'method_time': ("Dasar Waktu", "Jumlah Penyusutan: sebanyak jumlah yang diisi. "
                                   "Tanggal Akhir: sampai tanggal tertentu."),
    'method_number': ("Jumlah Penyusutan", "Berapa kali penyusutan dibukukan sampai habis."),
    'method_period': ("Periode (bulan)", "Jarak antar penyusutan, dalam bulan."),
    'method_end': ("Tanggal Akhir", None),
    'method_progress_factor': ("Faktor Saldo Menurun", None),
    'prorata': ("Prorata", "Penyusutan pertama dihitung sejak tanggal perolehan, "
                           "bukan dari awal periode."),
    'open_asset': ("Konfirmasi Otomatis", "Aset yang dibuat dari tagihan langsung dikonfirmasi."),
    'group_entries': ("Gabungkan Jurnal", "Jurnal penyusutan digabung per kategori."),
}
ASSET_FIELD_LABELS = {
    'account.asset.asset': dict(_ACCOUNT_LABELS, **{
        'name': ("Nama Aset", None),
        'code': ("Kode Inventaris", None),
        'category_id': ("Kategori Aset", "Kategori menentukan akun aset dan apakah aset disusutkan."),
        'date': ("Tanggal Perolehan", "Tanggal aset dibeli atau diterima."),
        'value': ("Nilai Perolehan", "Harga beli, atau perkiraan nilai wajar untuk aset wakaf/hibah."),
        'salvage_value': ("Nilai Residu", "Perkiraan nilai di akhir masa manfaat yang tidak disusutkan."),
        'value_residual': ("Nilai Sisa", "Nilai perolehan dikurangi penyusutan yang sudah dibukukan."),
        'partner_id': ("Vendor/Donatur", None),
        'invoice_id': ("Tagihan", None),
        'note': ("Catatan", None),
        'state': ("Status", "Draf: belum dikonfirmasi. Berjalan: aset dipakai. "
                            "Selesai: aset sudah dijual, dibuang, atau habis disusutkan."),
        'pause_date': ("Dijeda Sejak", None),
        'entry_count': ("Jurnal", None),
        'depreciation_line_ids': ("Jadwal Penyusutan", None),
    }),
    'account.asset.category': dict(_ACCOUNT_LABELS, **{
        'name': ("Kategori Aset", None),
        'price': ("Harga", None),
    }),
}
ASSET_SELECTION_LABELS = {
    'state': {'draft': "Draf", 'open': "Berjalan", 'paused': "Dijeda",
              'close': "Selesai", 'cancelled': "Dibatalkan"},
    'method': {'linear': "Garis Lurus", 'degressive': "Saldo Menurun"},
    'method_time': {'number': "Jumlah Penyusutan", 'end': "Tanggal Akhir"},
    'type': {'purchase': "Aset", 'sale': "Pendapatan Ditangguhkan"},
}


class DkmMasjidSetupLabels(models.AbstractModel):
    _inherit = 'dkm.masjid.setup'

    @api.model
    def _apply_asset_labels(self):
        if 'id_ID' not in dict(self.env['res.lang'].get_installed()):
            return
        Fields = self.env['ir.model.fields'].sudo()
        Selection = self.env['ir.model.fields.selection'].sudo()
        for model, labels in ASSET_FIELD_LABELS.items():
            for fname, (label, help_text) in labels.items():
                field = Fields._get(model, fname)
                if not field:
                    continue
                field.update_field_translations('field_description', {'id_ID': label})
                if help_text:
                    field.update_field_translations('help', {'id_ID': help_text})
                for value, name in ASSET_SELECTION_LABELS.get(fname, {}).items():
                    Selection.search([('field_id', '=', field.id), ('value', '=', value)]) \
                        .update_field_translations('name', {'id_ID': name})
