# PRD – Prototype SPK Pemilihan Smartphone (SAW)

**Versi:** 0.1 (draft) · **Basis:** artikel "Model Perankingan Pemilihan Smartphone Menggunakan Metode Simple Additive Weighting" · **Tahap:** lanjutan penelitian (integrasi model ke antarmuka SPK)

## 1. Ringkasan

Prototype web yang membungkus model perankingan SAW dari artikel menjadi alat bantu keputusan interaktif untuk calon pembeli smartphone segmen Rp2.000.000–Rp3.500.000. Pengguna mengatur prioritas (bobot), melihat peringkat, dan memahami *mengapa* sebuah model berperingkat tinggi, termasuk seberapa stabil peringkat itu terhadap perubahan bobot dan metode.

Prototype ini adalah *tahap lanjutan* yang secara eksplisit disebut artikel: model sudah ada, antarmuka belum.

## 2. Latar Belakang dan Masalah

- Penawaran smartphone segmen entry-to-mid sangat banyak, dengan satuan spesifikasi berbeda-beda; keputusan sering didasarkan tren dan promosi, berisiko salah beli atau beli berlebihan.
- Artikel menunjukkan peringkat pertama **tidak tunggal**: Infinix Note 12 Pro (SAW dasar, WP, TOPSIS) vs Xiaomi Redmi 10 Power (ROM dibatasi 128 GB, min–max). Antarmuka harus menyampaikan ini dengan jujur, bukan menampilkan "pemenang" tunggal.
- Hasil di artikel hanya berupa tabel dan grafik statis; konsumen tidak bisa menyesuaikan bobot dengan kebutuhannya sendiri.

## 3. Tujuan dan Non-Tujuan

**Tujuan**

1. Mereproduksi hasil artikel secara persis (angka acuan di Bagian 9).
2. Memungkinkan pengguna mengubah bobot dan melihat peringkat berubah secara langsung.
3. Transparan: setiap nilai preferensi dapat ditelusuri sampai matriks keputusan, normalisasi, dan kontribusi per kriteria.
4. Menampilkan ketahanan peringkat (skenario bobot S0–S6 dan uji metode).
5. Menerapkan prinsip etika artikel: tabayyun, anti-israf, anti-gharar, 'adl.

**Non-tujuan (MVP)**

- Harga pasar real-time atau scraping marketplace.
- Akun pengguna, penyimpanan riwayat, rekomendasi personal berbasis ML.
- Cakupan di luar enam merek dan segmen harga pada dataset.
- Pembobotan terstruktur AHP/Delphi (masuk roadmap).

## 4. Pengguna Sasaran

| Persona | Kebutuhan | Kemampuan |
| --- | --- | --- |
| Calon pembeli (mahasiswa/pekerja) | Shortlist 3–5 model sesuai anggaran dan prioritas | Awam, tidak paham MCDM |
| Peneliti/dosen/reviewer | Memverifikasi dan mereproduksi hasil artikel | Paham SAW, butuh jejak hitung |

## 5. Lingkup MVP dan Kebutuhan Fungsional

Prioritas: **P0** wajib, **P1** sebaiknya, **P2** nanti.

### 5.1 Data dan Kurasi

| ID | Kebutuhan | Prio |
| --- | --- | --- |
| F-01 | Memuat dataset terkurasi 192 alternatif (6 merek, harga Rp2,0–3,5 jt) dengan kolom C1–C6 dan kolom asal dicatat terpisah dari kolom turunan | P0 |
| F-02 | Validasi data saat dimuat: tanpa sel kosong, nilai non-numerik, duplikasi nama model, atau nilai ≤ 0; hasil validasi tampil di halaman "Data" (tabayyun) | P0 |
| F-03 | Menampilkan catatan faktor konversi harga tetap 198,5258 sebagai asumsi teknis, bukan kurs/harga pasar | P0 |
| F-04 | Unggah CSV/XLSX alternatif sendiri dengan skema yang sama | P2 |

### 5.2 Mesin Perankingan

| ID | Kebutuhan | Prio |
| --- | --- | --- |
| F-10 | SAW: normalisasi benefit r = x / max, cost r = min / x; V = Σ w·r | P0 |
| F-11 | Bobot dasar S0: C1 0,25 · C2 0,15 · C3 0,15 · C4 0,15 · C5 0,10 · C6 0,20 | P0 |
| F-12 | Preset skenario S0–S6 sesuai definisi artikel | P0 |
| F-13 | Bobot kustom via slider dengan auto-normalisasi agar total = 1,00 dan indikator total | P0 |
| F-14 | Opsi metode: SAW dasar, SAW ROM dibatasi 128 GB (256→128 sebelum normalisasi, model tidak dibuang), SAW min–max, Weighted Product, TOPSIS | P0 |
| F-15 | Penanganan nilai sama: tampilkan penanda tie, urutan tidak diklaim sebagai keunggulan | P0 |

