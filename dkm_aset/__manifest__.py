# -*- coding: utf-8 -*-
{
    'name': 'DKM - Jadwal Perawatan Aset',
    'summary': 'Jadwal perawatan berkala per aset (servis AC, kuras toren, ...), '
               'riwayat perawatan, dan pengingat WhatsApp untuk petugasnya.',
    'description': """
Jadwal Perawatan Aset
=====================

* Menu Keuangan > Akuntansi > Aset > Jadwal Perawatan: nama perawatan,
  aset, divisi dan petugas, interval (setiap N hari/minggu/bulan/tahun),
  tanggal terakhir dan jadwal berikutnya. Tersedia tampilan kalender.
* Tombol "Catat Perawatan" menyimpan riwayat (tanggal, pelaksana, biaya,
  tagihan terkait); jadwal berikutnya otomatis maju sesuai interval.
* Pengingat harian (pukul 07.00 WIB): H-N sebelum jadwal, pada hari H, dan
  diulang tiap 7 hari selama terlambat. Pengingat dikirim ke WhatsApp
  petugas (Fonnte, memakai pengaturan Approval via WhatsApp) dan dibuat
  sebagai aktivitas To-Do di Odoo.
* Kategori aset Tanah, Bangunan, Peralatan Elektronik, Perlengkapan &
  Mebel dan Kendaraan dibuat otomatis dengan pilihan "Tanpa Penyusutan":
  aset hanya dicatat sebagai inventaris (nilai perolehan), tanpa jurnal
  beban penyusutan. Memilih Kategori Aset pada baris tagihan langsung
  mengarahkan ke akun aset dan membuat asetnya.
* Form aset menampilkan tombol Perawatan dan tanggal perawatan berikutnya.
""",
    'author': 'DKM',
    'license': 'LGPL-3',
    'category': 'Accounting/Accounting',
    'version': '20.0.1.1.0',
    'depends': ['dkm_masjid', 'dkm_approval_whatsapp'],
    'data': [
        'security/ir.access.csv',
        'data/cron.xml',
        'data/setup.xml',
        'views/maintenance_views.xml',
        'views/asset_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
