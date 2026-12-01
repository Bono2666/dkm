# -*- coding: utf-8 -*-
{
    'name': 'DKM - Jadwal Perawatan Aset',
    'summary': 'Jadwal perawatan berkala per aset (servis AC, kuras toren, ...), '
               'riwayat perawatan, dan pengingat WhatsApp untuk petugasnya.',
    'description': """
Jadwal Perawatan Aset
=====================

* Menu Aset > Jadwal Perawatan (juga Keuangan > Akuntansi > Aset): nama
  perawatan, aset, divisi dan petugas (bawaan: pembuat jadwal), interval (setiap N hari/minggu/bulan/tahun),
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
* Grup "Aset & Perawatan / Pengelola" dan aplikasi Aset: pengelola mencatat
  aset (tanpa isian akuntansi), membuat jadwal dan mencatat perawatan tanpa
  akses ke aplikasi Keuangan. Pengguna lain hanya melihat jadwal; petugas
  sebuah jadwal tetap boleh mencatat perawatannya. Pelepasan aset dan
  isian akuntansi tetap di Bendahara.
* Form aset menampilkan tombol Perawatan dan tanggal perawatan berikutnya.
""",
    'author': 'DKM',
    'license': 'LGPL-3',
    'category': 'Accounting/Accounting',
    'version': '20.0.1.4.0',
    'depends': ['dkm_masjid', 'dkm_approval_whatsapp'],
    'data': [
        'security/groups.xml',
        'security/ir.access.csv',
        'security/asset_access.xml',
        'data/cron.xml',
        'data/setup.xml',
        'views/maintenance_views.xml',
        'views/asset_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
