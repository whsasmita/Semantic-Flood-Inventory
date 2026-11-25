# LAPORAN AUDIT KUALITAS BAGIAN C: HIERARCHICAL DATA FUSION

**Total Artikel Dianalisis:** 695 artikel
**Dataset Input:** `dataset_fusion_hierarchical.json` (21.3 MB)

---

## 1. Statistik Node Unik & Breakdown Admin Level

* **Total Mention Lokasi Fused:** **9085 mention**
* **Total Node Geografis Unik (Deduplicated):** **4430 node unik**

| Kategori Node | Jumlah Mention | Persentase |
|:---|:---|:---|
| `GENERAL_LOCATION` | 4061 | 44.70% |
| `PROVINCE` | 2575 | 28.34% |
| `DISTRICT` | 1456 | 16.03% |
| `SUBDISTRICT` | 415 | 4.57% |
| `VILLAGE` | 235 | 2.59% |
| `RIVER` | 214 | 2.36% |
| `HYDRO_BODY` | 89 | 0.98% |
| `CANAL` | 21 | 0.23% |
| `MOUNTAIN` | 9 | 0.10% |
| `BASIN` | 5 | 0.06% |
| `INFRASTRUCTURE` | 4 | 0.04% |
| `STRUCTURE` | 1 | 0.01% |

---

## 2. Analisis Node Tanpa Parent (`parent_inferred: false` / unlinked)

* **Total Node Sub-Provinsi Tanpa Parent:** **2841 node** (31.27%)
* **Distribusi per Kategori:** {'GENERAL_LOCATION': 2527, 'DISTRICT': 213, 'HYDRO_BODY': 33, 'SUBDISTRICT': 28, 'VILLAGE': 40}

### Contoh 20 Node Tanpa Parent beserta Konteks Kalimat Thai Asli:

#### #1 [Article ID: 1] `Kara` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สทนช. แจงแผนป้องกันและบรรเทาน้ำท่วมภาคใต้ ทั้งเร่งระบาย เพิ่มพื้นที่กักเก็บ"

#### #2 [Article ID: 1] `Lower Peshmerga Bay Area` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สทนช. แจงแผนป้องกันและบรรเทาน้ำท่วมภาคใต้ ทั้งเร่งระบาย เพิ่มพื้นที่กักเก็บ"

#### #3 [Article ID: 1] `Peradeniya` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สทนช. แจงแผนป้องกันและบรรเทาน้ำท่วมภาคใต้ ทั้งเร่งระบาย เพิ่มพื้นที่กักเก็บ"

#### #4 [Article ID: 1] `Perak` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สทนช. แจงแผนป้องกันและบรรเทาน้ำท่วมภาคใต้ ทั้งเร่งระบาย เพิ่มพื้นที่กักเก็บ"

#### #5 [Article ID: 1] `Peshawar` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สทนช. แจงแผนป้องกันและบรรเทาน้ำท่วมภาคใต้ ทั้งเร่งระบาย เพิ่มพื้นที่กักเก็บ"

#### #6 [Article ID: 2] `Chenai` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สรุป #น้ำท่วม2567 (24 ก.ย. 67) | The Active"

#### #7 [Article ID: 2] `Chennai` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สรุป #น้ำท่วม2567 (24 ก.ย. 67) | The Active"

#### #8 [Article ID: 2] `Hong Kong` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สรุป #น้ำท่วม2567 (24 ก.ย. 67) | The Active"

#### #9 [Article ID: 2] `Limpopo` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สรุป #น้ำท่วม2567 (24 ก.ย. 67) | The Active"

#### #10 [Article ID: 2] `Navratna Bridge` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สรุป #น้ำท่วม2567 (24 ก.ย. 67) | The Active"

#### #11 [Article ID: 2] `New Delhi` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สรุป #น้ำท่วม2567 (24 ก.ย. 67) | The Active"

#### #12 [Article ID: 2] `Northern Province` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สรุป #น้ำท่วม2567 (24 ก.ย. 67) | The Active"

#### #13 [Article ID: 2] `Panya` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สรุป #น้ำท่วม2567 (24 ก.ย. 67) | The Active"

#### #14 [Article ID: 2] `Praia` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สรุป #น้ำท่วม2567 (24 ก.ย. 67) | The Active"

