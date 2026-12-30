# Ucap — Bicara, bukan mengetik

Ucap adalah aplikasi dikte suara untuk Windows 10/11. Tahan satu tombol pintas, bicara, lalu lepas:
teks yang sudah rapi langsung muncul di posisi kursor, di aplikasi apa pun (WhatsApp, Telegram, Slack,
Teams, Outlook, Word, Chrome, dan lainnya).

Suara Anda dikirim ke Gemini API (Google), yang mengubahnya menjadi teks bersih: tanpa
"eh", "emm", "anu", lengkap dengan tanda baca, dan sesuai gaya tulisan aplikasi tujuan.

---

## Fitur

**Alur utama**
- **Tahan untuk bicara**: tahan `Ctrl+Win` (bisa diganti), bicara, lepas → teks disisipkan.
- **Mode bebas tangan**: ketuk tombol pintas **dua kali** cepat untuk mulai, ketuk **sekali** lagi untuk berhenti.
- **Esc** membatalkan rekaman kapan saja.
- **Bar melayang** kecil di tengah bawah layar aktif: gelombang suara langsung, lalu status "Memproses".
  Bar ini tidak pernah mengambil fokus dari aplikasi Anda.
- Rekaman lebih pendek dari ±0,3 detik atau yang hening diabaikan.
- Rekaman tetap berjalan ±0,3 detik setelah tombol dilepas, supaya kata terakhir tidak terpotong.
- Suara yang pelan dikeraskan otomatis (hingga 8×) sebelum dikirim, supaya kata yang diucapkan pelan tidak
  terlewat. Kata yang kurang jelas tetap ditulis sebagai tebakan terbaik, bukan dibuang.

**Pembersihan otomatis oleh Gemini**
- Transkripsi sesuai bahasa yang diucapkan, termasuk campuran dalam satu kalimat (Otomatis), atau pilih salah satu
  dari 21 bahasa, termasuk **Hokkien Medan** (campur Indonesia/Inggris, ditulis dengan ejaan Latin gaya chat
  Medan: `Wa ai khi pasat, lu ai toe bo?`) dan **Hokkien (aksara Han)** (kata tanpa aksara umum ditulis dalam
  Pe̍h-ōe-jī).
- Mode Otomatis mengenali bahasa apa pun, termasuk bahasa daerah, dan menulis tiap bahasa dengan ejaan bakunya sendiri.
  Untuk Hokkien Medan, aturan dan kosakatanya sama dengan mode Hokkien Medan: hampir 1.000 ejaan di `ucap/hokkien.py`,
  dicocokkan dengan lafal di Wiktionary dan sumber dari Medan. Tanda nada yang lolos dibuang. Ejaan Hokkien Medan tidak
  baku; kata yang ditulis lain dari kebiasaan Anda bisa diajarkan lewat **Betulkan teks** di tab Riwayat.
- **Periksa ulang** (tab Gemini, menyala bawaan): `gemini-transcribe-1`, model khusus suara dari Google, ikut mendengar.
  Kalau kata-katanya sama, hasilnya langsung dipakai. Kalau berbeda, `gemini-3.8-flash` mendengarkan ulang dengan kedua
  versi di depannya. Model suara itu tidak mengenal Hokkien, jadi pada bahasa Hokkien `gemini-3.8-flash` langsung ikut
  mendengar. Bila model kedua lambat atau tidak tersedia, hasil model pertama yang dipakai.
- Tidak ada pengenal suara yang selalu benar. Periksa nama, angka, dan kalimat Hokkien sebelum mengirim hal penting.
- Aksara non-Latin diberi ejaan Latin dalam kurung: Mandarin → Pinyin, Hokkien → Pe̍h-ōe-jī, Jepang → romaji,
  Korea → romanisasi, lainnya → transliterasi umum. Contoh: `我们明天开会。(Wǒmen míngtiān kāihuì.)`.
  Bisa dimatikan di tab Umum. Berlaku juga untuk transkrip dan notulen rapat.
