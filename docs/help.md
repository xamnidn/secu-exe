# SECU Help — Panduan Pengguna

Berlaku untuk SECU v3.0.0. Profil KDF dan format salt tidak berubah dari
v2.0.0, sehingga password yang dihasilkan tetap identik dengan v2.

## Cara Kerja

SECU adalah **deterministic password generator** — password yang sama selalu
dihasilkan dari input yang sama. Tidak ada password yang disimpan; semua
dihitung ulang setiap kali Anda menekan **Generate**.

### Alur Derivation

```
Master Password + Service Name + Version + [Device Tag]
        │
        ▼
    ServiceNormalizer (NFC + lowercase + Unicode category C/':' guard)
        │
        ▼
    Salt: argon2id$v=19$m=65536,t=3,p=4:{device}:{service}:{version}
        │
        ▼
    Argon2id(master, salt, t=3, m=64 MiB, p=4)
        │
        ▼
    32-byte hash → SHA-256 rejection sampling
        │
        ▼
    Character-class guarantee (minimal 1 char per kelas aktif)
        │
        ▼
    Final password
```

### Komponen Input

| Input | Deskripsi |
|-------|-----------|
| **Master Password** | Frasa rahasia Anda. Jangan pernah membagikannya. |
| **Service / Website** | Nama unik untuk setiap layanan (mis. `google.com`). |
| **VER (Rotation Version)** | Naikkan angka ini saat sebuah situs memaksa Anda ganti password. |
| **Bind to Device** | Centang untuk mengikat password ke mesin tertentu. |
| **Legacy v1.3.0 profile** | Lewat CLI: `python main.py legacy --service <nama>`. Batas CLI: `--version` 1-999, `--length` 8-128. |

Service name dinormalisasi (NFC + lowercase) dan menolak `:` serta semua
karakter Unicode kategori `C` (kontrol, format, zero-width, bidi, surrogate).
Minimal satu kelas karakter harus aktif; semua kelas off ditolak.

## Format Salt

```
v2:     argon2id$v=19$m=65536,t=3,p=4::{service}:{version}
legacy: v1.3.0::{service}:{version}
```

Dengan device binding, `{device}` berisi device tag.

**Peringatan:** Salt yang berbeda → password yang berbeda. Password yang dibuat
sebelum v2 **tidak** sama dengan output v2. Gunakan subcommand `legacy` untuk
meregenerasi password lama, lalu rotasi ke profil v2. Profil Legacy memakai
biaya memori tetap 64 MiB, jadi hanya cocok dengan output v1.3.0 yang dulu
dibuat dengan 64 MiB (selalu di Windows/macOS; di Linux jika RAM tersedia
≥ 512 MiB). Password v1.3.0 dari Linux ber-RAM kecil (32 MiB) tidak bisa
diregenerasi persis.

## Device Bind

Saat **Bind to Device** aktif, SECU menyertakan device tag (64-char hex) ke
dalam salt. Tag disimpan **terenkripsi AES-256-GCM** di
`%APPDATA%/secu/device.json`; kuncinya dibungkus DPAPI (khusus akun Windows
Anda). Menyalin `device.json` saja ke mesin lain tidak cukup.

Tag ini **bukan** kunci kriptografi; ia hanya identifier. Perlindungannya
adalah enkripsi at-rest, bukan kerahasiaan terhadap user yang sama.

Migrasi ke perangkat baru:
`python main.py export-backup --out secu.secubackup`
lalu di perangkat baru
`python main.py import-backup --in secu.secubackup`.
File terenkripsi, hanya bisa dibuka dengan master password. Atau matikan
device bind untuk mode portable.

Aturan keamanan file konfigurasi:

- `device.json` ditulis atomik dengan lock direktori. Jika rusak atau tidak
  terbaca, SECU menolak menimpanya dengan tag baru dan menampilkan error.
- Tag legacy wajib hex lowercase kanonik 64 karakter; tag uppercase/spasi
  ditolak agar salt tidak berubah saat migrasi.
- `import-backup` menyimpan salinan lama ke `device.json.bak` sebelum menimpa.
- `export-backup` menolak master kosong, dialog yang dibatalkan, dan master
  yang ada di daftar password umum. `import-backup` menolak master kosong.
