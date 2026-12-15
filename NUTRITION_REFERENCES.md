# NUTRITION & CLINICAL REFERENCES - NUTRILIFE AI

Seluruh rumus perhitungan energi, makronutrien, ambang batas risiko gizi, dan pemetaan indikator kesehatan pada `nutrilife/health.py`, `nutrilife/rules.py`, dan `nutrilife/fitness.py` merujuk pada pedoman ilmiah dan standar kesehatan masyarakat berikut.

| Domain | Rumus / Ambang di Aplikasi | Referensi | Kelompok Pengguna & Keterbatasan |
|---|---|---|---|
| **IMT / BMI** | `BB (kg) / TB (m)^2`; Kurus <18,5; Normal 18,5-25,0; Gemuk 25,1-27,0; Obesitas >27,0 | Kemenkes RI (P2PTM / Pedoman Gizi Seimbang) | Dewasa Indonesia (>=18 th). Tidak membedakan massa otot vs lemak; remaja <18 th memerlukan Z-score WHO/Kemenkes. |
| **BMR Dewasa** | Mifflin-St Jeor: `10*BB + 6.25*TB - 5*Usia + (+5 pria / -161 wanita)` | Mifflin MD et al., *Am J Clin Nutr* 1990;51(2):241-247 | Dewasa sehat. Tidak diterapkan untuk diet defisit pada <18 th, ibu hamil, menyusui, atau penyakit ginjal/jantung berat. |
| **TDEE** | `BMR x faktor aktivitas (1,2 - 1,9)` | FAO/WHO/UNU & Mifflin-St Jeor activity factors | Estimasi populasi; kebutuhan individu dapat berbeda +/- 10-15%. |
| **EER Remaja (<18 th)** | Mode edukasi berdasarkan rentang AKG (1.900-2.650 kkal) tanpa defisit diet | Permenkes RI No. 28 Tahun 2019 (Angka Kecukupan Gizi) | Edukasi umum; pertumbuhan remaja wajib dikonsultasikan ke dokter anak/ahli gizi. |
| **Makronutrien & Serat** | Protein 0,9-1,8 g/kg (maks 35% energi; 0,8 g/kg pada ginjal kronis); Lemak 20-27%; Serat 14 g / 1.000 kkal | Kemenkes RI PMK 28/2019; ISSN Position Stand on Protein; AMDR IOM | Total energi makro dikunci agar konsisten dengan target kalori harian. |
| **Gula Bebas / Tambahan** | Maks <= 10% kalori (<= 50 g/hari); <= 25 g/hari untuk diabetes/prediabetes | WHO Guideline: *Sugars Intake for Adults and Children* (2015); Kemenkes RI G4G1L5 | Membedakan gula tambahan (`added_sugar`) dengan gula total bila data sumber tersedia. |
| **Natrium** | Maks 2.000 mg/hari (~5 g garam); <= 1.500 mg/hari untuk hipertensi/jantung/ginjal | WHO Guideline: *Sodium Intake for Adults and Children* (2012); AHA | Kandungan natrium masakan rumah/warung sangat bervariasi tergantung takaran bumbu. |
| **Lemak Jenuh** | Maks 10% energi; <= 7% energi untuk kolesterol tinggi / penyakit jantung | WHO SFA Guideline; AHA / PERKI | Kolesterol darah juga dipengaruhi faktor genetik dan pola makan menyeluruh. |
| **Cairan** | `35 ml/kg BB` (+500 ml bila rutin latihan gym; rentang aman 1.200-5.000 ml) | Kemenkes RI & ACSM Exercise Fluid Replacement | Pasien gagal ginjal/jantung dengan restriksi cairan WAJIB mengikuti batas dokter. |
| **Tekanan Darah** | Normal <120/80; Meningkat 120-129/<80; HT Tahap 1 >=130/80; HT Tahap 2 >=140/90; Krisis >=180/120 (darurat) | ACC/AHA 2017 High Blood Pressure Guideline & Konsensus InaSH | Hanya pemetaan angka acuan, bukan diagnosis hipertensi. |
| **Gula Darah** | Puasa: <100 normal, 100-125 prediabetes, >=126 diabetes; 2JPP: <140 normal, 140-199 terganggu, >=200 tinggi; Hipoglikemia <70 (darurat); >=300 (darurat) | PERKENI 2021 & ADA Standards of Medical Care | Membutuhkan konfirmasi pemeriksaan laboratorium medis oleh dokter. |
| **Profil Lipid** | Kolesterol total <200 / 200-239 / >=240; LDL <130 / 130-159 / >=160; HDL >=40 (P) / >=50 (W); TG <150 / 150-199 / >=200 mg/dL | NCEP ATP III & PERKI Dislipidemia | Penilaian risiko kardiovaskular menyeluruh dilakukan oleh dokter. |
| **Lingkar Pinggang** | Batas normal Asia-Pasifik: <= 90 cm (laki-laki), <= 80 cm (perempuan) | Kemenkes RI & WHO Asia-Pacific Cutoff | Indikator skrining obesitas sentral. |
| **Aktivitas (MET)** | `MET x BB (kg) x durasi (jam) x faktor intensitas` (anti-double-counting terhadap TDEE) | Ainsworth BE et al., *Compendium of Physical Activities* (2011) | Nilai pembakaran selalu berlabel estimasi. |
| **Alergen & Kontaminasi** | Blokir keras alergen utama; peringatan / blokir ketat pada potensi kontaminasi silang & data tak lengkap | Codex Alimentarius & Peraturan BPOM RI tentang Pelabelan Pangan Olahan | Aplikasi tidak pernah menjamin keamanan alergi 100%. |