#### #15 [Article ID: 2] `Provinceernai` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สรุป #น้ำท่วม2567 (24 ก.ย. 67) | The Active"

#### #16 [Article ID: 2] `Shillong` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สรุป #น้ำท่วม2567 (24 ก.ย. 67) | The Active"

#### #17 [Article ID: 2] `Southeastern Province` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สรุป #น้ำท่วม2567 (24 ก.ย. 67) | The Active"

#### #18 [Article ID: 2] `Thailand` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "สรุป #น้ำท่วม2567 (24 ก.ย. 67) | The Active"

#### #19 [Article ID: 3] `Drainage Basin` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "ฝนถล่มกว่างซีจ้วง ทำอ่างเก็บน้ำแตก เมืองหนานหนิงเร่งอพยพประชาชน"

#### #20 [Article ID: 3] `Hope Reservoir` (``) — Kategori: `GENERAL_LOCATION`
- **Konteks Teks Thai:**
  > "ฝนถล่มกว่างซีจ้วง ทำอ่างเก็บน้ำแตก เมืองหนานหนิงเร่งอพยพประชาชน"

---

## 3. Uji Reproducibility SHA-256 Hash

* **Run 1 SHA-256:** `806ce2cca14b78e5171ac70ca410dbca3d07ecef7326e730f10dabc2040a55a4`
* **Run 2 SHA-256:** `806ce2cca14b78e5171ac70ca410dbca3d07ecef7326e730f10dabc2040a55a4`
* **Status Determinisme:** **100% Identik & Reproducible** (`hash1 == hash2` : **True**)

---

## 4. Sampel Struktur Multi-Tier Hierarchy Tree (10 Sampel Acak)

### [Pohon #1] Article ID: 1
```json
{
  "node_id": "f9b07993c176",
  "text_th": "ชุมพร",
  "text_en": "Chumphon Province",
  "category": "PROVINCE",
  "admin_level": 1,
  "parent_path": [],
  "parent_path_str": "Chumphon Province, Thailand",
  "parent_inferred": true,
  "confidence_score": 1.0,
  "source": "PROVINCE_GAZETTEER",
  "track": "TRACK_1_THAI_GAZETTEER",
  "children": [
    {
      "node_id": "0ebddc630083",
      "text_th": "เมืองชุมพร",
      "text_en": "Mueang Chumphon District",
      "category": "DISTRICT",
      "admin_level": 2,
      "parent_path": [
        "Chumphon Province"
      ],
      "parent_path_str": "Amphoe Mueang Chumphon, Chumphon Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        344
      ]
    },
    {
      "node_id": "48572ce582ce",
      "text_th": "คลองหัววัง-พนังตัก",
      "text_en": "Hua Wang-Phanang Tak Canal",
      "category": "CANAL",
      "admin_level": 5,
      "parent_path": [
        "Chumphon Province"
      ],
      "parent_path_str": "Hua Wang-Phanang Tak Canal, Chumphon Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1
      ]
    },
    {
      "node_id": "a2a5bb146cf7",
      "text_th": "คลองชุมพร",
      "text_en": "Khlong Chumphon Canal",
      "category": "CANAL",
      "admin_level": 5,
      "parent_path": [
        "Chumphon Province"
      ],
      "parent_path_str": "Khlong Chumphon Canal, Chumphon Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1
      ]
    },
    {
      "node_id": "622470dc8571",
      "text_th": "ลุ่มน้ำคลองชุมพร",
      "text_en": "Khlong Chumphon River Basin",
      "category": "BASIN",
      "admin_level": 5,
      "parent_path": [
        "Chumphon Province"
      ],
      "parent_path_str": "Khlong Chumphon River Basin, Chumphon Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1
      ]
    }
  ],
  "occurrence_count": 1,
  "article_ids": [
    1,
    46,
    64,
    123,
    195,
    201,
    235,
    321,
    328,
    336,
    337,
    340,
    342,
    344,
    346,
    350,
    367,
    382,
    383,
    385,
    390,
    416,
    421,
    423,
    453,
    457,
    460,
    463,
    496,
    497,
    509
  ]
}
```

