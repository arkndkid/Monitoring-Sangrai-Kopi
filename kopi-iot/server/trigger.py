"""Pengirim instruksi pengukuran ke ESP32 dari laptop via MQTT."""
import argparse
import paho.mqtt.client as mqtt


def buat_klien():
    try:
        return mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="trigger-kopi")
    except AttributeError:
        return mqtt.Client(client_id="trigger-kopi")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--broker", default="broker.hivemq.com")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--topik", default="ipb/kopi/ukuran/perintah")
    a = ap.parse_args()

    klien = buat_klien()
    klien.connect(a.broker, a.port, keepalive=60)
    klien.loop_start()

    print(f"Terhubung ke {a.broker} | Topik perintah: {a.topik}")
    print("Instruksi:")
    print("  - Tekan [ENTER] untuk memulai pengukuran sampel")
    print("  - Ketik 'dasar' + [ENTER] untuk memperbarui nilai dasar udara gas")
    print("  - Ketik 'keluar' + [ENTER] untuk menutup program\n")

    try:
        while True:
            perintah = input(">> Tekan ENTER untuk mulai ukur: ").strip().lower()
            if perintah in ("keluar", "exit", "q"):
                break
            elif perintah == "dasar":
                info = klien.publish(a.topik, "dasar", qos=1)
                info.wait_for_publish()
                print("Perintah pembaruan nilai dasar gas terkirim ke ESP32.\n")
            else:
                info = klien.publish(a.topik, "ukur", qos=1)
                info.wait_for_publish()
                print("Perintah UKUR terkirim! Tunggu hasil muncul di terminal ingest.py.\n")
    except KeyboardInterrupt:
        pass
    finally:
        klien.loop_stop()
        klien.disconnect()


if __name__ == "__main__":
    main()