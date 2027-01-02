# Deploy API booking ke Render

Streamlit Community Cloud tidak meneruskan request `/api/...` ke aplikasi, jadi API
dijalankan di Render. UI tetap di Community Cloud. Keduanya memakai kode
(`bbt_v2/main_v5.py`) dan database Supabase yang sama.

Konfigurasi service ada di [`render.yaml`](render.yaml).

## 1. Buat service

1. Push `render.yaml` ke branch `main`.
2. Buka [dashboard Render](https://dashboard.render.com), pilih **New > Blueprint**, lalu
   hubungkan repo ini. Karena repo ada di organisasi GitHub, admin organisasi mungkin perlu
   menyetujui akses Render lebih dulu.
3. Periksa ringkasannya, lalu jalankan **Deploy Blueprint**.

Deploy pertama akan berhasil walaupun secrets belum diisi, tetapi semua endpoint API membalas
`503` sampai langkah 2 selesai.

## 2. Isi secrets

1. Buka service `bbt-booking-api`, lalu **Environment > Secret Files > Add file**.
2. Isi **File name** dengan `secrets.toml` (harus persis sama).
3. Isi **Contents** dengan isi `bbt_v2/.streamlit/secrets.toml` dari komputer Anda. Formatnya:

   ```toml
   [supabase]
   url = "https://xxxx.supabase.co"
   key = "..."

   [admin]
   username = "..."
   password_hash = "..."

   [api]
   key = "..."
   ```

4. Simpan dan deploy ulang.

`[api] key` adalah nilai yang dikirim pemanggil di header `X-API-Key`. Untuk membuat key baru:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Jangan commit `secrets.toml`; file itu sudah ada di `.gitignore`.

## 3. Cek hasilnya

Ganti alamatnya kalau Render memberi nama lain.

```powershell
curl.exe -i -H "X-API-Key: ISI_KEY" "https://bbt-booking-api.onrender.com/api/rooms"
```

```powershell
curl.exe -i -H "X-API-Key: ISI_KEY" "https://bbt-booking-api.onrender.com/api/bookings?limit=5"
```

`/api/rooms` tidak menyentuh database, sedangkan `/api/bookings` memastikan koneksi Supabase.

| Balasan | Arti |
|---|---|
| `200` | Berjalan |
| `401` | `X-API-Key` tidak ada atau tidak sama dengan `[api] key` |
| `503` | Secrets belum terbaca: cek nama file `secrets.toml` dan isinya |
| `502` | Gagal mengakses Supabase: cek `[supabase] url` dan `key`, lalu lihat **Logs** |

## Yang perlu diketahui

- **Plan gratis tidur setelah 15 menit tanpa trafik.** Request berikutnya membangunkannya dalam
  sekitar 1 menit, jadi beri timeout yang cukup di sisi pemanggil. Agar selalu aktif, ganti
  `plan` di `render.yaml` ke plan berbayar.
- **Region tidak bisa diubah** setelah service dibuat.
- **Deploy otomatis:** perubahan di `bbt_v2/` pada branch `main` langsung ter-deploy ke Render.
- **Secrets tersimpan di dua tempat.** Kalau key Supabase diganti, perbarui di Render dan di
  Community Cloud.
- Alamat Render juga menampilkan halaman web booking yang sama.
