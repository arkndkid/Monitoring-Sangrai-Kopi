#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <FS.h>
#include <LittleFS.h>
#include <time.h>
#include <vector>

#include "config.h"
#include "tcs3200.h"

#if PAKAI_DHT22
  #include <DHT.h>
  DHT dht(PIN_DHT22, DHT22);
#endif

TCS3200 tcs(PIN_S0, PIN_S1, PIN_S2, PIN_S3, PIN_OUT_WARNA, SKALA_FREKUENSI);
WiFiClient espClient;
PubSubClient klien(espClient);

bool waktuValid = false;
float dasarGas[JUMLAH_SENSOR_GAS];

// Penanda instruksi yang masuk dari laptop via MQTT
volatile bool perintahUkur  = false;
volatile bool perintahDasar = false;
unsigned long terakhirCekMqtt = 0;

float bulatkan(float nilai, int desimal) {
  float pengali = pow(10.0, desimal);
  return round(nilai * pengali) / pengali;
}

// ==========================================
// 1. Akuisisi Sensor Gas & DHT22
// ==========================================
float bacaGasMv(int indeks, int n = 20) {
  long total = 0;
  int pin = SENSOR_GAS[indeks].pin;
  for (int i = 0; i < n; i++) {
    total += analogReadMilliVolts(pin);
    delay(10);
  }
  return ((float)total / (float)n) * SENSOR_GAS[indeks].faktorPemulih;
}

void ambilDasar() {
  Serial.print("Nilai dasar gas (mV): {");
  for (int i = 0; i < JUMLAH_SENSOR_GAS; i++) {
    float nilai = bacaGasMv(i);
    dasarGas[i] = (nilai > 50.0) ? nilai : 50.0;
    Serial.printf("\"%s\": %.0f", SENSOR_GAS[i].nama, dasarGas[i]);
    if (i < JUMLAH_SENSOR_GAS - 1) Serial.print(", ");
  }
  Serial.println("}");
}

// ==========================================
// 2. Komputasi Edge: Warna (Normalisasi & L*)
// ==========================================
float normalisasi(float f, float fHitam, float fPutih) {
  if (fPutih <= fHitam) return 0.0;
  float hasil = (f - fHitam) / (fPutih - fHitam);
  if (hasil < 0.0) return 0.0;
  if (hasil > 1.0) return 1.0;
  return hasil;
}

float estimasiL(float r, float g, float b) {
  float y = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  float l = (y > 0.008856) ? (116.0 * pow(y, 1.0 / 3.0) - 16.0) : (903.3 * y);
  if (l < 0.0) return 0.0;
  if (l > 100.0) return 100.0;
  return l;
}

String kelasWarna(float l) {
  if (l > BATAS_L_TERANG) return "Light";
  if (l >= BATAS_L_GELAP) return "Medium";
  return "Dark";
}

// ==========================================
// 3. Jaringan (WiFi, NTP, & MQTT)
// ==========================================
void terimaPesanMqtt(char* topic, byte* payload, unsigned int length) {
  String pesan;
  for (unsigned int i = 0; i < length; i++) {
    pesan += (char)payload[i];
  }
  pesan.trim();
  pesan.toLowerCase();

  if (pesan == "ukur" || pesan == "mulai" || pesan == "1") {
    perintahUkur = true;
  } else if (pesan == "dasar") {
    perintahDasar = true;
  }
}

bool hubungkanWifi(int batasDetik = 20) {
  if (WiFi.status() == WL_CONNECTED) return true;

  WiFi.disconnect(true);
  delay(200);
  WiFi.mode(WIFI_STA);

  Serial.printf("Menghubungkan ke WiFi: %s ", WIFI_SSID);
  WiFi.begin(WIFI_SSID, WIFI_PASS);

  unsigned long mulai = millis();
  while (WiFi.status() != WL_CONNECTED && (millis() - mulai) < (batasDetik * 1000UL)) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("WiFi terhubung! Alamat IP: ");
    Serial.println(WiFi.localIP());
    return true;
  } else {
    Serial.printf("Gagal terhubung ke WiFi. Kode status: %d\n", WiFi.status());
    return false;
  }
}