- Menghapus kata pengisi: eh, em, emm, anu, apa namanya, um, uh, like.
- Menambah tanda baca dan huruf kapital.
- Menerapkan koreksi lisan: "jam 5... eh maksudnya jam 6" → "jam 6"; "5, actually 6pm" → "6pm".
- Daftar yang diucapkan menjadi daftar bernomor/berpoin; ucapan panjang dibagi menjadi paragraf.
- Ejaan dari **Kamus pribadi** dipakai persis.
- **Gaya tulisan per aplikasi** (Formal / Santai / Sangat santai).
- Tidak pernah menjawab atau menuruti isi dikte — hanya menuliskannya.

**Menyisipkan teks**
- Clipboard Anda dicadangkan → teks ditempel dengan `Ctrl+V` → clipboard lama dikembalikan.
- Jika menempel tidak bisa (misalnya jendela tujuan berjalan sebagai Administrator), teks tetap ada di
  clipboard dan muncul pemberitahuan: tinggal tekan `Ctrl+V` sendiri.

**Fitur lanjutan**
- **Kamus pribadi**: nama klien, istilah teknis, singkatan. Bisa ditambah langsung dari Riwayat ("Tambah ke kamus").
- **Snippet**: frasa pemicu → isi panjang (tanda tangan email, tautan, alamat, bio). Diganti secara lokal,
  tidak peka huruf besar/kecil maupun tanda baca, baik saat diucapkan sendirian maupun di tengah kalimat.
- **Gaya per aplikasi**: dideteksi dari nama .exe aplikasi yang aktif. Bawaan: aplikasi pesan dan chat kerja =
  Santai, email/dokumen = Formal, plus gaya bawaan untuk aplikasi lain. Semua bisa diubah.
- **Riwayat**: 100 dikte terakhir (waktu, aplikasi, teks) dengan Salin / Sisipkan ulang. Disimpan di
  `%APPDATA%\Ucap\history.json`. Audio **tidak** disimpan, kecuali Anda menyalakan opsinya
  (file .wav di `%APPDATA%\Ucap\audio`, hanya 100 terakhir yang disimpan).

**Fitur tambahan**
- **Mode Perintah**: pilih teks, tahan `Alt+Win` (bisa diganti), ucapkan perintah ("buat lebih singkat",
  "terjemahkan ke Inggris"), lepas → teks terpilih diganti hasilnya.
