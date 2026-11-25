# LAPORAN BAGIAN 1: INVESTIGASI ROOT CAUSE HALUSINASI TOPONIM MAYOR

## 1. Reproduksi Persis 3 Kasus Halusinasi Mayor

### Kasus A & B: Article #26 (Bangkok -> 'Guangzhou', Chao Phraya -> 'Yangtze River')
**URL:** https://www.matichon.co.th/local/news_5491653

**Teks Thai Asli (Chunk #1):**
```text
กทม.เตือน! 11 ชุมชนนอกแนวคันกั้น ระดมเจ้าหน้าที่จ้อง น้ำทะเลหนุน 6-12 ธ.ค.นี้ เมื่อวันที่ 6 ธันวาคม ที่กรุงเทพมหานคร ประกาศแจ้งเตือนประชาชน 11 ชุมชนนอกแนวคันกั้นน้ำเฝ้าระวังใกล้ชิด พร้อมสั่งการหลายพื้นที่เขต ให้ระดมกำลังเจ้าหน้าที่เฝ้าระวัง และช่วยเหลือประชาชนเหตุน้ำทะเลหนุน สืบเนื่องข้อมูลจากสำนักการระบายน้ำระบุว่า กรุงเทพมหานครมี 11 ชุมชน นอกแนวคันป้องกันน้ำท่วมริมแม่น้ำเจ้าพระยา คลองบางกอกน้อย และคลองมหาสวัสดิ์ ครอบคลุมพื้นที่ 6 เขต ได้แก่ ดุสิต พระนคร บางคอแหลม ยานนาวา บางกอกน้อย และคลองสาน รวมทั้งสิ้น 320 หลังคาเรือน ประชากรราว 1,070 คน ซึ่งเป็นพื้นที่ตลิ่งต่ำ และมีโอกาสได้รับผลกระทบโดยตรงหากระดับน้ำเพิ่มสูงขึ้น จึงแจ้งเตือนประชาชน เฝ้าระวังระดับน้ำในแม่น้ำเจ้าพระยา จากน้ำทะเลหนุน อย่างใกล้ชิด
```

**Output NLLB Mentah Sebelum Proteksi (Lolos ke Dataset Sebelumnya):**
```text
This 6 December in Guangzhou has issued a public warning to 11 communities outside the flood control line to keep vigil nearby, ordering several areas in the provinces to increase the number of officers to monitor and rescue people due to the floods Investigating information from the Department of Water Supply, it was determined that Guangzhou Metropolitan Municipality has eleven communities out of the line of flood protection along the Yangtze River, the Kongkong River and the Lam Bet Canal River have been warned, covering an area of 6 districts.
```

**Bukti Konkret Halusinasi:**
- `ที่กรุงเทพมหานคร` diterjemahkan menjadi `"in Guangzhou"` (muncul 2x di chunk 1).
- `ริมแม่น้ำเจ้าพระยา` diterjemahkan menjadi `"along the Yangtze River"`.
- `กทม.` di chunk 2 diterjemahkan menjadi `"Guangdong area"`.

---

### Kasus C: Article #510 (Mekong Basin: Luang Prabang / Chiang Khan / Vientiane / Nong Khai)
**URL:** https://www.matichon.co.th/region/news_4789017

**Teks Thai Asli (Chunk #1):**
```text
น้ำโขงหลวงพระบาง เชียงคาน เวียงจันทน์ หนองคาย เกินระดับท่วมแล้ว ชี้อ่วมถึง 18 ก.ย. เมื่อวันที่ 13 กันยายน คณะกรรมาธิการแม่น้ำโขง (Mekong River Commission : MRC) เปิดเผยว่า ระดับน้ำโขงที่สถานีหลวงพระบางยังคงอยู่ที่ระดับ 1 เมตร เหนือระดับเตือนภัยน้ำท่วม ส่วนสถานีเชียงคาน เวียงจันทน์ และหนองคาย ขณะนี้ถึงระดับน้ำท่วมแล้ว ณ เวลา 09.30 น. ของวันนี้ (13 กันยายน 2567) ระดับน้ำที่สถานีหลวงพระบาง เชียงคาน เวียงจันทน์ และหนองคาย มีรายละเอียดดังนี้ 1.หลวงพระบาง : ระดับน้ำอยู่ที่ 19.02 เมตร ซึ่งสูงกว่าระดับน้ำท่วม 1.02 เมตร 2.เชียงคาน : ระดับน้ำอยู่ที่ 16.29 เมตร ซึ่งสูงกว่าระดับน้ำท่วม 0.29 เมตร 3.เวียงจันทน์ : ระดับน้ำอยู่ที่ 12.57 เมตร ซึ่งสูงกว่าระดับน้ำท่วม 0.27 เมตร 4.หนองคาย : ระดับน้ำอยู่ที่ 13.10 เมตร ซึ่งสูงกว่าระดับน้ำท่วม 0.9 เมตร
```

**Output NLLB Mentah Sebelum Proteksi (Lolos ke Dataset Sebelumnya):**
```text
The Mekong River Commission (MRC) has revealed that the water level at the Mekong Station remains at 1 meter above the flood warning level, while the stations at Shenzhen, Wenzhou and Yantai have now reached the combined water level as of 9:30 a.m.
```

**Bukti Konkret Halusinasi:**
- `น้ำโขงหลวงพระบาง` di judul $\rightarrow$ `"The foothills of the Himalayan Mountains"`.
- `สถานีเชียงคาน` (Amphoe Chiang Khan, Loei Province, Thailand) $\rightarrow$ `"stations at Shenzhen"`.
- `เวียงจันทน์` (Vientiane, Ibukota Laos) $\rightarrow$ `"Wenzhou"`.
- `หนองคาย` (Nong Khai Province, Thailand) $\rightarrow$ `"Yantai"` dan `"GuangKai"`.

---

## 2. Analisis Akar Masalah (Root Cause Breakdown)

1. **Tokenisasi SentencePiece BPE Tanpa Spasi:**
   - Karakter bahasa Thai tidak memiliki pemisah spasi antar-kata. String `ที่กรุงเทพมหานคร` dan `ริมแม่น้ำเจ้าพระยา` dipecah oleh tokenizer BPE NLLB menjadi subword acak (`_ที่`, `กรุง`, `เทพ`, `มหา`, `นคร`) yang merusak batasan semantic kata.
2. **Bias Korpus Pelatihan Multilingual NLLB-200:**
   - Pada teks bertema bencana air/banjir (*flood context*), probabilitas decoder NLLB terdistorsi berat oleh dataset banjir masif berbahasa Mandarin dan Hindi (yang mendominasi data latihan CCMatrix mC4). Akibatnya, token terjemahan melompat ke entitas sungai dan kota paling umum di korpus pelatihannya (`Guangzhou`, `Yangtze`, `Shenzhen`, `Wenzhou`, `Chennai`).
3. **Mekanisme Perambatan Error ke Knowledge Graph:**
   - Walaupun Track 1 berhasil menangkap `Bangkok` dan `Chao Phraya River` dari teks Thai asli, teks terjemahan Inggris `content_en` tetap mengandung kata `Guangzhou` dan `Yangtze River`.
   - Model BERT NER (Track 2) membaca `content_en`, menandai `Guangzhou` sebagai `LOC`, lalu pada tahap Track 3 Fusi, `Guangzhou` dimasukkan sebagai `GENERAL_LOCATION` mandiri.
   - Pada tahap Geocoding, query `Guangzhou, Thailand` mencari ke OpenStreetMap dan Nominatim mengembalikan titik koordinat di China!

## 3. Pengecekan Gazetteer Track 1

- `กรุงเทพมหานคร` dan `กรุงเทพฯ` **SUDAH ADA** di `THAI_PROVINCES_GAZETTEER`.
- `แม่น้ำเจ้าพระยา` dan `เจ้าพระยา` **SUDAH ADA** di `KNOWN_ADMIN_GAZETTEER`.
- **Kesimpulan:** Masalah bukan pada gap kamus Track 1, melainkan **NMT Decoder Leakage** di mana model translasi NLLB mengubah teks Inggris secara mandiri sebelum diekstraksi oleh Track 2.
