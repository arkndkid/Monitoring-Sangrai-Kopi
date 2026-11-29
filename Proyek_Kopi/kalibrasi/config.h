#ifndef CONFIG_H
#define CONFIG_H

// ==========================================
// 1. Pengaturan Jaringan & MQTT
// ==========================================
const char* WIFI_SSID   = "Galaxy_A56";
const char* WIFI_PASS   = "12345678";

const char* MQTT_SERVER         = "broker.hivemq.com"; // Samakan dengan broker di laptop
const int   MQTT_PORT           = 1883;
const char* MQTT_TOPIK          = "ipb/kopi/ukuran/kel17";          // Topik kirim data ke ingest.py
const char* MQTT_TOPIK_PERINTAH = "ipb/kopi/ukuran/perintah"; // Topik terima instruksi dari laptop
const char* DEVICE_ID           = "esp32-kopi-01";

// ==========================================
// 2. Sensor Warna TCS3200 (Sesuai Rangkaian)
// ==========================================
const int PIN_S0        = 25; // D25
const int PIN_S1        = 26; // D26
const int PIN_S2        = 27; // D27
const int PIN_S3        = 14; // D14
const int PIN_OUT_WARNA = 36; // Pin VP (GPIO 36)
const int SKALA_FREKUENSI = 20; // Pilihan: 2, 20, atau 100 (%). 20% cocok untuk sampel gelap

// Kalibrasi TCS3200 (Hz) urutan: {Merah, Hijau, Biru}
// Isi dari hasil program kalibrasi.ino 
float F_PUTIH[3] = {712.3, 1414.6, 708.7};
float F_HITAM[3] = {464.4, 817.8, 476.9};

// ==========================================
// 3. Sensor Gas (MQ Series) & Suhu (DHT22)
// ==========================================
struct SensorGasConfig {
  const char* nama;
  int pin;
  float faktorPemulih; // 1.0 karena memakai resistor seri 10 kOhm tanpa pembagi ke GND
};

const int JUMLAH_SENSOR_GAS = 1;
SensorGasConfig SENSOR_GAS[JUMLAH_SENSOR_GAS] = {
  {"mq2", 34, 1.0} // Pin D34 (ADC1)
};

#define PAKAI_DHT22 false
const int PIN_DHT22 = 16;

// ==========================================
// 4. LED Indikator, Kalibrasi & Buffer
// ==========================================
const int PIN_LED          = 19;  // D19 (melalui resistor 220 Ohm ke anoda LED)
const int WARMUP_DETIK     = 180; // Waktu pemanasan sensor MQ (detik)

// Batas kelas warna baseline (L*) dari literatur
const float BATAS_L_TERANG = 27.5;
const float BATAS_L_GELAP  = 24.0;

// Penyimpanan cadangan internal ESP32 (LittleFS)
const char* BUFFER_FILE       = "/buffer.jsonl";
const size_t BUFFER_MAKS_BYTE = 20000;

#endif