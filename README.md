# 9RouterTray

Monitor pemakaian token **9Router** harian langsung dari system tray Windows.

Ikon baterai di tray terisi sesuai target token harian, tooltip dan menu menampilkan ringkasan pemakaian, dan seluruh riwayat hari ini bisa diekspor ke file teks. Semua data dibaca **read-only** dari database SQLite lokal 9Router — tanpa server, tanpa API, tanpa koneksi internet.

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Platform](https://img.shields.io/badge/platform-Windows-0078D4)
![Dependencies](https://img.shields.io/badge/dependencies-pystray%20%2B%20Pillow-green)
![Network](https://img.shields.io/badge/network-none-lightgrey)

---

## Fitur

- **Ikon progres harian** — baterai 64×64 yang terisi sesuai persentase target token. Hijau di bawah 70%, kuning 70–89%, merah 90% ke atas.
- **Tooltip ringkas** — jumlah request, token terpakai vs target, dan persentase, langsung dari hover ikon.
- **Menu lengkap** — token hari ini, jumlah request, waktu update terakhir, 10 request terbaru, dan pesan error bila database gagal dibaca.
- **Log harian** — ekspor seluruh pemakaian hari ini ke `logs/log-YYYY-MM-DD.txt` (waktu, provider, model, token, biaya, status) dan buka otomatis di editor default.
- **Refresh otomatis** — worker thread membaca database tiap 60 detik (bisa diubah), plus item **Refresh sekarang**.
- **Mulai saat login** — daftarkan diri ke registry `HKCU\...\Run` lewat menu, tanpa file startup tambahan.
- **Satu instance** — named mutex mencegah ikon tray ganda saat script dijalankan dua kali.
- **Privasi penuh** — koneksi SQLite dibuka dengan `mode=ro`, tidak ada request jaringan sama sekali.

## Pratinjau menu

```
9Router
Token hari ini: 3.593.915 / 5.000.000 (71%)
Request: 41
Update 22:01
──────────────────────────────
Log terbaru                 ▸  22:00  TokenRouter  deepseek-v4.1   154.789 tok
Buka log lengkap               21:59  TokenRouter  deepseek-v4.1   154.121 tok
──────────────────────────────
Refresh sekarang
Mulai saat login            ✓
Keluar
```

| Pemakaian hari ini | Warna isi ikon |
| ------------------ | -------------- |
| < 70%              | 🟢 hijau       |
| 70% – 89%          | 🟡 kuning      |
| ≥ 90%              | 🔴 merah       |

## Cara kerja

```mermaid
flowchart LR
    A["9Router (aplikasi lokal)"] -->|menulis| B[("data.sqlite<br/>%APPDATA%\\9router\\db")]
    B -->|"SELECT read-only<br/>usageHistory"| C["worker thread<br/>tiap 60 detik"]
    C -->|"req, tokens, logs"| D["state"]
    D --> E["ikon tray + tooltip + menu"]
    E -->|"Refresh sekarang"| C
    E -->|"Buka log lengkap"| F["logs/log-YYYY-MM-DD.txt"]
    G["Mulai saat login"] -->|"HKCU\\...\\Run"| H["pythonw 9router_tray.py"]
```

Alur detail:

1. **Start** — `main()` membuat named mutex `9RouterUsageTrayMutex`. Jika sudah ada instance lain, proses baru langsung keluar.
2. **Ikon awal** — tray dibuat dengan ikon kosong dan tooltip "memuat…", lalu worker thread dijalankan sebagai daemon.
3. **Baca database** — `fetch()` menghitung awal hari menurut zona waktu lokal, mengonversinya ke UTC (9Router menyimpan timestamp UTC), lalu menjalankan satu query agregat (`count`, `sum(promptTokens + completionTokens)`) dan satu query 12 request terbaru.
4. **Render** — `refresh()` menyimpan hasil ke `state`, memperbarui ikon, tooltip, dan menu. Semua label UI memakai format Indonesia (`3.593.915`, `3,59 jt`).
5. **Loop** — worker menunggu `INTERVAL` detik atau sinyal `wake` dari item **Refresh sekarang**, lalu mengulang langkah 3–4.
6. **Log** — item **Buka log lengkap** memanggil `write_log()`: 500 request terakhir hari ini ditulis ke `logs/log-YYYY-MM-DD.txt` lalu dibuka dengan `os.startfile()`.
7. **Autostart** — item **Mulai saat login** menulis/menghapus value `9RouterUsageTray` di registry yang menunjuk ke `pythonw.exe` + path script. Status centang dibaca ulang dari registry setiap menu dibuka.

### Query yang dipakai

```sql
select count(*),
       coalesce(sum(coalesce(promptTokens, 0) + coalesce(completionTokens, 0)), 0)
from usageHistory
where timestamp >= ?;   -- awal hari lokal dalam format UTC ISO-8601
```

```sql
select h.timestamp, coalesce(c.name, h.provider), h.model,
       coalesce(h.promptTokens, 0) + coalesce(h.completionTokens, 0),
       coalesce(h.cost, 0), coalesce(h.status, '')
from usageHistory h
left join providerConnections c on c.id = h.connectionId
where h.timestamp >= ?
order by h.timestamp desc
limit ?;
```

Kolom yang dibaca: `usageHistory.timestamp`, `provider`, `model`, `promptTokens`, `completionTokens`, `cost`, `status`, `connectionId`, serta `providerConnections.id` dan `name`.

## Instalasi

### Prasyarat

- Windows 10 / 11
- Python 3.10 atau lebih baru ([python.org](https://www.python.org/downloads/), centang **Add python.exe to PATH**)
- 9Router sudah terpasang dan pernah dipakai, sehingga file `%APPDATA%\9router\db\data.sqlite` ada

### Langkah

```powershell
git clone https://github.com/nflfataa/9RouterTray.git
cd 9RouterTray
py -m pip install -r requirements.txt
```

Tanpa Git: unduh **Code → Download ZIP**, ekstrak, lalu jalankan perintah `pip` di folder hasil ekstrak.

### Menjalankan

```powershell
pyw 9router_tray.py
```

atau klik dua kali `run.cmd`. Keduanya memakai `pythonw.exe` sehingga tidak ada jendela konsol yang tertinggal.

Ikon akan muncul di area notification. Jika tersembunyi, buka panah **^** di taskbar dan seret ikonnya ke tray.

### Mulai otomatis saat login

Klik kanan ikon → **Mulai saat login**. Centang akan muncul dan value `9RouterUsageTray` ditambahkan ke:

```
HKCU\Software\Microsoft\Windows\CurrentVersion\Run
```

Untuk mematikan, klik item yang sama sekali lagi.

## Konfigurasi

Semua konfigurasi lewat environment variable, dibaca saat proses dimulai.

| Variabel                | Default   | Fungsi                                             |
| ----------------------- | --------- | -------------------------------------------------- |
| `ROUTER_TRAY_INTERVAL`  | `60`      | Interval refresh otomatis, dalam detik              |
| `ROUTER_TRAY_TOKEN_GOAL`| `5000000` | Target token harian untuk menghitung persentase     |

Set permanen untuk user saat ini (berlaku setelah restart / login ulang):

```powershell
setx ROUTER_TRAY_TOKEN_GOAL 8000000
setx ROUTER_TRAY_INTERVAL 30
```

### Mode command line

| Perintah                        | Fungsi                                                        |
| ------------------------------- | ------------------------------------------------------------- |
| `py 9router_tray.py --once`     | Cetak ringkasan hari ini (`req`, `tokens`, `logs`) lalu keluar |
| `py 9router_tray.py --log`      | Tulis file log harian tanpa membukanya                        |
| `py 9router_tray.py`            | Jalankan tray                                                  |

Contoh:

```text
$ py 9router_tray.py --once
req=41 tokens=3593915 logs=12
```

### Format log

```text
9Router usage log - 2026-11-29
Requests: 41 | Tokens: 3593915 | Target: 5000000 | 71%

22:00:16  TokenRouter       deepseek/deepseek-v4.1-flash-1017-free          154,789 tok  $0.004571  ok
21:59:33  TokenRouter       deepseek/deepseek-v4.1-flash-1017-free          154,121 tok  $0.004663  ok
```

File ditulis dengan encoding UTF-8 BOM agar rapi saat dibuka di Notepad lama.

## Troubleshooting

| Gejala | Penyebab & solusi |
| ------ | ----------------- |
| Tooltip "gagal baca database", menu menampilkan `OperationalError: unable to open database file` | 9Router belum pernah dijalankan atau lokasi database berbeda. Cek keberadaan `%APPDATA%\9router\db\data.sqlite`. |
| `ModuleNotFoundError: pystray` / `PIL` | Dependensi belum terpasang. Jalankan `py -m pip install -r requirements.txt`. |
| Ikon tidak terlihat | Buka panel ikon tersembunyi (**^**) lalu seret ikon 9Router ke tray. |
| Token selalu 0 | Belum ada pemakaian sejak tengah malam waktu lokal, atau target terlalu besar. Cek dengan `--once`. |
| Ikon muncul dua kali | Instance lama masih berjalan. Keluar lewat menu, lalu jalankan ulang; mutex mencegah duplikat pada peluncuran berikutnya. |
| Autostart tidak jalan setelah pindah folder | Path di registry menunjuk lokasi lama. Matikan lalu nyalakan lagi **Mulai saat login**. |

## Struktur proyek

```text
9RouterTray/
├─ 9router_tray.py     # seluruh aplikasi: reader, tray, log, autostart
├─ run.cmd             # launcher pythonw tanpa konsol
├─ requirements.txt    # pystray, Pillow
├─ README.md
└─ logs/               # dibuat saat runtime, tidak di-commit
   └─ log-YYYY-MM-DD.txt
```

## Catatan privasi

- Database dibuka melalui URI `file:...?mode=ro`, jadi 9RouterTray tidak pernah menulis ke database 9Router.
- Tidak ada telemetri, tidak ada panggilan jaringan.
- File log hanya tersimpan lokal di folder `logs/` dan tidak di-commit (lihat `.gitignore`).