### [Pohon #2] Article ID: 1
```json
{
  "node_id": "998fbbbe00b1",
  "text_th": "นครศรีธรรมราช",
  "text_en": "Nakhon Si Thammarat Province",
  "category": "PROVINCE",
  "admin_level": 1,
  "parent_path": [],
  "parent_path_str": "Nakhon Si Thammarat Province, Thailand",
  "parent_inferred": true,
  "confidence_score": 1.0,
  "source": "PROVINCE_GAZETTEER",
  "track": "TRACK_1_THAI_GAZETTEER",
  "children": [
    {
      "node_id": "a556009e8b1e",
      "text_th": "เมืองนครศรีธรรมราช",
      "text_en": "Mueang Nakhon Si Thammarat District",
      "category": "DISTRICT",
      "admin_level": 2,
      "parent_path": [
        "Nakhon Si Thammarat Province"
      ],
      "parent_path_str": "Amphoe Mueang Nakhon Si Thammarat, Nakhon Si Thammarat Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        329,
        333,
        336
      ]
    },
    {
      "node_id": "3a7c4d4395d6",
      "text_th": "ปากพนัง",
      "text_en": "Pak Phanang District",
      "category": "DISTRICT",
      "admin_level": 2,
      "parent_path": [
        "Nakhon Si Thammarat Province"
      ],
      "parent_path_str": "Amphoe Pak Phanang, Nakhon Si Thammarat Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        57,
        67,
        109,
        168,
        196,
        337,
        338
      ]
    },
    {
      "node_id": "5841b357b42b",
      "text_th": "ลุ่มน้ำปากพนัง",
      "text_en": "Pak Phanang River Basin",
      "category": "BASIN",
      "admin_level": 5,
      "parent_path": [
        "Nakhon Si Thammarat Province"
      ],
      "parent_path_str": "Pak Phanang River Basin, Nakhon Si Thammarat Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        67,
        109
      ]
    }
  ],
  "occurrence_count": 1,
  "article_ids": [
    1,
    41,
    42,
    45,
    46,
    57,
    58,
    64,
    67,
    75,
    93,
    95,
    109,
    111,
    123,
    138,
    141,
    142,
    157,
    163,
    164,
    168,
    169,
    170,
    177,
    178,
    181,
    186,
    195,
    196,
    219,
    235,
    284,
    321,
    328,
    329,
    332,
    333,
    334,
    336,
    337,
    338,
    340,
    344,
    346,
    350,
    360,
    367,
    382,
    383,
    385,
    390,
    416,
    421,
    423,
    453,
    457,
    460,
    463,
    465,
    479,
    497,
    506,
    509,
    532,
    567
  ]
}
```

### [Pohon #3] Article ID: 1
```json
{
  "node_id": "148583555f3f",
  "text_th": "นราธิวาส",
  "text_en": "Narathiwat Province",
  "category": "PROVINCE",
  "admin_level": 1,
  "parent_path": [],
  "parent_path_str": "Narathiwat Province, Thailand",
  "parent_inferred": true,
  "confidence_score": 1.0,
  "source": "PROVINCE_GAZETTEER",
  "track": "TRACK_1_THAI_GAZETTEER",
  "children": [
    {
      "node_id": "14ae996d915e",
      "text_th": "เมืองนราธิวาส",
      "text_en": "Mueang Narathiwat District",
      "category": "DISTRICT",
      "admin_level": 2,
      "parent_path": [
        "Narathiwat Province"
      ],
      "parent_path_str": "Amphoe Mueang Narathiwat, Narathiwat Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        122,
        266
      ]
    },
    {
      "node_id": "2ce53bf7ba21",
      "text_th": "สุไหงโก-ลก",
      "text_en": "Su-ngai Kolok District",
      "category": "DISTRICT",
      "admin_level": 2,
      "parent_path": [
        "Narathiwat Province"
      ],
      "parent_path_str": "Amphoe Su-ngai Kolok, Narathiwat Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        129,
        168,
        321,
        331,
        335
      ]
    },
    {
      "node_id": "3b037bef816c",
      "text_th": "ประตูระบายน้ำบางนราตอนบน",
      "text_en": "Upper Bang Nara Sluice Gate",
      "category": "INFRASTRUCTURE",
      "admin_level": 5,
      "parent_path": [
        "Narathiwat Province"
      ],
      "parent_path_str": "Upper Bang Nara Sluice Gate, Narathiwat Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1
      ]
    }
  ],
  "occurrence_count": 1,
  "article_ids": [
    1,
    41,
    42,
    46,
    48,
    64,
    75,
    93,
    111,
    122,
    123,
    138,
    142,
    157,
    168,
    181,
    196,
    201,
    219,
    235,
    266,
    321,
    328,
    331,
    335,
    336,
    337,
    340,
    341,
    346,
    352,
    354,
    383,
    385,
    497
  ]
}
```

