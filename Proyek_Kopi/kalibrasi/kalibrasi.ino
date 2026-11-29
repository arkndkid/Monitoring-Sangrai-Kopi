#include "config.h"
#include "tcs3200.h"

// Inisialisasi objek sensor warna menggunakan pin dari config.h
TCS3200 sensorWarna(PIN_S0, PIN_S1, PIN_S2, PIN_S3, PIN_OUT_WARNA, SKALA_FREKUENSI);

void ukur(int ulang = 5) {
  float totalR = 0.0;
  float totalG = 0.0;
  float totalB = 0.0;

  Serial.println("Memulai pembacaan frekuensi TCS3200...");

  for (int i = 0; i < ulang; i++) {
    RGBFreq h = sensorWarna.baca_rgb_hz(20);
    Serial.printf("Sampel %d -> R=%.0f G=%.0f B=%.0f Hz\n", i + 1, h.r, h.g, h.b);
    totalR += h.r;
    totalG += h.g;
    totalB += h.b;
  }

  float rataR = totalR / ulang;
  float rataG = totalG / ulang;
  float rataB = totalB / ulang;

  Serial.println("--------------------------------------------------");
  Serial.printf("Rata-rata (salin ke config.h): {%.1f, %.1f, %.1f}\n", rataR, rataG, rataB);
  Serial.println("--------------------------------------------------");
  Serial.println("Kirim karakter apa saja (atau tekan Enter) untuk mengukur ulang.\n");
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  sensorWarna.begin();

  Serial.println("\n=== KALIBRASI SENSOR WARNA TCS3200 ===");
  Serial.println("1) Letakkan kertas putih di posisi sampel, tutup kotak, lalu catat hasilnya ke F_PUTIH di config.h");
  Serial.println("2) Kosongkan posisi sampel dan tutup rapat, tekan Enter di Serial Monitor, lalu catat hasilnya ke F_HITAM di config.h\n");

  ukur(5);
}

void loop() {
  // Mengukur ulang jika ada input masuk dari Serial Monitor
  if (Serial.available() > 0) {
    while (Serial.available() > 0) {
      Serial.read();
    }
    ukur(5);
  }
}