### 5.3 Hasil dan Transparansi

| ID | Kebutuhan | Prio |
| --- | --- | --- |
| F-20 | Tabel peringkat (top-10 default, bisa semua 192) dengan filter merek, rentang harga, RAM/ROM minimum | P0 |
| F-21 | Halaman detail model: baris matriks keputusan, rating ternormalisasi, kontribusi terbobot per kriteria (bar bertumpuk), rumus dengan angka substitusi | P0 |
| F-22 | Ekspor hasil (CSV) beserta bobot dan metode yang dipakai | P1 |
| F-23 | Perbandingan 2–3 model berdampingan | P1 |

### 5.4 Ketahanan Peringkat

| ID | Kebutuhan | Prio |
| --- | --- | --- |
| F-30 | Panel "Seberapa stabil?": peringkat model terpilih pada S0–S6 dan pada kelima metode, plus Spearman ρ dan irisan top-10 terhadap SAW dasar | P0 |
| F-31 | Bila peringkat 1 berbeda antar metode/skenario, tampilkan label **"kandidat unggulan"** (bukan "terbaik") dengan alasan singkat, mis. kepekaan terhadap nilai ekstrem ROM 256 GB | P0 |
| F-32 | Grafik perubahan peringkat lintas skenario (setara Gambar 3 dan 6 artikel) | P1 |

### 5.5 Etika dan Peringatan

| ID | Kebutuhan | Prio |
| --- | --- | --- |
| F-40 | Banner tetap: harga hasil konversi, bukan harga pasar Indonesia terkini; sampel purposive 6 merek, tidak mewakili seluruh pasar | P0 |
| F-41 | Peringatan C6: 191 dari 192 model berinti 8, jadi C6 nyaris tidak membedakan; sediakan toggle "abaikan C6" (setara S5) | P0 |
| F-42 | Anti-israf: sorot model dengan nilai preferensi mirip tetapi harga lebih rendah; opsi urut "nilai per juta rupiah" disertai catatan bahwa ukuran ini memberi bobot ganda pada harga | P1 |
| F-43 | 'Adl: tidak ada urutan/promosi berbasis merek; merek hanya filter | P0 |

## 6. Spesifikasi Algoritma (ringkas)

- **Kriteria:** C1 Harga (cost, Rp) · C2 RAM (benefit, GB) · C3 ROM (benefit, GB) · C4 Baterai (benefit, mAh) · C5 Kamera utama (benefit, MP) · C6 Jumlah inti (benefit, proksi).
- **Acuan normalisasi dasar:** harga min Rp2.044.815,74; RAM maks 8; ROM maks 256; baterai maks 6.000; kamera maks 108; inti maks 8.
- **Skenario bobot:** S1 harga 0,40 (lainnya turun proporsional) · S2 RAM 0,25/ROM 0,20/harga 0,20/baterai 0,15/kamera 0,10/prosesor 0,10 · S3 baterai 0,30/kamera 0,20/harga 0,20/RAM 0,10/ROM 0,10/prosesor 0,10 · S4 sama rata 1/6 · S5 tanpa prosesor, bobot dibagi ulang proporsional · S6 harga 0,10/RAM, ROM, baterai 0,20 masing-masing/kamera dan prosesor 0,15.
- Semua perhitungan dilakukan di satu modul murni (tanpa UI) agar dapat diuji otomatis.

## 7. Alur Pengguna dan Layar

1. **Beranda/Prioritas:** pilih preset atau atur slider bobot; filter anggaran dan merek.
2. **Peringkat:** top-N dengan nilai V, penanda tie, label stabilitas.
3. **Detail model:** rincian hitung dan kontribusi per kriteria.
4. **Ketahanan:** panel stabilitas lintas skenario dan metode.
5. **Data & Metodologi:** validasi data, asumsi, keterbatasan, penjelasan etika.

## 8. Kebutuhan Non-Fungsional

- **Reprodusibilitas:** hasil default identik dengan artikel sampai 4 desimal.
- **Kinerja:** hitung ulang peringkat < 300 ms untuk 192 alternatif.
- **Keterbacaan:** responsif di ponsel; bahasa Indonesia; istilah teknis dijelaskan singkat.
- **Keterlacakan:** versi dataset dan faktor konversi tercatat dan tampil.
- **Privasi:** tidak ada data pribadi dikumpulkan di MVP.

## 9. Kriteria Penerimaan (uji acuan dari artikel)