### [Pohon #4] Article ID: 1
```json
{
  "node_id": "508da392b989",
  "text_th": "ปัตตานี",
  "text_en": "Pattani Province",
  "category": "PROVINCE",
  "admin_level": 1,
  "parent_path": [],
  "parent_path_str": "Pattani Province, Thailand",
  "parent_inferred": true,
  "confidence_score": 1.0,
  "source": "PROVINCE_GAZETTEER",
  "track": "TRACK_1_THAI_GAZETTEER",
  "children": [
    {
      "node_id": "0b7f766bbc74",
      "text_th": "บ้านบริดอ",
      "text_en": "Ban Barido",
      "category": "SUBDISTRICT",
      "admin_level": 3,
      "parent_path": [
        "Pattani Province"
      ],
      "parent_path_str": "Tambon Ban Barido, Pattani Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1
      ]
    },
    {
      "node_id": "af0b4214a3c5",
      "text_th": "แม่น้ำปัตตานี",
      "text_en": "Pattani River",
      "category": "RIVER",
      "admin_level": 5,
      "parent_path": [
        "Pattani Province"
      ],
      "parent_path_str": "Pattani River, Pattani Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        142,
        355
      ]
    }
  ],
  "occurrence_count": 1,
  "article_ids": [
    1,
    41,
    42,
    46,
    48,
    64,
    75,
    85,
    86,
    90,
    93,
    111,
    123,
    138,
    142,
    168,
    176,
    181,
    196,
    219,
    235,
    328,
    336,
    337,
    340,
    346,
    354,
    355,
    383,
    385,
    497
  ]
}
```

### [Pohon #5] Article ID: 1
```json
{
  "node_id": "50d446082609",
  "text_th": "พัทลุง",
  "text_en": "Phatthalung Province",
  "category": "PROVINCE",
  "admin_level": 1,
  "parent_path": [],
  "parent_path_str": "Phatthalung Province, Thailand",
  "parent_inferred": true,
  "confidence_score": 1.0,
  "source": "PROVINCE_GAZETTEER",
  "track": "TRACK_1_THAI_GAZETTEER",
  "children": [
    {
      "node_id": "19f8b1284896",
      "text_th": "เมืองพัทลุง",
      "text_en": "Mueang Phatthalung District",
      "category": "DISTRICT",
      "admin_level": 2,
      "parent_path": [
        "Phatthalung Province"
      ],
      "parent_path_str": "Amphoe Mueang Phatthalung, Phatthalung Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        82,
        166,
        179,
        184,
        339,
        343,
        347
      ]
    },
    {
      "node_id": "c11a31c57384",
      "text_th": "คลองลำเบ็ด",
      "text_en": "Lam Bet Canal",
      "category": "CANAL",
      "admin_level": 5,
      "parent_path": [
        "Phatthalung Province"
      ],
      "parent_path_str": "Lam Bet Canal, Phatthalung Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1
      ]
    },
    {
      "node_id": "bb4582a78a4c",
      "text_th": "ประตูระบายน้ำคลองลำเบ็ด",
      "text_en": "Lam Bet Canal Sluice Gate",
      "category": "INFRASTRUCTURE",
      "admin_level": 5,
      "parent_path": [
        "Phatthalung Province"
      ],
      "parent_path_str": "Lam Bet Canal Sluice Gate, Phatthalung Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1
      ]
    },
    {
      "node_id": "37092a9f9a62",
      "text_th": "คลองระบายน้ำลำเบ็ด",
      "text_en": "Lam Bet Drainage Canal",
      "category": "CANAL",
      "admin_level": 5,
      "parent_path": [
        "Phatthalung Province"
      ],
      "parent_path_str": "Lam Bet Drainage Canal, Phatthalung Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1
      ]
    }
  ],
  "occurrence_count": 1,
  "article_ids": [
    1,
    23,
    24,
    41,
    42,
    43,
    46,
    58,
    64,
    75,
    81,
    82,
    93,
    101,
    111,
    115,
    123,
    138,
    142,
    146,
    153,
    157,
    166,
    168,
    170,
    174,
    179,
    181,
    184,
    188,
    196,
    219,
    235,
    266,
    326,
    328,
    334,
    336,
    337,
    339,
    340,
    343,
    346,
    347,
    383,
    385,
    453,
    683
  ]
}
```

