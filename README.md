# Sygma Data Crawler

Web app untuk crawling data publik **Instagram**, **Facebook**, dan **YouTube**, dengan:
- **Background jobs** — crawling berjalan di thread terpisah, UI menampilkan progress live tanpa memblokir request.
- **Output siap-CMS** — data dinormalisasi ke schema konten yang sama untuk semua platform, bisa langsung dikonsumsi web CMS sebagai "trending content".
- **Keamanan** — validasi filename anti path-traversal, debug mode opt-in, sanitasi XSS di frontend.

## Prerequisites

```bash
pip install -r requirements.txt
```

> **Instagram sekarang memblokir crawling anonim** (profil bisa dibuka, tapi feed
> post dikosongkan atau error `400`). Untuk hasil terbaik, buat file `.env` dari
> `.env.example` dan isi `INSTAGRAM_USERNAME` / `INSTAGRAM_PASSWORD`. `facebook-scraper`
> tidak dipelihara dan sering rusak karena perubahan Meta; crawler tetap jalan dan
> melaporkan error yang jelas bila halaman tidak bisa diakses.

## Menjalankan

```bash
python app.py
# lalu buka http://127.0.0.1:5000
```

Variabel environment opsional:

| Variabel | Fungsi |
|---|---|
| `HOST` | Host bind (default `127.0.0.1`) |
| `PORT` | Port (default `5000`) |
| `FLASK_DEBUG` | Aktifkan debug mode (`1`/`true`). **Jangan** aktifkan di production. |
| `INSTAGRAM_USERNAME` / `INSTAGRAM_PASSWORD` | Login Instagram untuk crawling yang lebih andal (**wajib** — Instagram memblokir akses anonim) |
| `YT_COOKIES_FROM_BROWSER` | Baca cookies YouTube langsung dari browser (`chrome`/`edge`/`firefox`/`brave`/`opera`/`vivaldi`, opsional `:Profile`) |
| `YT_COOKIES_FILE` | Path ke file `cookies.txt` (Netscape format) hasil export ekstensi browser |

App otomatis membaca file `.env` (kalau ada) di samping `app.py`. Salin
`.env.example` → `.env` lalu isi kredensialnya.

## Cookies YouTube (untuk konten terblokir usia/geografis)

Data YouTube publik tidak butuh login. Gunakan cookies hanya bila channel/video
diblokir usia atau geografis. **Pilih salah satu** cara di `.env`:

1. **Baca dari browser terinstall** (termudah, tanpa ekstensi):
   ```env
   YT_COOKIES_FROM_BROWSER=chrome          # atau edge / firefox / brave / opera / vivaldi
   YT_COOKIES_FROM_BROWSER=chrome:Default  # dengan profil tertentu
   ```
   ⚠️ Tutup browser dulu — cookies browser berbasis Chromium tidak bisa dibaca
   saat browser sedang berjalan.

2. **Export file `cookies.txt`** dengan ekstensi *"Get cookies.txt LOCALLY"*
   (Chrome/Firefox/Edge): buka YouTube dalam keadaan login → klik ekstensi →
   Export → simpan sebagai `.txt`, lalu:
   ```env
   YT_COOKIES_FILE=C:\path\ke\cookies.txt
   ```

> 🔒 **Keamanan**: file cookies berisi token sesi aktif — siapa pun yang punya
> file itu dapat login sebagai Anda. Jangan pernah commit, share, atau upload
> `cookies.txt`. Simpan di luar repo (file ini sudah masuk `.gitignore`).

## Cara kerja

1. User memilih platform & target di Dashboard → `POST /api/crawl` → server membuat job (status `queued`) dan menjalankan crawler di **background thread** (maks. 2 crawler berjalan bersamaan).
2. Frontend me-poll `GET /api/jobs/<id>` tiap 1,5 detik → progress bar & pesan status live.
3. Hasil disimpan sebagai CSV di folder `data/` dan muncul di **Data Explorer**.

## API

| Endpoint | Deskripsi |
|---|---|
| `POST /api/crawl` | Mulai job. Body: `{platform, target, max_posts?/pages?/max_videos?}` → `202 {job}` |
| `GET /api/jobs` | Daftar 50 job terbaru |
| `GET /api/jobs/<id>` | Status & progress satu job |
| `GET /api/files` | Daftar file CSV (nama, ukuran, waktu, platform) |
| `GET /api/data/<file>` | Data mentah (columns + rows) |
| `GET /api/content/<file>?limit=` | Konten **normalized** dari satu file |
| `GET /api/content?limit=` | Feed konten normalized gabungan semua file, terurut tanggal |
| `GET /api/download/<file>` | Unduh CSV |

## Schema konten normalized (untuk CMS)

Semua platform dinormalisasi ke satu schema lewat `normalize.py`:

```json
{
  "platform": "instagram",
  "content_id": "DSG6FDmEsG2",
  "author": "bankbri_id",
  "text": "caption postingan...",
  "published_at": "2025-12-11T10:22:44",
  "likes": 1505,
  "comments": 57,
  "shares": 0,
  "views": 152000,
  "engagement": 1562,
  "hashtags": ["BRI", "HUT130BRI"],
  "media_url": "https://...",
  "permalink": "https://www.instagram.com/p/DSG6FDmEsG2/",
  "is_video": false,
  "source_file": "instagram_bankbri_id_20251211_125343.csv"
}
```

Field `views` khusus platform video (YouTube, TikTok, dsb.) — platform lain
otomatis bernilai `0`. `engagement` = likes + comments + shares (konsisten
antar platform, tidak menyertakan views).

Menambah platform baru = buat crawler dengan output record dict + pakai
`normalize.normalize_record()` — sisanya (API, UI, feed) otomatis bekerja.
Contoh lengkap: `youtube_crawler.py` (pakai yt-dlp, tanpa login, metadata
views/likes/comments lengkap).

## Struktur proyek

```
app.py                  # Flask: routes, background job system, security
normalize.py            # Normalisasi record → schema konten CMS-ready
instagram_crawler.py    # Crawler Instagram (instaloader, login opsional)
facebook_crawler.py     # Crawler Facebook (facebook-scraper)
youtube_crawler.py      # Crawler YouTube (yt-dlp, cookies opsional)
data/                   # Hasil crawl (CSV) — otomatis dibuat
templates/  static/     # Frontend
```

## Catatan

- Registry job tersimpan **in-memory** — job hilang saat server restart. Untuk
  skala production, ganti dengan Redis/Celery.
- Crawling platform pihak ketiga dapat melanggar ToS platform tersebut; gunakan
  API resmi (Meta Graph API, Instagram Graph API) untuk kebutuhan komersial.
