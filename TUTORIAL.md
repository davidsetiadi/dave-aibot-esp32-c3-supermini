# Tutorial Membuat Dave Bot (untuk Pemula)

Panduan langkah demi langkah membuat asisten suara AI kecil berbasis ESP32-C3 SuperMini,
dari belanja komponen sampai bot bisa diajak ngobrol.

![Wiring Dave Bot](docs/dave-bot/dave_bot_wiring.png)

---

## 1. Siapkan komponen

| No | Komponen | Jumlah | Keterangan |
| --- | --- | --- | --- |
| 1 | ESP32-C3 SuperMini | 1 | Otak bot, ada USB-C |
| 2 | OLED SSD1306 0.96" I2C (128x64) | 1 | Layar wajah/mata bot |
| 3 | Mikrofon INMP441 (I2S) | 1 | Telinga bot |
| 4 | Amplifier MAX98357A (I2S) | 1 | Penguat suara |
| 5 | Speaker 4–8 ohm, 2–3 W | 1 | Mulut bot |
| 6 | Sensor sentuh TTP223 | 1 | Opsional: sentuh untuk mulai bicara |
| 7 | Push button (tactile switch) | 1 | Tombol aksi |
| 8 | Kabel jumper / kabel tipis + PCB lubang | secukupnya | |
| 9 | Kabel USB-C (data, bukan hanya charge) | 1 | Untuk upload firmware dan daya |

Alat: solder + timah, tang potong, multimeter (sangat disarankan).

---

## 2. Rangkai kabel (wiring)

Ikuti gambar di atas. Ringkasnya:

| Modul | Pin modul | Ke ESP32-C3 |
| --- | --- | --- |
| OLED | VCC / GND | 3V3 / GND |
| | SDA / SCL | GPIO21 / GPIO20 |
| Mic INMP441 | VDD / GND | 3V3 / GND |
| | SCK / WS / SD | GPIO2 / GPIO1 / GPIO8 |
| | L/R | GND |
| Amp MAX98357A | VIN / GND | **5V** / GND |
| | BCLK / LRC / DIN | GPIO2 / GPIO1 / GPIO3 |
| | + / − | ke speaker |
| Sensor TTP223 | VCC / GND / SIG | 3V3 / GND / GPIO4 |
| Tombol | kaki 1 / kaki 2 | GPIO10 / GND |

Hal penting:

- **GPIO2 dan GPIO1 dipakai bersama** oleh mic dan amplifier. Itu memang disengaja.
- **Semua GND harus disambung jadi satu.**
- Amplifier memakai **5V**, modul lain **3V3**. Jangan tertukar.
- Susunan pin tiap board SuperMini bisa sedikit berbeda. **Selalu cocokkan dengan tulisan
  kecil di samping pin** pada board Anda, jangan hanya mengikuti posisi di gambar.
- Jangan sambungkan sinyal ke pin **3V3** yang letaknya bersebelahan dengan GPIO4.

---

## 3. Pasang software di komputer (Windows)

1. Install **Git**: <https://git-scm.com/download/win>
2. Install **ESP-IDF** lewat installer resmi Espressif: buka halaman
   *Get Started → Windows* di <https://docs.espressif.com>, pilih versi **v6.1.1** atau **v6.0.2**.
3. Setelah selesai, di Start Menu akan ada **ESP-IDF PowerShell** (atau ESP-IDF CMD).
   Semua perintah di bawah dijalankan dari jendela itu, **bukan** PowerShell biasa.

> Tips: simpan proyek di folder dengan path pendek tanpa spasi, misalnya `C:\proyek`.

---

## 4. Ambil source code

```
cd C:\proyek
git clone https://github.com/davidsetiadi/dave-aibot-esp32-c3-supermini dave-bot
cd dave-bot
```

---

## 5. Build firmware

```
idf.py build
```

- Build pertama butuh 10–20 menit karena komponen diunduh otomatis.
- Berhasil jika di akhir muncul **"Project build complete"**.
- **Jangan** menjalankan `idf.py set-target`, karena akan menghapus pengaturan board di `sdkconfig`.

---

## 6. Upload (flash) ke ESP32

1. Colokkan ESP32-C3 ke komputer dengan kabel USB-C.
2. Cek nomor port di **Device Manager → Ports (COM & LPT)**, misalnya `COM5`.
3. Jalankan:
   ```
   idf.py -p COM5 flash monitor
   ```
4. Jika port tidak terdeteksi: tahan tombol **BOOT**, tekan **RESET**, lepas **BOOT**, lalu ulangi.
5. Keluar dari monitor dengan `Ctrl + ]`.

---

## 7. Sambungkan ke WiFi

1. Saat pertama menyala, bot membuat **hotspot WiFi** sendiri (namanya tampil di layar/monitor).
2. Sambungkan HP ke hotspot itu. Halaman pengaturan biasanya terbuka otomatis;
   jika tidak, buka `http://192.168.4.1` di browser HP.
3. Pilih WiFi rumah (2.4 GHz), masukkan password, simpan. Bot akan restart dan tersambung.

Untuk masuk lagi ke mode pengaturan WiFi: **tekan lama tombol aksi**.

---

## 8. Aktivasi di xiaozhi.me

1. Setelah tersambung internet, bot menyebutkan dan menampilkan **kode aktivasi 6 digit**.
2. Buka <https://xiaozhi.me>, login, masuk **Console**.
3. Tambahkan perangkat dengan kode tadi.
4. Atur karakter agen: nama, bahasa (Indonesia), suara, dan kepribadian.

---

## 9. Cara memakai

| Aksi | Hasil |
| --- | --- |
| Ucapkan **"Hi ESP"** | Bot bangun dan mendengarkan |
| Tekan tombol aksi sekali | Mulai / hentikan percakapan |
| Sentuh sensor sekali | Bot menyapa lalu mendengarkan |
| Sentuh sensor dua kali | Langsung mendengarkan tanpa sapaan |
| Tekan lama tombol aksi | Mode pengaturan WiFi |

Ubah teks di layar:

- Teks saat booting: `main/application.cc`, baris `SetChatMessage("system", "David Setiadi")`
- Teks saat diam: `main/boards/pocket-wall-e-c3/pocket_oled_display.cc`, baris `kIdleText`

Lalu build dan flash ulang.

---

## 10. Masalah yang sering terjadi

| Gejala | Penyebab & solusi |
| --- | --- |
| Build gagal / error komponen | Pastikan memakai **ESP-IDF PowerShell** dan versi v6.0.2 atau v6.1.1. |
| Layar lama di **"Checking for new version"** | Koneksi ke server lambat. Dekatkan bot ke router; bot akan mencoba ulang otomatis. |
| Bot tidak bersuara | Cek amplifier memakai **5V**, kabel DIN ke GPIO3, dan speaker terpasang. |
| Bot tidak mendengar | Cek mic: SD ke GPIO8, L/R ke **GND**, VDD ke 3V3. |
| LED sensor sentuh menyala terus | Cek kabel SIG benar di GPIO4 (bukan 3V3). Jauhkan kabel sensor dari kabel audio, dan pasang kapasitor 100 nF di VCC–GND modul. |
| Sentuhan tidak bereaksi | Tunggu sampai status **Standby**; sentuhan diabaikan saat bot sibuk. Beri jeda ±2 detik antar-sentuhan. |
| ESP tidak terdeteksi di komputer | Ganti kabel USB (harus kabel data), tekan BOOT + RESET. |

---

Selamat mencoba! Kode asli berasal dari [xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) (lisensi MIT).