### [Pohon #6] Article ID: 1
```json
{
  "node_id": "214325605a0e",
  "text_th": "เพชรบุรี",
  "text_en": "Phetchaburi Province",
  "category": "PROVINCE",
  "admin_level": 1,
  "parent_path": [],
  "parent_path_str": "Phetchaburi Province, Thailand",
  "parent_inferred": true,
  "confidence_score": 1.0,
  "source": "PROVINCE_GAZETTEER",
  "track": "TRACK_1_THAI_GAZETTEER",
  "children": [
    {
      "node_id": "275b90205721",
      "text_th": "เมืองเพชรบุรี",
      "text_en": "Mueang Phetchaburi District",
      "category": "DISTRICT",
      "admin_level": 2,
      "parent_path": [
        "Phetchaburi Province"
      ],
      "parent_path_str": "Amphoe Mueang Phetchaburi, Phetchaburi Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1
      ]
    },
    {
      "node_id": "a98dd310593b",
      "text_th": "ลุ่มน้ำเพชรบุรีตอนล่าง",
      "text_en": "Lower Phetchaburi River Basin",
      "category": "BASIN",
      "admin_level": 5,
      "parent_path": [
        "Phetchaburi Province"
      ],
      "parent_path_str": "Lower Phetchaburi River Basin, Phetchaburi Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1
      ]
    }
  ],
  "occurrence_count": 1,
  "article_ids": [
    1,
    238,
    360,
    383,
    385,
    471,
    497,
    509
  ]
}
```

### [Pohon #7] Article ID: 1
```json
{
  "node_id": "b4994f238cde",
  "text_th": "ประจวบคีรีขันธ์",
  "text_en": "Prachuap Khiri Khan Province",
  "category": "PROVINCE",
  "admin_level": 1,
  "parent_path": [],
  "parent_path_str": "Prachuap Khiri Khan Province, Thailand",
  "parent_inferred": true,
  "confidence_score": 1.0,
  "source": "PROVINCE_GAZETTEER",
  "track": "TRACK_1_THAI_GAZETTEER",
  "children": [
    {
      "node_id": "c5d063df20ba",
      "text_th": "บางสะพาน",
      "text_en": "Bang Saphan District",
      "category": "DISTRICT",
      "admin_level": 2,
      "parent_path": [
        "Prachuap Khiri Khan Province"
      ],
      "parent_path_str": "Amphoe Bang Saphan, Prachuap Khiri Khan Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        336
      ]
    }
  ],
  "occurrence_count": 1,
  "article_ids": [
    1,
    235,
    328,
    336,
    383,
    385,
    453,
    479,
    497,
    509
  ]
}
```

