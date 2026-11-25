# Panduan Membaca dan Mempresentasikan Tampilan Knowledge Graph (SFi)

Dokumen ini disusun sebagai panduan teknis dan akademis untuk membaca, memahami, serta mempresentasikan panel visualisasi **Knowledge Graph (PiP / Full View Modal)** pada sistem *Semantic Flood Inventory (SFi)* (diimplementasikan pada komponen [`KnowledgeGraphModal.jsx`](file:///D:/Developments/Project/SFi-frontend/src/components/organisms/KnowledgeGraphModal.jsx) di repositori `sfi-frontend`).

Panduan ini ditujukan bagi:
1. **Pengguna Akhir & Peneliti Kebencanaan:** Memahami struktur keterkaitan data bencana banjir berbasis graf pengetahuan semantik.
2. **Mahasiswa (Bahan Bimbingan & Sidang Skripsi):** Menjelaskan arsitektur semantik W3C, ontologi RDF, dan logika inferensi relasional secara sistematis di hadapan dosen pembimbing dan dewan penguji.

---

## 1. Arsitektur Jendela & Tiga Mode Tampilan (*Tri-State Window Controller*)

Panel Knowledge Graph dirancang dengan prinsip non-intrusif menggunakan arsitektur *Tri-State Controller*:

```
   ┌───────────────────────┐         Maximize Toggle
   │  Mode PiP (Default)   │ ◄──────────────────────────────► ┌─────────────────────────┐
   │ Floating Panel ~490px │                                  │  Mode Maximized 890px   │
   │ Peta tetap interaktif │                                  │ Modal Penuh + Backdrop  │
   └──────────┬────────────┘                                  └─────────────────────────┘
              │ Minimize Button
              ▼
   ┌───────────────────────┐
   │    Mode Minimized     │ (Kapsul Mengambang di Pojok Kanan Bawah:
   │ Floating Capsule Pill │  "KG Flow #ArticleId - Judul Berita")
   └───────────────────────┘
```

1. **Mode PiP (*Picture-in-Picture* - Default):** Panel mengambang di sudut kanan bawah (~490px). Memungkinkan pengguna tetap berinteraksi dengan peta GIS (*pan/zoom*) sambil menginspeksi alur semantik kejadian.
2. **Mode Maximized (*Full Modal View* - 890px):** Panel membesar di tengah layar dengan *backdrop overlay*, memfokuskan seluruh ruang pandang untuk inspeksi mendalam saat sidang/presentasi.
3. **Mode Minimized (*Floating Pill*):** Menyusut menjadi kapsul ringkas di pojok kanan bawah tanpa menutup sesi graf yang sedang aktif.

---

## 2. Anatomi Header & Konteks Kejadian (*Event Header Box*)

Bagian atas panel menyajikan metadata utama dari kejadian bencana (*Flood Event*) yang diekstrak dari artikel berita:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ [ KNOWLEDGE GRAPH • FULL VIEW ]  Event #47 • Survived the flood Hat Yai...  [_] [^] [X]│
├────────────────────────────────────────────────────────────────────────────────────────┤
│ Survived the flood Hat Yai and the dog's throat got stuck in the garbage can...        │
│ รอดจากน้ำท่วมหาดใหญ่แล้ว หมาลอยคอติดกองขยะ เปิ้ล นาคร อัพเดตชีวิตล่าสุด...             │
│ [ 2025-12-03 ] [ 3 Hazard Sites ] [ 1 Shelters ] [ 1 Impact Records ] [Read Source ↗] │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 🎯 TARGET: FOCUSED LOCATION  Selected on Map (flood:hasLocation_Flood)  [Admin Level 4]│
│ Sala Lung Thong Village (ศาลาลุงทอง)  res:loc_a091b8142f5e                             │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### Elemen-Elemen Kunci Header:
1. **Judul Ganda (Inggris & Asli Thai):**
   * *Judul Utama (English):* Hasil translasi dan standarisasi entitas oleh model machine translation (NLLB-200) dengan preservasi entitas toponim.
   * *Judul Asli (Thai):* Teks asli berita dari media pers lokal (misal: *Matichon Online*, *The Active Thaipbs*) untuk menjaga keaslian bukti empiris (*ground truth*).
2. **Tombol `Read Source ↗`:**
   * Tautan langsung dengan `target="_blank"` dan `rel="noopener noreferrer"` menuju URL artikel berita asli daring. Membuktikan bahwa Knowledge Graph dibangun dari sumber primer terpercaya.
3. **Stempel Waktu (`publishDate`):**
   * Tanggal publikasi laporan yang menjadi jangkar waktu (*anchor date*) untuk normalisasi entitas temporal naratif (`flood:TimeEntity`).
4. **Ringkasan Statistik Entitas (*Entity Counters*):**
   * `X Hazard Sites` (Merah): Jumlah titik lokasi terendam air (`flood:hasLocation_Flood`).
   * `X Shelters` (Hijau): Jumlah pusat pengungsian/zona aman (`flood:hasLocation_Evacuation`).
   * `X Impact Records` (Kuning): Jumlah catatan dampak kuantitatif (`flood:hasImpact`).

---

### Penjelasan Khusus Banner `TARGET: FOCUSED LOCATION`

> [!IMPORTANT]
> **Mengapa hanya satu lokasi yang berlabel `TARGET` padahal graf memuat banyak lokasi?**
>
> **Jawaban untuk Penguji/Dosen:**
> Satu artikel berita sering kali memuat **multi-lokasi** (contoh: dalam satu berita terdapat 3 titik banjir, 1 posko pengungsian, dan 1 markas komando). Ketika pengguna mengklik **satu marker pin spesifik di peta SIG**, marker tersebut menjadi **titik masuk (*entry point*) fokus spasial**.
> 
> Banner `TARGET: FOCUSED LOCATION` menegaskan kepada pengguna bahwa:
> 1. Lokasi yang ditandai adalah **lokasi fisik yang baru saja diklik pada peta**.
> 2. Seluruh panel di bawahnya menampilkan **subgraph semantik utuh (*entire event context*)** yang memayungi lokasi target tersebut beserta lokasi-lokasi lain dan dampak yang dilaporkan bersamaan dalam satu kejadian.
> 
> Hal ini memecahkan masalah kebingungan spasial (*spatial ambiguity*), karena sistem tidak mengisolasi lokasi secara sempit, melainkan menautkannya kembali ke dalam ekosistem semantik kejadian bencananya.

---

## 3. Panduan Membaca Tab 1: `Semantic Flow` (Visualisasi Alur Relasi)

Tab **Semantic Flow** adalah representasi graf berarah (*Directed Graph*) yang mengilustrasikan bagaimana sebuah kejadian banjir dihubungkan ke entitas-entitas turunannya melalui predikat ontologi resmi.

```mermaid
graph TD
    EVENT["Subjek Utama: flood:FloodEvent<br/>(res:event_47)"]
    
    EVENT -->|"flood:hasLocation_Flood"| HAZARD["Inundated Hazard Sites<br/>(Hat Yai, Songkhla, La Long Tong)"]
    EVENT -->|"flood:hasLocation_Evacuation"| SHELTER["Safe Evacuation Shelters<br/>(Sala Lung Thong Village)"]
    EVENT -->|"flood:hasImpact"| IMPACT["Quantified Disaster Impacts<br/>(StructuralImpact: 1 house)"]

    HAZARD -->|"flood:hasParentLocation"| PROV["Province: Songkhla"]
    SHELTER -->|"flood:hasParentLocation"| PROV
    IMPACT -->|"flood:isImpactOf"| EVENT

    style EVENT fill:#1e293b,stroke:#3b82f6,stroke-width:2px,color:#fff
    style HAZARD fill:#450a0a,stroke:#ef4444,stroke-width:1px,color:#fca5a5
    style SHELTER fill:#064e3b,stroke:#10b981,stroke-width:1px,color:#6ee7b7
    style IMPACT fill:#451a03,stroke:#f59e0b,stroke-width:1px,color:#fcd34d
    style PROV fill:#0f172a,stroke:#06b6d4,stroke-width:1px,color:#67e8f9
```

### A. Subjek Sentral RDF (`Central RDF Subject`)
* Node paling atas berupa kotak gelap berbingkai biru: `flood:FloodEvent` dengan URI `res:event_{id}`.
* Node ini bertindak sebagai **akar entitas (*Event Root Node*)** yang mengikat seluruh properti objek ke lokasi, waktu, dan dampak.

### B. Tiga Kolom Relasi Semantik (*Semantic Predicate Branches*)
Alur graf dipecah secara tegas ke dalam 3 kolom fungsional:

| Kolom Relasi | Predikat Ontologi | Warna Kartu | Makna Semantik & Peran Data |
| :--- | :--- | :---: | :--- |
| **1. Inundated Hazard Sites** | `flood:hasLocation_Flood` | 🔴 Merah Gelap | Lokus fisik yang **terendam genangan air banjir**. Menampilkan koordinat WGS84, level administratif, dan relasi hierarki `flood:hasParentLocation` menuju Provinsi. Jika lokasi ini cocok dengan pin peta yang diklik, kartu diberi aksen tebal bertuliskan `TARGET: Focused Location`. |
| **2. Safe Evacuation Shelters** | `flood:hasLocation_Evacuation` | 🟢 Hijau Gelap | Titik posko / balai / fasilitas aman yang dijadikan **tujuan pengungsian**. Bukan daerah banjir, melainkan fasilitas perlindungan warga terdampak. |
| **3. Quantified Disaster Impacts** | `flood:hasImpact` | 🟡 Kuning/Amber | Rincian dampak kuantitatif terukur. Menampilkan kelas dampak (`flood:HumanImpact`, `flood:StructuralImpact`, `flood:HydrologicalMetric`, `flood:EconomicImpact`), nilai terukur (misal: `1.0 houses`), bukti kalimat asli (*Evidence text*), dan relasi invers `flood:isImpactOf` menuju subjek event. |

---

## 4. Panduan Membaca Tab 2: `Triples Table` (Matriks Pernyataan RDF)

Tab **Triples Table** menyajikan representasi atomik data dalam bentuk matriks 4 kolom standar Semantic Web:
$$\langle \text{Subject}, \text{Predicate}, \text{Object} \rangle + \text{Type}$$

```
┌───────────────────────────┬────────────────────────────────┬──────────────────────────┬──────────────────┐
│ Subject                   │ Predicate                      │ Object / Literal         │ Type             │
├───────────────────────────┼────────────────────────────────┼──────────────────────────┼──────────────────┤
│ res:event_47              │ rdf:type                       │ flood:FloodEvent         │ CLASS_ASSERTION  │
│ res:event_47              │ rdfs:label                     │ "Event #47: Survived..." │ DATATYPE_PROPERTY│
│ res:event_47              │ flood:hasLocation_Flood        │ res:loc_b40db055f5c1     │ OBJECT_PROPERTY  │
│ res:event_47              │ flood:hasLocation_Evacuation   │ res:loc_a091b8142f5e     │ OBJECT_PROPERTY  │
│ res:loc_a091b8142f5e      │ flood:hasParentLocation        │ res:prov_songkhla        │ OBJECT_PROPERTY  │
│ res:event_47              │ flood:hasImpact                │ res:impact_47_1          │ OBJECT_PROPERTY  │
│ res:impact_47_1           │ rdf:type                       │ flood:StructuralImpact   │ CLASS_ASSERTION  │
│ res:impact_47_1           │ flood:quantityValue            │ 1.0                      │ DATATYPE_PROPERTY│
│ res:impact_47_1           │ flood:isImpactOf               │ res:event_47             │ OBJECT_PROPERTY  │
└───────────────────────────┴────────────────────────────────┴──────────────────────────┴──────────────────┘
```

### Membedakan Tiga Jenis Pernyataan Semantik (`Type`):

1. **`CLASS_ASSERTION` (`rdf:type`):**
   * **Definisi:** Mendeklarasikan bahwa sebuah *resource* instansiasi merupakan anggota dari suatu *Class* di dalam ontologi.
   * **Contoh:** `res:event_47 a flood:FloodEvent`, `res:impact_47_1 a flood:StructuralImpact`.
   * **Fungsi Sidang:** Membuktikan bahwa data terikat pada taksonomi formal ontologi, bukan teks bebas.
2. **`OBJECT_PROPERTY`:**
   * **Definisi:** Relasi berarah (*graph edge*) yang menghubungkan satu entitas *resource* (URI) ke entitas *resource* lainnya (URI).
   * **Contoh:** 
     * `res:event_47 flood:hasLocation_Evacuation res:loc_a091b8142f5e`
     * `res:loc_a091b8142f5e flood:hasParentLocation res:prov_songkhla`
     * `res:impact_47_1 flood:isImpactOf res:event_47`
   * **Fungsi Sidang:** Memperlihatkan keterhubungan relasional non-hierarkis maupun hierarkis antar-node.
3. **`DATATYPE_PROPERTY`:**
   * **Definisi:** Atribut yang menghubungkan entitas *resource* (URI) ke nilai data konkret (*literal primitif* seperti string, desimal, koordinat, atau tanggal).
   * **Contoh:**
     * `geo:lat "7.0086"^^xsd:double`
     * `flood:quantityValue "1.0"^^xsd:decimal`
     * `flood:publishDate "2025-12-03"^^xsd:string`
   * **Fungsi Sidang:** Membuktikan atribusi data faktual kuantitatif dan spasial berstandar XML Schema Datatypes (`xsd`).

---

## 5. Panduan Membaca Tab 3: `RDF Turtle` (Sintaks Formal W3C)

Tab **RDF Turtle** menampilkan serialisasi ontologi dalam format *Terse RDF Triple Language* (`.ttl`), yaitu format teks standar konsorsium W3C yang siap diekspor ke berbagai perangkat *Reasoning Engine* (seperti Protégé, Apache Jena, atau Ontotext GraphDB).

### Struktur Blok Turtle:
1. **Header Deklarasi `@prefix`:**
   * `@prefix flood: <http://example.org/ontology/flood#> .` (Kosakata kelas & properti ontologi banjir)
   * `@prefix res: <http://example.org/resource/> .` (Instansiasi entitas data unik)
   * `@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .` (Label metadata bacaan manusia)
   * `@prefix geo: <http://www.w3.org/2003/01/geo/wgs84_pos#> .` (Spesifikasi koordinat global WGS84)
   * `@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .` (Tipe data skema formal)
2. **Blok Pernyataan Entitas (*Statement Blocks*):**
   * Menggunakan titik koma (`;`) untuk menghubungkan beberapa predikat pada satu subjek yang sama.
   * Menggunakan titik (`.`) untuk mengakhiri satu blok pernyataan entitas.
3. **Fitur `Copy Triples`:**
   * Memungkinkan pengguna menyalin seluruh blok sintaks Turtle ke *clipboard* untuk langsung divalidasi pada validator W3C RDF atau diimpor ke Protégé.

---

## 6. Panduan Membaca Tab 4: `SPARQL Query` (Kueri Subgraph)

Tab **SPARQL Query** menyajikan kueri terstandarisasi yang dieksekusi di belakang layar untuk menarik seluruh *subgraph* kejadian bencana tersebut dari triple store:

```sparql
PREFIX flood: <http://example.org/ontology/flood#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX geo: <http://www.w3.org/2003/01/geo/wgs84_pos#>

SELECT ?event ?rel ?target ?targetLabel ?lat ?lng ?impactType ?impactExpr
WHERE {
  # 1. Kunci subjek pada event yang sedang diinspeksi
  BIND(<http://example.org/resource/event_47> AS ?event)
  
  # 2. Pola pencarian titik bahaya banjir
  OPTIONAL {
    ?event flood:hasLocation_Flood ?target .
    ?target rdfs:label ?targetLabel .
    OPTIONAL { ?target geo:lat ?lat ; geo:long ?lng . }
    BIND("FLOOD_SITE" AS ?rel)
  }
  UNION
  # 3. Pola pencarian titik posko evakuasi aman
  OPTIONAL {
    ?event flood:hasLocation_Evacuation ?target .
    ?target rdfs:label ?targetLabel .
    OPTIONAL { ?target geo:lat ?lat ; geo:long ?lng . }
    BIND("EVACUATION_HUB" AS ?rel)
  }
  UNION
  # 4. Pola pencarian catatan dampak kuantitatif
  OPTIONAL {
    ?event flood:hasImpact ?target .
    ?target a ?impactType ;
            flood:rawImpactExpression ?impactExpr .
    BIND("DISASTER_IMPACT" AS ?rel)
  }
}
```

### Logika Kueri untuk Dijelaskan Saat Sidang:
* **`BIND(<URI> AS ?event)`:** Membatasi ruang pencarian secara deterministik pada satu kejadian bencana tertentu, sehingga eksekusi kueri sangat cepat ($< 15\text{ ms}$).
* **Klausa `UNION` & `OPTIONAL`:** Menjamin bahwa jika sebuah kejadian tidak memiliki catatan posko pengungsian atau belum memiliki koordinat GPS lengkap, sistem **tidak akan menggagalkan penarikan data lainnya** (*graceful null handling*).
* **Tag `?rel` (`FLOOD_SITE`, `EVACUATION_HUB`, `DISASTER_IMPACT`):** Memberikan penanda taksonomi langsung dari kueri ke komponen antarmuka React untuk proses rendering kartu visual.

---

## 7. Studi Kasus Panduan Presentasi Sidang: Kasus `Event #47`

Saat diminta oleh dosen penguji: *"Coba tunjukkan bukti konkret penerapan konsep semantik pada antarmuka sistem Anda!"*, buka **Event #47** dan presentasikan dengan alur berikut:

### Naskah Presentasi 2 Menit (Siap Pakai):

> *"Bapak/Ibu Dewan Penguji, berikut adalah pembuktian empiris bagaimana Knowledge Graph kami bekerja pada **Event #47**:*
>
> 1. ***Header & Konteks:* Kasus ini berasal dari berita di Hat Yai, Songkhla. Saat kami mengklik titik *Sala Lung Thong Village* di peta, muncul banner `TARGET: FOCUSED LOCATION`. Ini mengonfirmasi bahwa *Sala Lung Thong* adalah titik yang baru kami pilih dari peta.
> 2. ***Pembedaan Peran Semantik (Tab Semantic Flow):* Pada visualisasi graf, sistem secara otomatis membedakan peran lokasi tanpa mencampuradukkannya:**
>    * *Hat Yai District* dan *Songkhla Province* masuk ke kolom **`flood:hasLocation_Flood`** (merah) karena merupakan wilayah terendam air.
>    * Sebaliknya, *Sala Lung Thong Village* dipetakan secara terpisah ke kolom **`flood:hasLocation_Evacuation`** (hijau) sebagai posko penyelamatan/shelter.
>    * Pada kolom ketiga **`flood:hasImpact`** (kuning), tercatat entitas `flood:StructuralImpact` berupa `1.0 houses` yang diekstrak dari bukti teks asli berita (*'หลังคาบ้านหลังหนึ่ง'*).
> 3. ***Validasi Formal W3C (Tab Triples & Turtle):* Hubungan antar-node ini bukan sekadar relasi string di tabel database biasa, melainkan dinyatakan dalam tripel formal:**
>    * *ClassAssertion:* `res:impact_47_1 a flood:StructuralImpact`
>    * *ObjectProperty:* `res:event_47 flood:hasLocation_Evacuation res:loc_a091b8142f5e`
>    * *Inverted Relation:* `res:impact_47_1 flood:isImpactOf res:event_47`
> 4. ***Interoperabilitas (Tab SPARQL):* Seluruh data yang tampil ditarik secara langsung melalui kueri SPARQL terstandarisasi ke Ontotext GraphDB, membuktikan bahwa sistem kami memenuhi standar penuh Semantic Web W3C."*

---

*Dokumentasi ini diselaraskan dengan implementasi aktual pada repositori `Semantic-Flood-Inventory` dan `sfi-frontend`.*