void sinkronWaktu() {
  configTime(0, 0, "pool.ntp.org", "time.nist.gov");
  for (int i = 0; i < 20; i++) {
    if (time(nullptr) > 1700000000) {
      waktuValid = true;
      return;
    }
    delay(250);
  }
  waktuValid = false;
}

bool sambungMqtt() {
  if (klien.connected()) return true;
  klien.setServer(MQTT_SERVER, MQTT_PORT);
  klien.setBufferSize(1024);
  klien.setCallback(terimaPesanMqtt);

  if (klien.connect(DEVICE_ID)) {
    klien.subscribe(MQTT_TOPIK_PERINTAH);
    return true;
  }
  return false;
}

bool kirim(const String& pesan) {
  if (!hubungkanWifi()) return false;
  if (!klien.connected() && !sambungMqtt()) return false;
  return klien.publish(MQTT_TOPIK, pesan.c_str());
}

// ==========================================
// 4. Buffer Lokal (LittleFS)
// ==========================================
void simpanBuffer(const String& pesan) {
  if (LittleFS.exists(BUFFER_FILE)) {
    File cek = LittleFS.open(BUFFER_FILE, "r");
    if (cek && cek.size() > BUFFER_MAKS_BYTE) {
      Serial.println("Buffer penuh, data tidak disimpan");
      cek.close();
      return;
    }
    cek.close();
  }

  File f = LittleFS.open(BUFFER_FILE, "a");
  if (!f) {
    Serial.println("Gagal menulis buffer ke LittleFS");
    return;
  }
  f.println(pesan);
  f.close();
  Serial.println("Jaringan gagal, data disimpan di buffer");
}

void kirimBuffer() {
  if (!LittleFS.exists(BUFFER_FILE)) return;

  File f = LittleFS.open(BUFFER_FILE, "r");
  if (!f) return;

  std::vector<String> baris;
  while (f.available()) {
    String b = f.readStringUntil('\n');
    b.trim();
    if (b.length() > 0) {
      baris.push_back(b);
    }
  }
  f.close();

  std::vector<String> sisa;
  for (size_t i = 0; i < baris.size(); i++) {
    if (!kirim(baris[i])) {
      sisa.push_back(baris[i]);
    }
  }

  if (!sisa.empty()) {
    File fw = LittleFS.open(BUFFER_FILE, "w");
    for (size_t i = 0; i < sisa.size(); i++) {
      fw.println(sisa[i]);
    }
    fw.close();
  } else {
    LittleFS.remove(BUFFER_FILE);
  }

  Serial.printf("Buffer: terkirim %d, tersisa %d\n", (int)(baris.size() - sisa.size()), (int)sisa.size());
}

// ==========================================
// 5. Siklus Pengukuran
// ==========================================
void ukur() {
  Serial.println("\nMemulai pengukuran sensor...");
  digitalWrite(PIN_LED, HIGH);
  delay(3000);

  RGBFreq freq = tcs.baca_rgb_hz(10);
  if (freq.r == 0 || freq.g == 0 || freq.b == 0) {
    Serial.println("PERINGATAN: TCS3200 tidak terbaca, periksa kabel");
  }

  float r = normalisasi(freq.r, F_HITAM[0], F_PUTIH[0]);
  float g = normalisasi(freq.g, F_HITAM[1], F_PUTIH[1]);
  float b = normalisasi(freq.b, F_HITAM[2], F_PUTIH[2]);
  float l = estimasiL(r, g, b);
  String kelas = kelasWarna(l);

  JsonDocument doc;
  doc["dev"]   = DEVICE_ID;
  doc["ts"]    = waktuValid ? (long)time(nullptr) : 0;
  doc["fr"]    = bulatkan(freq.r, 1);
  doc["fg"]    = bulatkan(freq.g, 1);
  doc["fb"]    = bulatkan(freq.b, 1);
  doc["r"]     = bulatkan(r * 255.0, 2);
  doc["g"]     = bulatkan(g * 255.0, 2);
  doc["b"]     = bulatkan(b * 255.0, 2);
  doc["est_l"] = bulatkan(l, 2);
  doc["kelas"] = kelas;

  JsonObject gasObj   = doc["gas"].to<JsonObject>();
  JsonObject dasarObj = doc["dasar"].to<JsonObject>();
  JsonObject idxObj   = doc["idx"].to<JsonObject>();

  for (int i = 0; i < JUMLAH_SENSOR_GAS; i++) {
    float v = bacaGasMv(i);
    const char* nama = SENSOR_GAS[i].nama;
    gasObj[nama]   = bulatkan(v, 1);
    dasarObj[nama] = bulatkan(dasarGas[i], 1);
    idxObj[nama]   = bulatkan(v / dasarGas[i], 3);

    if (v < 10.0) {
      Serial.printf("PERINGATAN: sensor %s tidak terbaca, periksa kabel\n", nama);
    }
  }

  #if PAKAI_DHT22
    float suhu = dht.readTemperature();
    float rh   = dht.readHumidity();
    if (!isnan(suhu) && !isnan(rh)) {
      doc["suhu"] = bulatkan(suhu, 1);
      doc["rh"]   = bulatkan(rh, 1);
    } else {
      doc["suhu"] = nullptr;
      doc["rh"]   = nullptr;
    }
  #else
    doc["suhu"] = nullptr;
    doc["rh"]   = nullptr;
  #endif

  String pesan;
  serializeJson(doc, pesan);

  Serial.print("Hasil edge (kelas warna): ");
  Serial.print(kelas);
  Serial.print(" | ");
  Serial.println(pesan);

  if (!kirim(pesan)) {
    simpanBuffer(pesan);
    for (int i = 0; i < 3; i++) {
      digitalWrite(PIN_LED, LOW);
      delay(150);
      digitalWrite(PIN_LED, HIGH);
      delay(150);
    }
  }

  digitalWrite(PIN_LED, LOW);
}