### [Pohon #8] Article ID: 1
```json
{
  "node_id": "39df8a47da1b",
  "text_th": "สงขลา",
  "text_en": "Songkhla Province",
  "category": "PROVINCE",
  "admin_level": 1,
  "parent_path": [],
  "parent_path_str": "Songkhla Province, Thailand",
  "parent_inferred": true,
  "confidence_score": 1.0,
  "source": "PROVINCE_GAZETTEER",
  "track": "TRACK_1_THAI_GAZETTEER",
  "children": [
    {
      "node_id": "b40db055f5c1",
      "text_th": "หาดใหญ่",
      "text_en": "Hat Yai District",
      "category": "DISTRICT",
      "admin_level": 2,
      "parent_path": [
        "Songkhla Province"
      ],
      "parent_path_str": "Amphoe Hat Yai, Songkhla Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        7,
        9,
        20,
        21,
        22,
        23,
        24,
        27,
        29,
        33,
        35,
        39,
        40,
        42,
        43,
        47,
        48,
        49,
        50,
        54,
        55,
        56,
        58,
        59,
        61,
        64,
        65,
        66,
        67,
        68,
        69,
        70,
        72,
        74,
        75,
        77,
        79,
        80,
        81,
        83,
        84,
        86,
        87,
        88,
        90,
        92,
        93,
        94,
        95,
        96,
        97,
        98,
        99,
        101,
        102,
        103,
        104,
        105,
        106,
        108,
        109,
        110,
        112,
        114,
        116,
        118,
        119,
        120,
        123,
        124,
        125,
        127,
        131,
        132,
        133,
        135,
        136,
        137,
        139,
        140,
        141,
        142,
        144,
        145,
        148,
        149,
        150,
        151,
        152,
        153,
        156,
        157,
        159,
        160,
        161,
        163,
        164,
        165,
        167,
        168,
        169,
        171,
        173,
        174,
        175,
        188,
        189,
        190,
        193,
        194,
        195,
        196,
        207,
        232,
        238,
        272,
        342,
        346,
        349,
        352,
        356,
        357,
        509
      ]
    },
    {
      "node_id": "d5a03cd273da",
      "text_th": "คลองระบายน้ำ ร.1",
      "text_en": "R1 Drainage Canal",
      "category": "CANAL",
      "admin_level": 5,
      "parent_path": [
        "Songkhla Province"
      ],
      "parent_path_str": "R1 Drainage Canal, Songkhla Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        112,
        160
      ]
    }
  ],
  "occurrence_count": 1,
  "article_ids": [
    1,
    7,
    9,
    11,
    20,
    21,
    22,
    23,
    24,
    27,
    29,
    31,
    33,
    35,
    36,
    39,
    40,
    41,
    42,
    43,
    46,
    47,
    48,
    49,
    52,
    54,
    55,
    56,
    58,
    59,
    61,
    62,
    63,
    64,
    68,
    70,
    72,
    74,
    75,
    77,
    79,
    80,
    81,
    84,
    86,
    87,
    88,
    89,
    90,
    92,
    93,
    94,
    95,
    96,
    97,
    98,
    102,
    103,
    104,
    105,
    106,
    108,
    109,
    110,
    111,
    114,
    116,
    117,
    120,
    121,
    123,
    124,
    125,
    127,
    128,
    131,
    134,
    135,
    136,
    138,
    139,
    140,
    141,
    142,
    148,
    149,
    150,
    151,
    152,
    153,
    156,
    157,
    159,
    160,
    161,
    164,
    165,
    167,
    168,
    169,
    170,
    171,
    173,
    174,
    175,
    181,
    189,
    190,
    193,
    194,
    196,
    207,
    219,
    232,
    235,
    238,
    272,
    327,
    328,
    334,
    336,
    337,
    340,
    342,
    344,
    346,
    349,
    350,
    356,
    358,
    367,
    382,
    383,
    385,
    390,
    394,
    453,
    459,
    471,
    497
  ]
}
```

### [Pohon #9] Article ID: 1
```json
{
  "node_id": "dfd0a5af8d18",
  "text_th": "ตรัง",
  "text_en": "Trang Province",
  "category": "PROVINCE",
  "admin_level": 1,
  "parent_path": [],
  "parent_path_str": "Trang Province, Thailand",
  "parent_inferred": true,
  "confidence_score": 1.0,
  "source": "PROVINCE_GAZETTEER",
  "track": "TRACK_1_THAI_GAZETTEER",
  "children": [
    {
      "node_id": "f91ad1716c00",
      "text_th": "เมืองตรัง",
      "text_en": "Mueang Trang District",
      "category": "DISTRICT",
      "admin_level": 2,
      "parent_path": [
        "Trang Province"
      ],
      "parent_path_str": "Amphoe Mueang Trang, Trang Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        58,
        142,
        177
      ]
    },
    {
      "node_id": "ecf7c217df5b",
      "text_th": "แม่น้ำตรัง",
      "text_en": "Trang River",
      "category": "RIVER",
      "admin_level": 5,
      "parent_path": [
        "Trang Province"
      ],
      "parent_path_str": "Trang River, Trang Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        58,
        88,
        142,
        336
      ]
    },
    {
      "node_id": "557f138fdfc1",
      "text_th": "ประตูระบายน้ำแม่น้ำตรัง",
      "text_en": "Trang River Sluice Gate",
      "category": "INFRASTRUCTURE",
      "admin_level": 5,
      "parent_path": [
        "Trang Province"
      ],
      "parent_path_str": "Trang River Sluice Gate, Trang Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        1,
        336
      ]
    }
  ],
  "occurrence_count": 1,
  "article_ids": [
    1,
    41,
    42,
    46,
    58,
    63,
    64,
    75,
    88,
    90,
    93,
    95,
    111,
    123,
    138,
    142,
    157,
    164,
    168,
    170,
    177,
    180,
    181,
    196,
    219,
    235,
    321,
    336,
    337,
    340,
    344,
    346,
    350,
    360,
    367,
    370,
    382,
    383,
    390,
    404,
    416,
    421,
    423,
    453,
    457,
    460,
    463,
    465,
    479,
    497,
    506,
    532,
    567
  ]
}
```

