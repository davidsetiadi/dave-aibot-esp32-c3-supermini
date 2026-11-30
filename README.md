# Dave Bot

Asisten suara AI berbasis **ESP32-C3 SuperMini**, dimodifikasi dari
[xiaozhi-esp32](https://github.com/78/xiaozhi-esp32) (lisensi MIT, lihat `LICENSE`).
Repo ini hanya berisi bagian yang dibutuhkan untuk board Dave Bot.

**Baru mulai? Ikuti [TUTORIAL.md](TUTORIAL.md)** — langkah lengkap dari belanja komponen sampai bot bisa diajak ngobrol.

![Wiring Dave Bot](docs/dave-bot/dave_bot_wiring.png)

## Komponen & wiring

| Komponen | Pin ESP32-C3 |
| --- | --- |
| OLED SSD1306 128x64 (SDA / SCL) | GPIO21 / GPIO20 |
| Mic INMP441 (SCK / WS / SD) | GPIO2 / GPIO1 / GPIO8, L/R ke GND |
| Amp MAX98357A (BCLK / LRC / DIN) | GPIO2 / GPIO1 / GPIO3 |
| Sensor sentuh TTP223 (SIG) | GPIO4 |
| Tombol aksi | GPIO10 ke GND |

Daya: amp dari 5V; OLED, mic, dan sensor sentuh dari 3V3; semua GND disatukan.

## Build

ESP-IDF v6.1.1 (sudah diuji) atau v6.0.2:

```
idf.py build
idf.py -p COMx flash monitor
```

`sdkconfig` sudah berisi pengaturan board (flash 4 MB). Jangan jalankan `idf.py set-target`.

## pc-control-mcp (opsional)

Kontrol PC dan lampu Tuya lewat MCP endpoint xiaozhi.me.
Salin `pc-control-mcp/.env.template` menjadi `.env`, isi token, lalu jalankan `install.bat` dan `run.bat`.
File `.env` berisi rahasia dan tidak ikut di-commit.

## Lisensi

Kode asli xiaozhi-esp32 © Shenzhen Xinzhi Future Technology Co., Ltd. dan kontributor, lisensi MIT.
Modifikasi Dave Bot © David Setiadi.