| Uji | Hasil yang diharapkan |
| --- | --- |
| SAW dasar | Peringkat 1 Infinix Note 12 Pro **0,8774**; 2 Redmi 10 Power **0,8359**; 3 Redmi Note 11S **0,8127** |
| Statistik V | min **0,4368** (Vivo Y55S), rata-rata **0,7184**, median **0,7194**, SD **0,0472** |
| Tie | Hot 20S = Realme 10s (0,7944); POCO M4 Pro 4G = Redmi Note 10S (0,7932) ditandai tie |
| S1 | Peringkat 1 Redmi 10 Power (0,8404); ρ 0,844; irisan top-10 = 4 |
| S5 | Urutan identik S0 (ρ = 1,000) |
| ROM ≤ 128 GB | Peringkat 1 Redmi 10 Power (0,9109); ρ 0,946; irisan 10 |
| Min–max | Peringkat 1 Redmi 10 Power (0,8006); ρ 0,862; irisan 6 |
| WP | Peringkat 1 Note 12 Pro (0,0067); ρ 0,908; irisan 9 |
| TOPSIS | Peringkat 1 Note 12 Pro (0,7783); ρ 0,855; irisan 7 |
| Validasi | Bobot kustom dengan total ≠ 1 otomatis dinormalisasi; data tidak valid ditolak dengan pesan jelas |

## 10. Arsitektur dan Stack (usulan)

- **MVP:** Python + pandas/numpy, SciPy (Spearman), Plotly, **Streamlit** untuk UI. Modul `saw_core` terpisah dari UI dan diuji dengan pytest terhadap tabel acuan di atas.
- **Tahap lanjut:** bungkus `saw_core` dengan **FastAPI** (`/rank`, `/robustness`, `/alternatives/{id}`) bila perlu front-end terpisah atau integrasi ke SPK lain.
- **Data:** file terkurasi (CSV/Parquet) di repositori beserta skrip kurasi dari dataset mentah 980 entri agar dapat diaudit.

## 11. Risiko dan Keterbatasan yang Diwariskan dari Artikel

| Risiko | Dampak | Mitigasi |
| --- | --- | --- |
| Normalisasi maks peka nilai ekstrem (hanya 1 model ROM 256 GB; selisih 0,075 poin > selisih peringkat 1–2 sebesar 0,0415) | Peringkat 1 berubah antar kondisi | Label "kandidat unggulan", tampilkan uji ROM dibatasi dan min–max |
| C6 hanya proksi jumlah inti, nyaris konstan | Bobot 0,20 tidak berefek; kesan kinerja palsu | F-41, catatan eksplisit; roadmap skor benchmark |
| Harga hasil konversi, bukan harga pasar | Rekomendasi tidak sesuai harga nyata | F-40; roadmap input harga terkini |
| Bobot ditetapkan peneliti tanpa AHP/Delphi | Bias subjektif | Bobot dapat diubah pengguna; roadmap pembobotan terstruktur |
| Sampel purposive 6 merek | Tidak mewakili pasar | Banner F-40 |
| Dominasi Xiaomi di top-15 karena jumlah model terbanyak | Salah baca sebagai keunggulan merek | Tampilkan % per jumlah model, bukan hitungan mentah |

## 12. Rencana Rilis

1. **M1 – Inti hitung:** `saw_core` + semua uji acuan lulus.
2. **M2 – UI dasar:** bobot, peringkat, detail model, validasi data.
3. **M3 – Ketahanan:** panel S0–S6 dan lima metode, label stabilitas, grafik.
4. **M4 – Poles dan etika:** banner, halaman metodologi, ekspor, uji pengguna kecil (5–8 orang).
5. **Roadmap:** skor benchmark prosesor, harga pasar terkini, AHP/Delphi untuk bobot, perluasan merek, FastAPI.

## 13. Metrik Keberhasilan

- 100% uji acuan Bagian 9 lulus.
- Pada uji pengguna, ≥ 80% peserta dapat menjelaskan mengapa sebuah model berperingkat tinggi memakai halaman detail.
- ≥ 80% peserta memahami bahwa peringkat 1 tidak tunggal setelah melihat panel ketahanan.

## 14. Pertanyaan Terbuka

- **Bobot di MVP (diputuskan):** preset S0–S6 ditambah slider bobot kustom penuh; F-12 dan F-13 tetap P0.
- **Kriteria C6 (diputuskan):** tetap aktif dengan bobot 0,20 seperti artikel, sehingga uji acuan Bagian 9 berlaku apa adanya; peringatan F-41 tetap P0.
- **Tujuan prototype (diputuskan):** demo sidang/jurnal, dijalankan lokal atau tertutup; deployment publik dan FastAPI ditunda.
- **Masih terbuka:** sumber dan pembaruan harga pasar Indonesia untuk versi berikutnya; MVP memakai harga konversi dengan banner F-40.