void jalankanSiklusLengkap() {
  ukur();
  kirimBuffer();
  delay(5000);
  Serial.println("Angkat sampel. Mengambil nilai dasar gas baru...");
  delay(5000);
  ambilDasar();
  Serial.println("Siap. Kirim instruksi dari laptop (tekan Enter di Serial Monitor atau via MQTT) untuk mengukur.");
}

// ==========================================
// 6. Setup & Loop Utama
// ==========================================
void setup() {
  Serial.begin(115200);
  delay(1000);

  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, LOW);

  analogReadResolution(12);
  tcs.begin();

  #if PAKAI_DHT22
    dht.begin();
  #endif

  if (!LittleFS.begin(true)) {
    Serial.println("Gagal menginisialisasi LittleFS");
  }

  if (F_PUTIH[0] <= F_HITAM[0]) {
    Serial.println("PERINGATAN: TCS3200 belum dikalibrasi (jalankan kalibrasi.ino terlebih dahulu)");
  }

  Serial.println("Pemanasan sensor...");
  hubungkanWifi();
  sinkronWaktu();
  sambungMqtt();

  for (int sisa = WARMUP_DETIK; sisa > 0; sisa--) {
    if (sisa % 10 == 0) {
      Serial.printf("Sisa: %d detik\n", sisa);
    }
    delay(1000);
  }

  ambilDasar();
  Serial.println("Siap. Kirim instruksi dari laptop (tekan Enter di Serial Monitor atau via MQTT) untuk mengukur.");
}

void loop() {
  // Menjaga koneksi MQTT agar siap menerima instruksi dari laptop
  if (WiFi.status() == WL_CONNECTED) {
    if (!klien.connected()) {
      if (millis() - terakhirCekMqtt > 5000) {
        terakhirCekMqtt = millis();
        sambungMqtt();
      }
    } else {
      klien.loop();
    }
  }

  // Jalur 1: Instruksi lewat Serial Monitor (kabel USB)
  if (Serial.available() > 0) {
    String input = Serial.readStringUntil('\n');
    input.trim();
    input.toLowerCase();

    if (input == "dasar") {
      ambilDasar();
      Serial.println("Siap. Kirim instruksi dari laptop untuk mengukur.");
    } else {
      // Menekan Enter atau mengetik "ukur" langsung memulai siklus pengukuran
      jalankanSiklusLengkap();
    }
  }

  // Jalur 2: Instruksi lewat MQTT (skrip Python di laptop)
  if (perintahUkur) {
    perintahUkur = false;
    jalankanSiklusLengkap();
  }

  if (perintahDasar) {
    perintahDasar = false;
    ambilDasar();
    Serial.println("Siap. Kirim instruksi dari laptop untuk mengukur.");
  }

  delay(20);
}