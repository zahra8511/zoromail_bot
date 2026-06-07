# 📬 ZoroMail Telegram Bot

Bot Telegram **temporary email** (email sementara) yang menggunakan API
[ZoroMail](https://zoromail.com/docs.php). Dilengkapi tampilan menarik berbasis
tombol inline, dan dirancang agar mudah dijalankan di **aaPanel**.

## ✨ Fitur

- ✨ Buat alamat email sementara sekali tap
- 📥 Cek inbox & baca isi pesan (teks/HTML, lampiran)
- 🔄 Refresh inbox kapan saja
- 📋 Salin alamat dengan tap (format `code`)
- 🕘 Riwayat email terakhir
- 🗑 Hapus / lepaskan alamat
- 🎨 UI rapi dengan emoji, pemisah, dan tombol inline

## 🧱 Struktur Proyek

```
zoromail_bot/
├── bot.py                # Handler Telegram + entry point
├── zoromail_api.py       # Klien API ZoroMail (semua endpoint di sini)
├── storage.py            # Penyimpanan SQLite (email aktif per user)
├── config.py             # Loader environment (.env)
├── requirements.txt
├── .env.example
├── zoromail-bot.service  # Unit systemd untuk aaPanel
└── README.md
```

---

## ⚙️ 1. Konfigurasi API ZoroMail (PENTING)

Karena kontrak API bisa berbeda, **semua endpoint dikumpulkan di
`zoromail_api.py`** di dalam class `ZoroMailClient` (lihat bagian
`Endpoints — EDIT HERE`). Cocokkan path & parameter berikut dengan
isi `https://zoromail.com/docs.php`:

| Fungsi          | Default path        | Sesuaikan jika berbeda |
|-----------------|---------------------|------------------------|
| Buat email      | `GET /api/create`   | path & nama parameter  |
| Daftar domain   | `GET /api/domains`  | path                   |
| List pesan      | `GET /api/messages` | path & param `email`   |
| Baca 1 pesan    | `GET /api/message`  | path & param `id`      |
| Hapus email     | `GET /api/delete`   | path                   |

Autentikasi diatur lewat `.env`:

- `ZOROMAIL_API_KEY` — isi jika API butuh kunci (kosongkan jika tidak)
- `ZOROMAIL_AUTH_MODE` — `header` atau `query`
- `ZOROMAIL_AUTH_HEADER` / `ZOROMAIL_AUTH_PREFIX` — untuk mode header
- `ZOROMAIL_AUTH_QUERY` — nama parameter untuk mode query

> Parser respons sudah toleran terhadap berbagai bentuk JSON
> (`{"email": ...}`, `{"data": {...}}`, list, dll). Jika `docs.php` memakai
> nama field lain, tambahkan saja di helper `_pick(...)` / `_parse_*`.

---

## 🚀 2. Deploy di aaPanel

### Persiapan
1. Buat bot di [@BotFather](https://t.me/BotFather) → simpan **token**.
2. Pastikan **Python Project Manager** terpasang di aaPanel
   (App Store → cari "Python").

### A. Upload kode
- Upload folder ini ke server, mis. `/www/wwwroot/zoromail_bot`
  (lewat File Manager aaPanel atau `git clone`).

### B. Siapkan environment & dependency
Buka **Terminal** di aaPanel (atau SSH), lalu:

```bash
cd /www/wwwroot/zoromail_bot
python3 -m venv venv
./venv/bin/pip install --upgrade pip
./venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` dan isi minimal `BOT_TOKEN` (serta setelan ZoroMail bila perlu).

### C. Jalankan sebagai service

**Opsi 1 — Python Project Manager (paling mudah):**
1. App Store → Python Project Manager → **Add Project**.
2. Path: `/www/wwwroot/zoromail_bot`, Python versi 3.10+.
3. Startup file / command: `bot.py` (atau `python bot.py`).
4. Framework: pilih **None / Custom**, lalu **Start**.
5. Aktifkan auto-restart agar bot selalu hidup.

**Opsi 2 — systemd (manual, andal):**
```bash
# salin & sesuaikan path/User bila perlu
cp /www/wwwroot/zoromail_bot/zoromail-bot.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now zoromail-bot
systemctl status zoromail-bot      # cek status
journalctl -u zoromail-bot -f      # lihat log realtime
```

**Opsi 3 — Supervisor (jika terpasang di aaPanel):**
- App Store → Supervisor → Add. Command:
  `/www/wwwroot/zoromail_bot/venv/bin/python bot.py`
  dengan run dir `/www/wwwroot/zoromail_bot`.

> Bot ini berjalan dengan **long polling**, jadi **tidak perlu** domain,
> SSL, atau membuka port apa pun. Cukup pastikan server bisa akses internet.

---

## 🧪 3. Uji Lokal

```bash
pip install -r requirements.txt
cp .env.example .env   # isi BOT_TOKEN
python bot.py
```

Lalu buka bot di Telegram dan kirim `/start`.

## 🛠 Perintah Bot

| Perintah  | Fungsi                       |
|-----------|------------------------------|
| `/start`  | Buka menu utama              |
| `/new`    | Buat email sementara baru    |
| `/inbox`  | Lihat pesan masuk            |
| `/help`   | Bantuan                      |

---

## 📝 Catatan
- Endpoint default mengikuti pola umum API temporary-mail. **Wajib** dicocokkan
  dengan `docs.php` agar berfungsi penuh.
- File `.env` dan `*.db` sudah diabaikan oleh `.gitignore`.
