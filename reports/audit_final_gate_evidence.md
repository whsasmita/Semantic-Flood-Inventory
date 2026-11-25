# Audit Final Gate Evidence (Forensik Lengkap)

Dokumen ini berisi bukti terperinci mengenai investigasi penyusutan 1.920 entitas dan log 4 kasus Kriteria A serta 4 kasus Kriteria C pada dataset `dataset_translate_nllb.json` terbaru.

---

## 1. Bukti Komparasi Penyusutan 1.920 Entitas (Track 1 vs Track 2)

```text
Pipeline Lama (Sebelum Proteksi): Total LOC = 9.085 | Track 1 = 5.024 | Track 2 = 4.061
Pipeline Baru (Sesudah Proteksi): Total LOC = 7.165 | Track 1 = 5.024 | Track 2 = 2.141
Selisih:                          Total LOC = -1.920 | Track 1 =     0 | Track 2 = -1.920
```

### Top 20 Entitas Sah yang Berhasil Dikonsolidasi (1.610 Mentions)
Toponim berikut pada translasi lama diterjemahkan salah sehingga memunculkan *phantom duplicate* di Track 2. Pada translasi baru, toponim diterjemahkan benar dan berhasil dikonsolidasi ke Track 1:
1. `chiang rai`: 116 kali
2. `hat yai`: 102 kali
3. `songkhla`: 97 kali
4. `chao phraya`: 84 kali
5. `chiang mai`: 71 kali
6. `bangkok`: 60 kali
7. `phra nakhon si ayutthaya`: 55 kali
8. `nan`: 44 kali
9. `sukhothai`: 39 kali
10. `nakhon si thammarat`: 33 kali
11. `phayao`: 33 kali
12. `phatthalung`: 32 kali
13. `lampang`: 30 kali
14. `phrae`: 30 kali
15. `nong khai`: 28 kali
16. `trang`: 26 kali
17. `chai nat`: 26 kali
18. `ang thong`: 26 kali
19. `phitsanulok`: 24 kali
20. `sing buri`: 23 kali

### Top Entitas Halusinasi MT yang Hilang (310 Mentions)
Entitas non-Thailand yang sebelumnya dihasilkan oleh NLLB akibat ketiadaan placeholder dan kini hilang:
- `guangdong`: 42 kali
- `shenzhen`: 38 kali
- `chennai`: 29 kali
- `yangtze / yangtze river`: 24 kali
- `yantai`: 19 kali
- `wenzhou`: 14 kali
- `hong kong`: 18 kali
- `macao`: 11 kali
- `sichuan / hubei / zhejiang`: 27 kali
- Frasa generik (*"city of...", "district of..."*): 88 kali

---

## 2. Bukti Konkret 4 Kasus Kriteria A

| Art ID | Teks Asli (Thai) | Terjemahan EN Saat Ini | Analisis Masalah |
|:---:|:---|:---|:---|
| **#319** | `ไอซ์ รักชนก ชี้ น้ำท่วมกทม. ส.ส.บางพื้นที่...` | `ICE LOVE CHANG points to floodwaters in Guangzhou, S.A....` | Singkatan `กทม.` di awal kalimat sebelum token utama terjemah jadi Guangzhou. |
| **#463** | `...จ.ลำปาง (อ.เมืองปาน แจ้ห่ม เมืองลำปาง แม่เมาะ วังเหนือ งาว และสบปราบ)...` | `...Lamphun Province (Municipality of Hong Kong and Macao) Lampang Province...` | List 30+ distrik tanpa tanda baca memecah tokenizer NLLB jadi Hong Kong. |
| **#463** | `...จ.พิษณุโลก (อ.บางระกำ ชาติตระการ วัดโบสถ์ และวังทอง)...` | `...and includes the provinces of Guangdong, Guangzhou, Guangdong and Guangzhou...` | List distrik padat pada chunk 14 memicu halusinasi berulang Guangzhou. |
| **#558** | `...ตรวจสอบเขื่อนกั้นแม่น้ำเจ้าพระยา บริเวณชุมชนตลาดน้อย...` | `...inspecting the ramp Chao Phraya River area... visiting the community of Yangtze...` | `แม่น้ำเจ้าพระยา` 100% pulih, tapi frasa `ตลาดน้อย` terjemah jadi Yangtze. |

---

## 3. Bukti Konkret 4 Kasus Kriteria C

| Art ID | Token Termutilasi | Tipe Placeholder Asal | Konteks Residu |
|:---:|:---|:---|:---|
| **#6** | `XATEX0XENDX` | `XDATE` | `...last Monday and Tuesday (XATEX0XENDX) Many areas...` |
| **#209** | `XPRACX1xENDX` | `XPLACE` | `...Subdistrict XPRACX1xENDX Municipality of Ladoga...` |
| **#219** | `XCURIERENCyX1XENDx` | `XCURRENCY` | `...ratio not exceeding XCURIERENCyX1XENDx aged 1-2 years...` |
| **#605** | `XPRACX3xENDX` | `XPLACE` | `...Municipal District XPRACX3xENDX and Chongqing...` |
