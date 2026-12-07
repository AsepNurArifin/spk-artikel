# SPK Pemilihan Smartphone — SAW

Prototipe sistem pendukung keputusan untuk memilih smartphone dengan metode
**Simple Additive Weighting (SAW)**. Aplikasi mereproduksi hasil artikel acuan
pada dataset 192 alternatif dari enam merek, lalu menyediakan eksplorasi bobot,
lima metode perankingan, dan uji ketahanan peringkat.

## Menjalankan

```bash
python -m pip install -r requirements.txt
streamlit run streamlit_app.py
```

Buka `http://localhost:8501`.

Untuk menjalankan pengujian:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest tests -q
```

## Halaman

| Halaman | Isi |
| --- | --- |
| **Prioritas** | Preset bobot S0–S6 atau bobot kustom, ringkasan kandidat unggulan, empat prinsip etika. |
| **Peringkat** | Statistik V, tabel top 10/25/semua, ekspor CSV, sorotan seri, dan detail baris terpilih. |
| **Detail model** | Jejak hitung per kriteria: nilai asli, rating ternormalisasi, bobot, dan kontribusi. |
| **Ketahanan** | Perbandingan 12 kondisi (tujuh skenario, ROM ≤ 128 GB, min–max, WP, TOPSIS), lintasan peringkat, dan stabilitas model. |
| **Data & metodologi** | Validasi dataset, rumus, tabel skenario, etika, keterbatasan, dan tabel uji acuan PRD §9. |

## Metode dan skenario

- **S0** — bobot artikel: C1 0,25; C2 0,15; C3 0,15; C4 0,15; C5 0,10; C6 0,20.
- **S1–S6** — variasi prioritas harga, RAM/ROM, baterai, kamera, dan tanpa C6.
- **Lima metode** — SAW, SAW dengan normalisasi min–max, Weighted Product (WP),
  TOPSIS, dan SAW pada subset ROM ≤ 128 GB.
- **Bobot kustom** — pengguna menggeser bobot mentah 0–100; total selalu
  dinormalisasi menjadi 1,00. Toggle **Abaikan C6** membagi bobot C6 secara
  proporsional ke C1–C5 (setara S5).

## Hasil acuan

Semua angka berikut diverifikasi oleh `tests/test_saw_core.py` dan ditampilkan
di tab **Reproduksi artikel**:

- SAW S0: Infinix Note 12 Pro 0,877367; Xiaomi Redmi 10 Power 0,835898;
  Xiaomi Redmi Note 11S 0,812728.
- Statistik V: min 0,436794; rata-rata 0,718392; median 0,719388;
  simpangan baku 0,047207.
- S1: 0,8404; ρ 0,844; irisan top-10 4.
- S5: ρ 1,000; irisan top-10 10.
- ROM ≤ 128 GB: 0,9109; ρ 0,946; irisan 10.
- Min–max: 0,8006; ρ 0,862; irisan 6.
- WP: 0,0067; ρ 0,908; irisan 9.
- TOPSIS: 0,7783; ρ 0,855; irisan 7.

## Data dan asumsi

- Dataset mentah: 980 entri global. Kurasi purposive mengambil enam merek
  (Infinix, POCO, Realme, Samsung, Vivo, Xiaomi) pada rentang Rp2,0–3,5 juta,
  menghasilkan **192 alternatif** tanpa sel kosong dan tanpa nama duplikat.
- Kolom `price_idr` dihitung dari harga mentah dengan faktor tetap
  **198,5258**. Faktor ini asumsi teknis artikel, bukan kurs atau harga pasar
  Indonesia terkini. Kolom `price_raw` tetap disimpan untuk audit.
- Normalisasi benefit memakai `x / max`; biaya memakai `min / x`. Karena hanya
  satu model ber-ROM 256 GB, hasil S0 peka terhadap nilai ekstrem tersebut.
  Uji ROM dibatasi dan min–max disediakan untuk melihat efeknya.
- C6 (jumlah inti) nyaris konstan: 191 dari 192 model berinti 8. Bobot C6 tetap
  dipakai untuk reproduksi; toggle disediakan untuk transparansi.

## Prinsip

- **Tabayyun** — setiap angka dapat ditelusuri sampai matriks keputusan,
  normalisasi, dan kontribusi.
- **Anti-israf** — nilai per juta rupiah ditampilkan dengan catatan bahwa
  ukuran itu memberi bobot ganda pada harga.
- **Anti-gharar** — harga konversi, sampel purposive, dan keterbatasan model
  dinyatakan terbuka.
- **'Adl** — merek hanya menjadi filter; tidak ada urutan atau promosi berbasis
  merek.

Aplikasi tidak menetapkan satu pemenang. Ketika metode atau skenario berbeda,
model yang memimpin disebut **kandidat unggulan**.

## Struktur

```text
streamlit_app.py              # UI Streamlit
saw_core.py                   # mesin perankingan murni, tanpa UI
data/smartphones_curated.csv  # dataset terkurasi 192 baris
scripts/curate_dataset.py     # skrip kurasi dari dataset mentah
tests/test_saw_core.py        # 17 pengujian acuan
.streamlit/config.toml        # tema
```