### [Pohon #10] Article ID: 2
```json
{
  "node_id": "905a3ffd96ee",
  "text_th": "เชียงใหม่",
  "text_en": "Chiang Mai Province",
  "category": "PROVINCE",
  "admin_level": 1,
  "parent_path": [],
  "parent_path_str": "Chiang Mai Province, Thailand",
  "parent_inferred": true,
  "confidence_score": 1.0,
  "source": "PROVINCE_GAZETTEER",
  "track": "TRACK_1_THAI_GAZETTEER",
  "children": [
    {
      "node_id": "742316b01d25",
      "text_th": "เมืองเชียงใหม่",
      "text_en": "Mueang Chiang Mai District",
      "category": "DISTRICT",
      "admin_level": 2,
      "parent_path": [
        "Chiang Mai Province"
      ],
      "parent_path_str": "Amphoe Mueang Chiang Mai, Chiang Mai Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        2,
        399,
        400,
        402,
        403,
        406,
        412,
        414,
        415,
        419,
        430,
        436,
        437,
        442,
        446,
        509
      ]
    },
    {
      "node_id": "2d20a0672066",
      "text_th": "สะพานนวรัตน์",
      "text_en": "Nawarat Bridge",
      "category": "STRUCTURE",
      "admin_level": 5,
      "parent_path": [
        "Chiang Mai Province"
      ],
      "parent_path_str": "Nawarat Bridge, Chiang Mai Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        2
      ]
    },
    {
      "node_id": "e044f03f913c",
      "text_th": "แม่น้ำปิง",
      "text_en": "Ping River",
      "category": "RIVER",
      "admin_level": 5,
      "parent_path": [
        "Chiang Mai Province"
      ],
      "parent_path_str": "Ping River, Chiang Mai Province, Thailand",
      "parent_inferred": true,
      "confidence_score": 0.98,
      "source": "ADMIN_GAZETTEER",
      "track": "TRACK_1_THAI_GAZETTEER",
      "children": [],
      "occurrence_count": 1,
      "article_ids": [
        2,
        213,
        217,
        368,
        377,
        391,
        399,
        402,
        405,
        429,
        437,
        439,
        442,
        445,
        446,
        577
      ]
    }
  ],
  "occurrence_count": 1,
  "article_ids": [
    2,
    66,
    125,
    234,
    242,
    268,
    273,
    303,
    313,
    320,
    321,
    344,
    350,
    351,
    357,
    360,
    367,
    368,
    369,
    372,
    377,
    381,
    382,
    383,
    387,
    390,
    391,
    392,
    393,
    395,
    398,
    399,
    400,
    401,
    402,
    403,
    404,
    405,
    406,
    407,
    412,
    413,
    414,
    415,
    416,
    418,
    419,
    421,
    423,
    424,
    426,
    429,
    430,
    436,
    437,
    439,
    441,
    442,
    443,
    445,
    446,
    451,
    453,
    455,
    457,
    460,
    463,
    465,
    479,
    490,
    491,
    496,
    499,
    501,
    506,
    509,
    512,
    522,
    532,
    536,
    537,
    538,
    539,
    548,
    550,
    553,
    567,
    576,
    605,
    611,
    618,
    634,
    637,
    638,
    642,
    688
  ]
}
```

