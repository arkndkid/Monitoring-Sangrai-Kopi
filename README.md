# Sistem IoT Klasifikasi Tingkat Sangrai Kopi (ESP32, TCS3200, MQ-2)

ESP32 (MicroPython) -> MQTT -> ingest.py (validasi, prediksi ML) -> SQLite -> dashboard Streamlit.

## Struktur
- `firmware/` kode ESP32: config.py, tcs3200.py (driver), kalibrasi.py, main.py
- `server/` common.py, ingest.py, train_model.py, dashboard.py
- `data/` templat dataset
- `model/` keluaran pelatihan (model, metrik, matriks konfusi, grafik ablasi sensor)

## Sambungan (ESP32)
- TCS3200: VCC 3V3, GND, OE ke GND, S0 GPIO25, S1 GPIO26, S2 GPIO14, S3 GPIO13, OUT GPIO27
- MQ-2: VCC 5V, GND, AO -> R1 10k -> titik tengah ke GPIO34 -> R2 20k -> GND
- Tombol GPIO4 ke GND; LED hijau GPIO5 lewat 220 ohm
- Opsional (kombinasi gas): MQ-3 GPIO32, MQ-7 GPIO33, MQ-135 GPIO35 (masing-masing lewat pembagi 10k/20k), DHT22 GPIO16.
  Aktifkan di `firmware/config.py` (SENSOR_GAS, PAKAI_DHT22).

## Menjalankan ulang (urutan)
1. Rakit perangkat sesuai skema pada laporan. Pasang MicroPython pada ESP32 (esptool), lalu unggah isi folder
   `firmware` (Thonny atau `mpremote cp`). Ubah SSID, kata sandi, dan topik MQTT pada `config.py`.
2. Kalibrasi TCS3200: `import kalibrasi; kalibrasi.ukur()` dengan kertas putih di posisi sampel -> salin ke F_PUTIH;
   ulangi dengan ruang sampel kosong dan tertutup -> salin ke F_HITAM. Beri nama `main.py` agar berjalan otomatis.
3. Komputer: `pip install -r requirements.txt`, lalu `cd server`.
4. Kumpulkan data berlabel (satu kelas dan satu batch per sesi):
   `python ingest.py --broker <broker> --topik <topik> --label Light --batch L1`
   Ulangi untuk Medium dan Dark dengan batch berbeda (minimal 3 batch per kelas, 10-15 pengukuran per batch).
5. Latih dan evaluasi: `python train_model.py --db kopi.db`
   Keluaran di `model/`: model_kopi.joblib, metrik.json, perbandingan_model.csv, ablasi_f1.png, cm_model.png, cm_baseline.png.
   Skrip menentukan peran MQ-2 (fitur klasifikasi atau pelengkap deteksi anomali gas) dari data.
6. Mode operasi: `python ingest.py --broker <broker> --topik <topik>` (tanpa --label).
7. Dashboard: `streamlit run dashboard.py` lalu buka alamat yang tampil.

Catatan: gunakan satu file database (`kopi.db`) dari folder `server`. Hapus data uji sebelum pengumpulan data sebenarnya.# Monitoring-Sangrai-Kopi
Repositori source code dari Tugas Akhir Algoritma dan Pemrograman Komputer