- **Tempel dikte terakhir**: `Alt+Shift+Z` (bisa diganti) atau menu tray.
- **Perintah "kirim"** (mati bawaan, nyalakan di tab Umum): dikte yang diakhiri "tekan enter" / "press enter" menekan Enter setelah menempel.
- **Mati per aplikasi**: di tab Gaya per aplikasi pilih gaya *Mati* untuk aplikasi tertentu (mis. game).
- **Rapat**: rekam rapat, lalu dapatkan transkrip per pembicara, notulen rinci, dan tanya jawab. Lihat bagian
  [Rapat](#rapat).
- **Betulkan teks** (tab Riwayat): pilih dikte yang salah, dengarkan rekamannya, betulkan teksnya, simpan. Mulai 5
  rekaman, Ucap menyertakan sampai 8 rekaman yang paling banyak salahnya (paling lama 60 detik) sebagai contoh di setiap
  dikte, jadi Gemini mendengar suara Anda dan melihat ejaan Anda. Kosongkan teksnya untuk membatalkan koreksi.
- **Uji akurasi** (di jendela yang sama): Ucap menghitung berapa persen kata yang salah di tiap model dan menawarkan
  model yang paling tepat. 20 rekaman memberi hasil yang lebih bisa dipercaya. Rekaman tersedia bila opsi "Simpan 100
  rekaman audio terakhir" di tab Umum menyala; rekaman yang sudah dibetulkan tidak ikut terhapus.
- **Peringatan tombol bentrok**: tombol pintas yang sama atau saling mencakup ditolak saat direkam, dan
  diberi tanda jika sudah tersimpan seperti itu.
- **Konteks jendela**: judul jendela aktif (mis. nama kontak di WhatsApp, nama file di VS Code) dikirim ke
  Gemini sebagai petunjuk ejaan. Bisa dimatikan di tab Umum.
- **Mode kode**: di editor kode (VS Code, Cursor, JetBrains, Visual Studio, Sublime, Notepad++, Zed) ucapan
  seperti "snake case user id" ditulis `user_id`, "main dot py" ditulis `main.py`.
- **Statistik**: kata hari ini / 7 hari, total, kecepatan rata-rata, hari beruntun.
- **Ekspor/impor pengaturan** (JSON, tanpa kunci API).

**Pengaturan** (klik ikon Ucap di system tray)
Tombol pintas, mikrofon, bahasa ucapan, kunci API Gemini (disimpan di **Windows Credential Manager**,
tidak pernah di file biasa; hingga 10 kunci, tersamar, masing-masing dengan **Uji kunci**), nama model, kamus, snippet, gaya per
aplikasi, jalankan saat Windows mulai, bunyi penanda. Tampilan dalam Bahasa Indonesia, bisa diganti ke English (tombol ID/EN).

---

## Rapat

Mulai dan hentikan dengan `Alt+Shift+M` (bisa diganti), tombol di tab Rapat, atau menu tray. Rapat berikutnya bisa
langsung direkam selagi rapat sebelumnya masih diproses.

**Ditanya otomatis**
- Saat rapat online dimulai, kartu kecil di pojok kanan bawah bertanya apakah rapat mau direkam. Kartu tidak merebut
  fokus, dan hilang setelah dijawab atau saat rapat selesai. Tiap rapat ditanya satu kali.
- Dikenali: Zoom, Google Meet, Microsoft Teams, Webex, Slack, Skype, Lark, Jitsi, dan Whereby, juga panggilan WhatsApp,
  Telegram, dan LINE yang lebih dari satu menit. Rapat tatap muka tidak bisa dikenali; mulai sendiri seperti biasa.
- Untuk ini Ucap melihat tiap 5 detik program mana yang memakai mikrofon dan judul jendela yang terbuka. Ini hanya di
  komputer Anda; tidak ada yang disimpan atau dikirim. Matikan lewat "Tanya mulai rekam saat ada rapat online".

**Ucapan tidak hilang**
- Mikrofon dan suara speaker (peserta online) ditulis ke disk setiap detik. Kalau laptop mati atau Ucap tertutup,
  paling banyak satu detik terakhir yang hilang. Saat Ucap dibuka lagi, klik **Lanjutkan** di tab Rapat.
- Rapat ditranskripsi per bagian sekitar 13 menit, dipotong di saat hening, sudah selagi rapat berjalan. Bagian yang
  gagal dicoba lagi otomatis tiga kali, dan bisa dilanjutkan kapan saja selama audionya masih ada.
- Transkrip menandai bagian tanpa ucapan, bagian yang ucapannya tidak dikenali, dan bagian yang belum diproses.
- Ucap memberi peringatan bila tidak ada suara masuk selama 3 menit, atau bila hampir tidak ada ucapan yang tertangkap.
- Bila headset dipasang atau dicabut di tengah rapat, suara peserta online direkam dari perangkat yang baru. Mikrofon
  ikut dipindahkan Windows bila di tab Umum dipilih "Bawaan Windows".

**Siapa bicara, kapan, dan bahasa apa**
- Suara dibedakan oleh `gemini-transcribe-1` (sampai 8 pembicara, waktu per kata, bahasa tiap giliran bicara). Bila
  model itu tidak tersedia untuk akun Anda, model Gemini umum mengerjakannya.
- Contoh suara tiap orang disertakan di bagian berikutnya, jadi orang yang sama tetap dikenali sepanjang rapat.
- Di rapat online, suara yang masuk lewat mikrofon Anda dikenali sebagai Anda. Isi **Nama Anda** sekali saja.
- Nama peserta lain berasal dari perkenalan diri dan sapaan ("silakan Pak Budi"), dari layar aplikasi rapat, atau dari
  Anda: klik nama di transkrip, dengarkan suaranya, ketik namanya. Nama langsung dipakai di seluruh transkrip dan
  notulen. Nama yang ditebak Ucap diberi tanda "dugaan Ucap, periksa".
- **Ingat suara** (mati bawaan): potongan suara paling lama 8 detik per orang disimpan di komputer ini, supaya orang
  itu dikenali di rapat berikutnya. Minta izin orangnya dulu.
- Hokkien tidak termasuk bahasa yang didukung `gemini-transcribe-1`. Pada bahasa ucapan Otomatis atau Hokkien, model
  Gemini umum mendengarkan ulang dan membetulkan kata-katanya dengan kosakata Hokkien Medan.

**Notulen**
- Peserta, ringkasan, kelanjutan rapat sebelumnya, pembahasan per topik (siapa bilang apa, angka, alasan), keputusan,
  tindak lanjut (penanggung jawab dan tenggat), hal yang belum terjawab, dan saran AI yang terpisah dari kesepakatan.
- Tiap poin diakhiri waktunya. Klik waktu itu untuk membuka transkripnya; klik waktu di transkrip untuk mendengarkan.
- **Kelanjutan rapat sebelumnya** dibuat dari notulen rapat-rapat terdahulu: janji mana yang sudah selesai, belum, atau
  berubah. Periksa bagian ini sebelum membagikan notulen ke orang luar, karena isinya berasal dari rapat lain.

**Tanya**
- Tanyakan rapat yang dipilih atau semua rapat, dan bertanya lanjut. Jawaban menyebut rapat dan menitnya; klik untuk
  membukanya.

Audio rapat disimpan 14 hari (sekitar 22 MB per jam), lalu dihapus otomatis. **Proses ulang dari audio** di menu Lainnya
membuat transkrip dan notulen baru, misalnya setelah mengganti model atau bahasa.

---

## Mendapatkan kunci Gemini API gratis

1. Buka **https://aistudio.google.com/apikey** dan masuk dengan akun Google.
2. Klik **Create API key** (Buat kunci API), lalu salin kuncinya (diawali `AIza…`).
3. Buka Ucap → tab **Gemini** → isi label (mis. `Project A`) dan tempel kunci → **Tambah kunci** → **Uji kunci**.

### Beberapa kunci (hingga 10)

Tingkat gratis Gemini punya batas permintaan **per menit** dan **per hari**, dihitung **per project
Google Cloud** dan per model. Kunci-kunci dari project yang sama berbagi satu kuota, jadi menambah kunci
kedua dari project yang sama tidak membantu. Buat kunci di **project berbeda** milik Anda
(di aistudio.google.com/apikey pilih *Create API key in new project*), lalu tambahkan masing-masing di Ucap.

- Kunci dicoba **berurutan dari atas**; ubah urutan dengan ▲/▼. Centang di kiri menyalakan/mematikan kunci.
- Untuk setiap model, Ucap mencoba setiap kunci aktif. Pindah ke kunci berikutnya **hanya** jika kuota habis
  (429 / RESOURCE_EXHAUSTED). Setelah kuota semua kunci habis untuk model itu, Ucap pindah ke model berikutnya:
  model pilihan → `gemini-3.1-flash-lite` → `gemini-3.5-flash-lite` → `gemini-3.6-flash`
  (yang tidak ada di daftar akun Anda dilewati).
- Jika model sibuk (503 / high demand), tidak ditemukan (404), atau terlalu lambat, Ucap langsung pindah ke
  model berikutnya dengan urutan kunci yang sama.
- Kunci yang ditolak (tidak valid) ditandai **Tidak valid** dan dilewati sampai Anda menekan **Uji kunci** lagi.
- Batas per dikte: maksimal 8 percobaan dan ±30 detik. Jika semuanya gagal, muncul pesan yang jelas dan
  audio disimpan sementara di memori: klik bar melayang atau menu tray **Coba lagi dikte terakhir** untuk
  mencoba sekali lagi (audio tidak ditulis ke disk).

**Ingatan kuota** — supaya tidak membuang permintaan:
- Kuota **harian** habis → pasangan (kunci, model) itu dilewati sampai tengah malam waktu Pasifik
  (America/Los_Angeles, termasuk perubahan musim panas), yaitu saat Google mereset kuota harian.
  Tab Gemini menampilkan jam resetnya dalam waktu lokal Anda.
- Kuota **per menit** habis → jeda sesuai `retryDelay` dari Google, atau 60 detik.
- Status ini disimpan di `%APPDATA%\Ucap\quota.json` (tanpa kunci rahasia), jadi tetap berlaku setelah Ucap
  dibuka ulang. Tab Gemini juga menampilkan jumlah permintaan hari ini per kunci dan model (dihitung di komputer ini).
- Setelah dikte yang memakai kunci/model cadangan, bar melayang menampilkan sebentar
  mis. `via Project B · 3.1-flash-lite`, dan kolom **Via** di Riwayat mencatat kunci + model.

Pengguna versi lama: kunci tunggal yang sudah tersimpan otomatis menjadi kunci #1 berlabel **Utama**.

### Memilih model

- Model bawaan: **`gemini-3.5-flash-lite`** — tercepat untuk dikte (±1 detik per permintaan).
- Daftar model di tab Gemini diambil langsung dari akun Anda (tombol **Muat ulang daftar**, juga diperbarui
  saat **Uji kunci**). Hanya model teks yang ditampilkan, urut: flash-lite → flash → pro, versi terbaru dulu.
  Daftar disimpan, jadi tetap ada saat offline. Jika daftar gagal dimuat, dipakai daftar cadangan:
  `gemini-3.5-flash-lite`, `gemini-3.6-flash`, `gemini-3.1-flash-lite`.
- Anda juga bisa mengetik nama model sendiri.
- **Periksa ulang** memakai 2 sampai 3 permintaan per dikte dan bisa beberapa detik lebih lama. Dengan kunci berbayar,
  `gemini-3.8-flash` lebih mahal daripada flash-lite; matikan kotaknya bila biaya lebih penting daripada ketelitian.
- **Uji kunci** memeriksa kunci (daftar model) lalu mengirim satu permintaan kecil ke model yang dipilih,
  dan menampilkan waktu jawabnya. Model yang lebih besar (mis. `gemini-3.8-flash`) bisa jauh lebih lambat
  atau sering "sibuk". Daftar model diambil dari kunci valid pertama.
- Urutan cadangan model dijelaskan di bagian *Beberapa kunci* di atas.
- Nama model lama (`gemini-flash-latest`, `gemini-flash-lite-latest`, `gemini-2.5-flash`,
  `gemini-2.5-flash-lite`) sudah tidak tersedia untuk pengguna baru; pengaturan lama otomatis dipindah ke
  model bawaan.

---

## Menjalankan

Butuh **Python 3.11** (centang "Add Python to PATH" saat memasang).

Klik dua kali **`run.bat`**. Pertama kali, skrip ini membuat folder `.venv`, memasang paket yang
dibutuhkan, lalu menjalankan Ucap. Ikon Ucap (gelembung oranye) muncul di system tray, di pojok kanan bawah.

Menjalankan tes (opsional):

```
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q tests
```

## Membuat file .exe

Klik dua kali **`build_exe.bat`**. Skrip ini memasang PyInstaller, menjalankan tes, lalu membuat
**`dist\Ucap.exe`** — satu file, tanpa jendela konsol. File ini bisa disalin ke komputer lain tanpa Python.

### Pembaruan lewat GitHub Releases

Saat dibuka, Ucap memeriksa rilis terbaru di GitHub (sekali per start). Jika ada versi lebih baru, muncul
pemberitahuan dan menu tray **Unduh Ucap x.y.z…** membuka halaman rilis di browser. Ucap **tidak** mengunduh
atau menjalankan file sendiri; Anda yang mengunduh dan mengganti `Ucap.exe`. Bisa dimatikan di tab Umum.

Merilis versi baru:
1. Isi `UPDATE_REPO` di `ucap/updater.py` dengan `pemilik/nama-repo` (sekali saja).
2. Naikkan `__version__` di `ucap/__init__.py`, lalu jalankan `build_exe.bat`.
3. Buat rilis dengan tag yang sama (mis. `v1.2.0`) dan lampirkan `dist\Ucap.exe`:
   `gh release create v1.2.0 dist\Ucap.exe --title "Ucap 1.2.0" --notes "..."`

---

## Mengatasi masalah

**Mikrofon tidak terdengar / "Mikrofon sedang dipakai"**
- Buka *Settings → Privacy & security → Microphone*. Nyalakan **Microphone access** dan
  **Let desktop apps access your microphone**.
- Tutup aplikasi lain yang mungkin memakai mikrofon secara eksklusif (aplikasi rapat, perekam).
- Pilih mikrofon yang benar di Ucap → tab Umum → Mikrofon.

**Tombol pintas tidak bereaksi**
- Ucap memakai *keyboard hook* global. Beberapa antivirus menganggap ini mencurigakan (karena mirip
  keylogger) dan memblokirnya. Tambahkan Ucap (atau `Ucap.exe` / folder proyek) ke daftar pengecualian antivirus.
  Ucap tidak menyimpan atau mengirim apa pun yang Anda ketik — hook hanya memantau tombol pintas.
- Pastikan kombinasi tidak dipakai aplikasi lain. Ganti lewat tab Umum → **Rekam tombol…**.
- Hanya satu Ucap yang bisa berjalan pada satu waktu.

**Teks tidak tertempel di aplikasi tertentu**
- Windows melarang aplikasi biasa mengirim tombol ke jendela yang berjalan **sebagai Administrator**
  (misalnya Command Prompt atau Task Manager yang dibuka "Run as administrator"). Ucap mendeteksinya dan
  meninggalkan teks di clipboard — tekan `Ctrl+V` sendiri. Atau jalankan Ucap sebagai Administrator juga.
- Beberapa aplikasi (game, remote desktop) menolak tempel dari `Ctrl+V`. Teksnya ada di Riwayat untuk disalin.

**Menu Start terbuka saat melepas tombol**
- Ucap mengirim satu tombol "kosong" agar menu Start tidak terbuka. Jika masih terjadi, ganti tombol pintas
  (misalnya `Ctrl+Alt` atau `Right Ctrl`).

**"Tidak ada koneksi internet ke Gemini"**
- Ucap butuh internet untuk mengirim audio ke Gemini. Periksa koneksi, proxy, atau firewall kantor.

**"Kunci API Gemini tidak valid" / "Model tidak ditemukan"**
- Salin ulang kunci dari aistudio.google.com/apikey, simpan, lalu klik **Uji kunci**.
- Kembalikan nama model ke `gemini-3.5-flash-lite`, atau klik **Muat ulang daftar** dan pilih dari daftar.

**"Gemini sedang sibuk atau terlalu lambat"**
- Model sedang ramai (503 / high demand). Ucap sudah mencoba satu model cadangan; tunggu sebentar, atau pilih
  model flash-lite yang lebih ringan.

---

## Privasi

- Kunci API hanya disimpan di Windows Credential Manager (layanan "Ucap", satu entri per kunci).
  Label, urutan dan status kunci ada di `settings.json`; kunci rahasia tidak pernah ditulis ke pengaturan,
  log, riwayat, atau `quota.json`.
- Audio dikte dikirim ke Google Gemini untuk diproses dan tidak disimpan di komputer, kecuali Anda menyalakan opsinya.
  Rekaman yang Anda betulkan ikut dikirim lagi sebagai contoh di dikte berikutnya.
- **Kunci gratis dan berbayar berbeda.** Dengan kunci gratis, Google boleh memakai isi yang dikirim (dikte, audio dan
  tangkapan layar rapat) untuk mengembangkan produknya. Dengan kunci berbayar tidak. Lihat
  https://aistudio.google.com/docs/pricing. Untuk rapat rahasia, pakai kunci berbayar.
- Rapat: audio dan tangkapan layar jendela panggilan (setiap 15 detik, hanya bila judul jendelanya menunjukkan
  panggilan) ditulis ke `%APPDATA%\Ucap\meetings`. Tangkapan layar hanya dikirim untuk pembicara yang belum bernama,
  lalu dihapus. Jendela lain yang menutupi jendela rapat ikut tertangkap. Audio dihapus setelah 14 hari, atau begitu
  notulen selesai bila "Simpan audio rapat" dimatikan. Menghapus rapat juga menghapus audionya.
- Suara yang Anda minta diingat ada di `%APPDATA%\Ucap\voices` dan ikut dikirim ke Gemini bersama rapat berikutnya.
  Hapus lewat **Beri nama pembicara**.
- Minta izin peserta sebelum merekam rapat.
- Pengaturan dan riwayat ada di `%APPDATA%\Ucap`. Hapus folder itu untuk mengatur ulang.

## Struktur kode

| Modul | Isi |
|---|---|
| `ucap/audio.py` | Rekam mikrofon dan suara speaker, deteksi hening/terlalu pendek, pencampuran untuk rapat |
| `ucap/mp3.py` | MP3 dengan encoder bawaan Windows |
| `ucap/meeting_audio.py` | Audio satu rapat di disk: tulis per detik, potong, cari saat hening |
| `ucap/calls.py` | Mengenali rapat online yang baru dimulai |
| `ucap/meeting_session.py` | Satu rapat dari rekaman sampai notulen; bisa dilanjutkan setelah terputus |
| `ucap/transcriber.py` | Suara → giliran bicara (pembicara, waktu, bahasa, teks) |
| `ucap/speakers.py` | Mengenali suara Anda, contoh suara antar bagian, suara yang diingat |
| `ucap/meetings.py` | Rapat tersimpan, prompt notulen dan tanya jawab |
| `ucap/accuracy.py` | Koreksi pengguna: contoh untuk dikte berikutnya dan uji akurasi model |
| `ucap/hokkien.py` | Ejaan dan kosakata Hokkien Medan |
| `ucap/dictation.py` | Satu dikte didengar dua model; yang berbeda diputuskan model yang lebih kuat |
| `ucap/player.py` | Memutar potongan audio |
| `ucap/hotkey.py` | Mesin status tahan / ketuk-dua-kali / Esc + hook keyboard global |
| `ucap/gemini_client.py` | Prompt sistem, strategi kunci → model per dikte, pemetaan pesan galat |
| `ucap/keypool.py` | Daftar kunci, ingatan kuota (reset tengah malam Pasifik), hitungan permintaan |
| `ucap/snippets.py` | Pembersihan keluaran + ekspansi snippet |
| `ucap/inserter.py` | Cadangkan clipboard → Ctrl+V → kembalikan; deteksi jendela admin |
| `ucap/styles.py` | Gaya per aplikasi dan deteksi aplikasi aktif |
| `ucap/storage.py` | Pengaturan, riwayat, kunci API (keyring), jalankan saat Windows mulai |
| `ucap/ui/` | Bar melayang, jendela pengaturan, ikon tray, tema |
| `tests/` | Tes pytest (Gemini di-mock) |
