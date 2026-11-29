# Pengaturan perangkat. Ubah sesuai jaringan dan hasil kalibrasi.
WIFI_SSID = "Galaxy_A56"
WIFI_PASS = "12345678"

MQTT_SERVER = "broker.hivemq.com"    # broker publik: ganti dengan broker sendiri bila memungkinkan
MQTT_TOPIK = "ipb/kopi/ukuran/kel17"       # ganti dengan nama unik, harus sama dengan ingest.py
DEVICE_ID = "esp32-kopi-01"

# ---------- Sensor warna TCS3200 ----------
PIN_S0 = 25
PIN_S1 = 26
PIN_S2 = 27
PIN_S3 = 14
PIN_OUT_WARNA = 36
SKALA_FREKUENSI = 20      # 2, 20, atau 100 (persen). 20% cocok untuk sampel gelap

# Kalibrasi TCS3200 (Hz) urutan (merah, hijau, biru). Isi dari hasil kalibrasi.py:
F_PUTIH = (712.3, 1414.6, 708.7)
F_HITAM = (464.4, 817.8, 476.9)

# ---------- Sensor gas ----------
# nama: (pin ADC1, faktor pemulih pembagi tegangan 10 k / 20 k = 1,5)
SENSOR_GAS = {"mq2": (34, 1.5)}
# Kombinasi sensor gas yang diasumsikan lebih akurat (pasang sensornya, lalu aktifkan baris ini):
# SENSOR_GAS = {"mq2": (34, 1.5), "mq3": (32, 1.5), "mq135": (35, 1.5), "mq7": (33, 1.5)}
PAKAI_DHT22 = False       # True bila DHT22 dipasang
PIN_DHT22 = 16

# ---------- Lain-lain ----------
PIN_TOMBOL = 4
PIN_LED = 5
WARMUP_DETIK = 180        # pemanasan sensor MQ

# Batas kelas warna baseline (L*), nilai awal dari literatur
BATAS_L_TERANG = 27.5
BATAS_L_GELAP = 24.0

BUFFER_FILE = "buffer.jsonl"
BUFFER_MAKS_BYTE = 20000