- Jika `argon2-cffi` tidak terpasang, SECU menampilkan error yang jelas dan
  tidak membuat password.

## Karakter Parameters

| Opsi | Karakter |
|------|----------|
| A-Z Uppercase | `ABCDEFGHIJKLMNOPQRSTUVWXYZ` |
| a-z Lowercase | `abcdefghijklmnopqrstuvwxyz` |
| 0-9 Numbers | `0123456789` |
| Symbols | `!@#$%^&*()_+-=[]{}|;:,.<>?/~` |

Total charset maksimum: **90 karakter**. Setiap kelas yang aktif dijamin
muncul minimal satu kali. Jaminan ini hanya memastikan simbol muncul, bukan
berarti semua kebijakan situs menerima simbol tersebut.

Setiap checkbox kelas bersifat on/off utuh. Opsi **Symbols** memakai seluruh
28 simbol di atas atau tidak sama sekali. Subset simbol khusus (misalnya hanya
`!@#`) tidak didukung. Minimal satu kelas harus aktif. Jika situs melarang
sebagian simbol, naikkan VER untuk mendapatkan output lain, atau nonaktifkan
Symbols bila situs tidak mewajibkan simbol.

## Rotasi Password

Jika sebuah situs meminta Anda mengubah password:
1. Naikkan **VER** (Version) sebesar 1.
2. Generate ulang.
3. Update password di situs tersebut.

Version sebelumnya tetap bisa digunakan untuk login lama (jika situs
menyimpan riwayat password).

## Keamanan Clipboard

- Password otomatis terhapus dari clipboard setelah **10 detik**.
- Clipboard ditimpa dengan data acak (48 byte) setelah masa berlaku habis.
- Clipboard juga dibersihkan saat aplikasi ditutup.
- Jika Anda tidak menekan COPY, clipboard **tidak** akan disentuh.

## Parameter Kriptografi

| Parameter | Nilai |
|-----------|-------|
| KDF | Argon2id (`Type.ID`) |
| Time cost | 3 iterasi |
| Memory cost | 64 MiB (tetap) |
| Parallelism | 4 thread |
| Hash length | 32 bytes (256-bit) |
| Ekspansi | SHA-256 + rejection sampling |
| AES | AES-256-GCM (device tag at rest, backup) |
| Profil salt | `argon2id$v=19$m=65536,t=3,p=4` (sama dengan v2) |

## Dependensi dan Build

Dependensi dipin di `requirements.txt` dan `pyproject.toml`:
`argon2-cffi==25.1.0`, `cryptography==49.0.0`, `Pillow==12.2.0`,
`pyperclip==1.11.0`.

Build EXE satu file (PyInstaller 6.22.3):

```bash
pyinstaller --clean --noconfirm --distpath "%USERPROFILE%\Desktop" build.spec
```

Hasil: `SECUV3.exe` (ikon `secu.ico`, tanpa console window). EXE belum
ditandatangani secara digital.

## Tips Penggunaan

1. **Master password yang kuat** — gunakan frasa acak, minimal 4 kata.
   SECU menolak password umum dan memberi peringatan jika lemah.
2. **Service name yang konsisten** — selalu gunakan domain yang sama
   (mis. selalu `google.com`).
3. **Backup device tag** — jika memakai Device Bind, export backup terenkripsi.
4. **Tidak ada koneksi jaringan** — SECU bekerja 100% offline.

## FAQ

**Q: Apa yang terjadi jika saya lupa master password?**
A: Password tidak bisa dipulihkan. Tidak ada server, tidak ada backdoor.

**Q: Apakah password saya aman di clipboard?**
A: Clipboard dibersihkan setelah 10 detik. Namun aplikasi lain di sistem yang
sama tetap bisa membacanya selama periode tersebut.

**Q: Apa bedanya VER dengan version aplikasi?**
A: VER adalah nomor rotasi per-service, bukan versi aplikasi.

**Q: Bagaimana cara migrasi ke perangkat baru?**
A: Portable: cukup ingat master password dan service name. Device-bound:
export/import backup terenkripsi, atau salin `device.json` + `device.key` dari
akun Windows yang sama.
