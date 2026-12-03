"""
Thai Administrative and Hydrological Gazetteer Module (Fase 2).

Menyediakan:
1. Kamus lengkap 77 provinsi resmi Thailand (Thai -> English RTGS)
2. Kamus distrik (amphoe), subdistrik (tambon), badan air (sungai/kanal/waduk), dan instansi air
3. Ekstraksi entitas lokasi langsung dari teks Thai asli (Track 1)
4. Transliterasi otomatis berbasis Royal Thai General System (RTGS) sebagai fallback
"""

import json
import re
from pathlib import Path
from typing import TypedDict
import pythainlp
from pythainlp.corpus import provinces
from pythainlp.tokenize import word_tokenize
from pythainlp.transliterate import romanize


# ---------------------------------------------------------------------------
# 1. 77 Provinsi Resmi Thailand (Thai -> English RTGS)
# ---------------------------------------------------------------------------

THAI_PROVINCES_GAZETTEER: dict[str, str] = {
    'กรุงเทพมหานคร': 'Bangkok',
    'กรุงเทพฯ': 'Bangkok',
    'สมุทรปราการ': 'Samut Prakan',
    'นนทบุรี': 'Nonthaburi',
    'ปทุมธานี': 'Pathum Thani',
    'พระนครศรีอยุธยา': 'Phra Nakhon Si Ayutthaya',
    'อ่างทอง': 'Ang Thong',
    'ลพบุรี': 'Lopburi',
    'สิงห์บุรี': 'Sing Buri',
    'ชัยนาท': 'Chai Nat',
    'สระบุรี': 'Saraburi',
    'ชลบุรี': 'Chonburi',
    'ระยอง': 'Rayong',
    'จันทบุรี': 'Chanthaburi',
    'ตราด': 'Trat',
    'ฉะเชิงเทรา': 'Chachoengsao',
    'ปราจีนบุรี': 'Prachinburi',
    'นครนายก': 'Nakhon Nayok',
    'สระแก้ว': 'Sa Kaeo',
    'นครราชสีมา': 'Nakhon Ratchasima',
    'บุรีรัมย์': 'Buriram',
    'สุรินทร์': 'Surin',
    'ศรีสะเกษ': 'Sisaket',
    'อุบลราชธานี': 'Ubon Ratchathani',
    'ยโสธร': 'Yasothon',
    'ชัยภูมิ': 'Chaiyaphum',
    'อำนาจเจริญ': 'Amnat Charoen',
    'บึงกาฬ': 'Bueng Kan',
    'หนองบัวลำภู': 'Nong Bua Lamphu',
    'ขอนแก่น': 'Khon Kaen',
    'อุดรธานี': 'Udon Thani',
    'เลย': 'Loei',
    'หนองคาย': 'Nong Khai',
    'มหาสารคาม': 'Maha Sarakham',
    'ร้อยเอ็ด': 'Roi Et',
    'กาฬสินธุ์': 'Kalasin',
    'สกลนคร': 'Sakon Nakhon',
    'นครพนม': 'Nakhon Phanom',
    'มุกดาหาร': 'Mukdahan',
    'เชียงใหม่': 'Chiang Mai',
    'ลำพูน': 'Lamphun',
    'ลำปาง': 'Lampang',
    'อุตรดิตถ์': 'Uttaradit',
    'แพร่': 'Phrae',
    'น่าน': 'Nan',
    'พะเยา': 'Phayao',
    'เชียงราย': 'Chiang Rai',
    'แม่ฮ่องสอน': 'Mae Hong Son',
    'นครสวรรค์': 'Nakhon Sawan',
    'อุทัยธานี': 'Uthai Thani',
    'กำแพงเพชร': 'Kamphaeng Phet',
    'ตาก': 'Tak',
    'สุโขทัย': 'Sukhothai',
    'พิษณุโลก': 'Phitsanulok',
    'พิจิตร': 'Phichit',
    'เพชรบูรณ์': 'Phetchabun',
    'ราชบุรี': 'Ratchaburi',
    'กาญจนบุรี': 'Kanchanaburi',
    'สุพรรณบุรี': 'Suphan Buri',
    'นครปฐม': 'Nakhon Pathom',
    'สมุทรสาคร': 'Samut Sakhon',
    'สมุทรสงคราม': 'Samut Songkhram',
    'เพชรบุรี': 'Phetchaburi',
    'ประจวบคีรีขันธ์': 'Prachuap Khiri Khan',
    'นครศรีธรรมราช': 'Nakhon Si Thammarat',
    'กระบี่': 'Krabi',
    'พังงา': 'Phang Nga',
    'ภูเก็ต': 'Phuket',
    'สุราษฎร์ธานี': 'Surat Thani',
    'ระนอง': 'Ranong',
    'ชุมพร': 'Chumphon',
    'สงขลา': 'Songkhla',
    'สตูล': 'Satun',
    'ตรัง': 'Trang',
    'พัทลุง': 'Phatthalung',
    'ปัตตานี': 'Pattani',
    'ยะลา': 'Yala',
    'นราธิวาส': 'Narathiwat',
}


# ---------------------------------------------------------------------------
# 2. Known Amphoe, Tambon, Hydrological, & Engineering Entities
# ---------------------------------------------------------------------------

KNOWN_ADMIN_GAZETTEER: dict[str, dict[str, str]] = {
    # Amphoe (Districts)
    'บ่อไร่': {'en': 'Bo Rai District', 'type': 'DISTRICT', 'province': 'Trat'},
    'เขาสมิง': {'en': 'Khao Saming District', 'type': 'DISTRICT', 'province': 'Trat'},
    'หาดใหญ่': {'en': 'Hat Yai District', 'type': 'DISTRICT', 'province': 'Songkhla'},
    'คลองหอยโข่ง': {'en': 'Khlong Hoi Khong District', 'type': 'DISTRICT', 'province': 'Songkhla'},
    'สะบ้าย้อย': {'en': 'Saba Yoi District', 'type': 'DISTRICT', 'province': 'Songkhla'},
    'สะเดา': {'en': 'Sadao District', 'type': 'DISTRICT', 'province': 'Songkhla'},
    'สิงหนคร': {'en': 'Singhanakhon District', 'type': 'DISTRICT', 'province': 'Songkhla'},
    'รัตภูมิ': {'en': 'Rattaphum District', 'type': 'DISTRICT', 'province': 'Songkhla'},
    'ควนเนียง': {'en': 'Khuan Niang District', 'type': 'DISTRICT', 'province': 'Songkhla'},
    'หัวไทร': {'en': 'Hua Sai District', 'type': 'DISTRICT', 'province': 'Nakhon Si Thammarat'},
    'เขาพนม': {'en': 'Khao Phanom District', 'type': 'DISTRICT', 'province': 'Krabi'},
    'คลองท่อม': {'en': 'Khlong Thom District', 'type': 'DISTRICT', 'province': 'Krabi'},
    'อ่าวลึก': {'en': 'Ao Luek District', 'type': 'DISTRICT', 'province': 'Krabi'},
    'พุนพิน': {'en': 'Phunphin District', 'type': 'DISTRICT', 'province': 'Surat Thani'},
    'เวียงสระ': {'en': 'Wiang Sa District', 'type': 'DISTRICT', 'province': 'Surat Thani'},
    'พระแสง': {'en': 'Phra Saeng District', 'type': 'DISTRICT', 'province': 'Surat Thani'},
    'เคียนซา': {'en': 'Khian Sa District', 'type': 'DISTRICT', 'province': 'Surat Thani'},
    'บ้านนาเดิม': {'en': 'Ban Na Doem District', 'type': 'DISTRICT', 'province': 'Surat Thani'},
    'นาเดิม': {'en': 'Ban Na Doem District', 'type': 'DISTRICT', 'province': 'Surat Thani'},
    'แหลมงอบ': {'en': 'Laem Ngop District', 'type': 'DISTRICT', 'province': 'Trat'},
    'เกาะช้าง': {'en': 'Ko Chang District', 'type': 'DISTRICT', 'province': 'Trat'},
    'นครชัยศรี': {'en': 'Nakhon Chai Si District', 'type': 'DISTRICT', 'province': 'Nakhon Pathom'},
    'สามพราน': {'en': 'Sam Phran District', 'type': 'DISTRICT', 'province': 'Nakhon Pathom'},
    'กระทุ่มแบน': {'en': 'Krathum Baen District', 'type': 'DISTRICT', 'province': 'Samut Sakhon'},
    'บางสะพาน': {'en': 'Bang Saphan District', 'type': 'DISTRICT', 'province': 'Prachuap Khiri Khan'},
    'สุไหงโก-ลก': {'en': 'Su-ngai Kolok District', 'type': 'DISTRICT', 'province': 'Narathiwat'},
    'ปากพนัง': {'en': 'Pak Phanang District', 'type': 'DISTRICT', 'province': 'Nakhon Si Thammarat'},
    'เวียงป่าเป้า': {'en': 'Wiang Pa Pao District', 'type': 'DISTRICT', 'province': 'Chiang Rai'},
    'เมืองชุมพร': {'en': 'Mueang Chumphon District', 'type': 'DISTRICT', 'province': 'Chumphon'},
    'เมืองพัทลุง': {'en': 'Mueang Phatthalung District', 'type': 'DISTRICT', 'province': 'Phatthalung'},
    'เมืองนครศรีธรรมราช': {'en': 'Mueang Nakhon Si Thammarat District', 'type': 'DISTRICT', 'province': 'Nakhon Si Thammarat'},
    'เมืองตรัง': {'en': 'Mueang Trang District', 'type': 'DISTRICT', 'province': 'Trang'},
    'เมืองเพชรบุรี': {'en': 'Mueang Phetchaburi District', 'type': 'DISTRICT', 'province': 'Phetchaburi'},
    'เมืองนราธิวาส': {'en': 'Mueang Narathiwat District', 'type': 'DISTRICT', 'province': 'Narathiwat'},
    'เมืองเชียงใหม่': {'en': 'Mueang Chiang Mai District', 'type': 'DISTRICT', 'province': 'Chiang Mai'},

    # Tambon (Subdistricts)
    'สะตอ': {'en': 'Sato Subdistrict', 'type': 'SUBDISTRICT', 'district': 'Khao Saming', 'province': 'Trat'},
    'บ่อพลอย': {'en': 'Bo Phloi Subdistrict', 'type': 'SUBDISTRICT', 'district': 'Bo Rai', 'province': 'Trat'},
    'หนองบอน': {'en': 'Nong Bon Subdistrict', 'type': 'SUBDISTRICT', 'district': 'Bo Rai', 'province': 'Trat'},
    'ด่านชุมพล': {'en': 'Dan Chumphon Subdistrict', 'type': 'SUBDISTRICT', 'district': 'Bo Rai', 'province': 'Trat'},
    'บางปิด': {'en': 'Bang Pit Subdistrict', 'type': 'SUBDISTRICT', 'district': 'Laem Ngop', 'province': 'Trat'},
    'บ้านโป่ง': {'en': 'Ban Pong Subdistrict', 'type': 'SUBDISTRICT', 'district': 'Wiang Pa Pao', 'province': 'Chiang Rai'},
    'บ้านบริดอ': {'en': 'Ban Barido', 'type': 'SUBDISTRICT', 'province': 'Pattani'},

    # Villages & Communities
    'บ้านห้วยหินลาดใน': {'en': 'Ban Huai Hin Lat Nai', 'type': 'VILLAGE', 'district': 'Wiang Pa Pao', 'province': 'Chiang Rai'},
    'บ้านห้วยทรายขาว': {'en': 'Ban Huai Sai Khao', 'type': 'VILLAGE', 'district': 'Wiang Pa Pao', 'province': 'Chiang Rai'},
    'บ้านห้วยมะเดื่อ': {'en': 'Ban Huai Maduea', 'type': 'VILLAGE', 'district': 'Wiang Pa Pao', 'province': 'Chiang Rai'},
    'บ้านหินลาดนอก': {'en': 'Ban Hin Lat Nok', 'type': 'VILLAGE', 'district': 'Wiang Pa Pao', 'province': 'Chiang Rai'},
    'บ้านสามกุลา': {'en': 'Ban Sam Kula', 'type': 'VILLAGE', 'district': 'Wiang Pa Pao', 'province': 'Chiang Rai'},
    'บ้านทุ่งกรบอก': {'en': 'Ban Thung Krobok', 'type': 'VILLAGE', 'district': 'Khao Saming', 'province': 'Trat'},
    'บ้านบางเบ้า': {'en': 'Bang Bao Village', 'type': 'VILLAGE', 'district': 'Ko Chang', 'province': 'Trat'},
    'บางเบ้า': {'en': 'Bang Bao Village', 'type': 'VILLAGE', 'district': 'Ko Chang', 'province': 'Trat'},
    'บ้านปากคลองบางกระดาน': {'en': 'Pak Khlong Bang Kradan Village', 'type': 'VILLAGE', 'district': 'Laem Ngop', 'province': 'Trat'},
    'ปากคลองบางกระดาน': {'en': 'Pak Khlong Bang Kradan Village', 'type': 'VILLAGE', 'district': 'Laem Ngop', 'province': 'Trat'},
    'บ้านศาลาลุงทอง': {'en': 'Sala Lung Thong Village', 'type': 'VILLAGE', 'district': 'Hat Yai', 'province': 'Songkhla'},
    'ศาลาลุงทอง': {'en': 'Sala Lung Thong Village', 'type': 'VILLAGE', 'district': 'Hat Yai', 'province': 'Songkhla'},

    # Hydrological Features & Infrastructure
    'แม่น้ำเจ้าพระยา': {'en': 'Chao Phraya River', 'type': 'RIVER', 'province': 'Bangkok'},
    'เจ้าพระยา': {'en': 'Chao Phraya River', 'type': 'RIVER', 'province': 'Bangkok'},
    'แม่น้ำวัง': {'en': 'Wang River', 'type': 'RIVER', 'province': 'Lampang'},
    'แม่น้ำปิง': {'en': 'Ping River', 'type': 'RIVER', 'province': 'Chiang Mai'},
    'แม่น้ำตรัง': {'en': 'Trang River', 'type': 'RIVER', 'province': 'Trang'},
    'แม่น้ำปัตตานี': {'en': 'Pattani River', 'type': 'RIVER', 'province': 'Pattani'},
    'คลองบางกอก': {'en': 'Bangkok Canal', 'type': 'CANAL', 'province': 'Bangkok'},
    'คลองมหาสวัสดิ์': {'en': 'Maha Sawat Canal', 'type': 'CANAL', 'province': 'Nakhon Pathom'},
    'มหาสวัสดิ์': {'en': 'Maha Sawat Canal', 'type': 'CANAL', 'province': 'Nakhon Pathom'},
    'คลองหัววัง-พนังตัก': {'en': 'Hua Wang-Phanang Tak Canal', 'type': 'CANAL', 'province': 'Chumphon'},
    'คลองระบายน้ำลำเบ็ด': {'en': 'Lam Bet Drainage Canal', 'type': 'CANAL', 'province': 'Phatthalung'},
    'คลองลำเบ็ด': {'en': 'Lam Bet Canal', 'type': 'CANAL', 'province': 'Phatthalung'},
    'คลองระบายน้ำ ร.1': {'en': 'R1 Drainage Canal', 'type': 'CANAL', 'province': 'Songkhla'},
    'คลองสะตอ': {'en': 'Sato Canal', 'type': 'CANAL', 'district': 'Khao Saming', 'province': 'Trat'},
    'คลองชุมพร': {'en': 'Khlong Chumphon Canal', 'type': 'CANAL', 'province': 'Chumphon'},
    'ลุ่มน้ำเพชรบุรีตอนล่าง': {'en': 'Lower Phetchaburi River Basin', 'type': 'BASIN', 'province': 'Phetchaburi'},
    'ลุ่มน้ำคลองชุมพร': {'en': 'Khlong Chumphon River Basin', 'type': 'BASIN', 'province': 'Chumphon'},
    'ลุ่มน้ำปากพนัง': {'en': 'Pak Phanang River Basin', 'type': 'BASIN', 'province': 'Nakhon Si Thammarat'},
    'เทือกเขาบรรทัด': {'en': 'Banthat Mountain Range', 'type': 'MOUNTAIN', 'province': 'Trat'},
    'สะพานนวรัตน์': {'en': 'Nawarat Bridge', 'type': 'STRUCTURE', 'province': 'Chiang Mai'},
    'ประตูระบายน้ำบางนราตอนบน': {'en': 'Upper Bang Nara Sluice Gate', 'type': 'INFRASTRUCTURE', 'province': 'Narathiwat'},
    'ประตูระบายน้ำคลองลำเบ็ด': {'en': 'Lam Bet Canal Sluice Gate', 'type': 'INFRASTRUCTURE', 'province': 'Phatthalung'},
    'ประตูระบายน้ำแม่น้ำตรัง': {'en': 'Trang River Sluice Gate', 'type': 'INFRASTRUCTURE', 'province': 'Trang'},
    # National Dams & Major Rivers (Canonical Nationwide Resolution)
    'เขื่อนเจ้าพระยา': {'en': 'Chao Phraya Dam', 'type': 'INFRASTRUCTURE', 'province': 'Chai Nat'},
    'เขื่อนภูมิพล': {'en': 'Bhumibol Dam', 'type': 'INFRASTRUCTURE', 'province': 'Tak'},
    'เขื่อนสิริกิติ์': {'en': 'Sirikit Dam', 'type': 'INFRASTRUCTURE', 'province': 'Uttaradit'},
    'เขื่อนป่าสักชลสิทธิ์': {'en': 'Pasak Jolasid Dam', 'type': 'INFRASTRUCTURE', 'province': 'Lopburi'},
    'แม่น้ำโขง': {'en': 'Mekong River', 'type': 'RIVER', 'province': 'Nakhon Phanom'},
    'แม่น้ำยม': {'en': 'Yom River', 'type': 'RIVER', 'province': 'Sukhothai'},
    'แม่น้ำน่าน': {'en': 'Nan River', 'type': 'RIVER', 'province': 'Nan'},
    'แม่น้ำชี': {'en': 'Chi River', 'type': 'RIVER', 'province': 'Khon Kaen'},
    'แม่น้ำมูล': {'en': 'Mun River', 'type': 'RIVER', 'province': 'Ubon Ratchathani'},
    'แม่น้ำป่าสัก': {'en': 'Pa Sak River', 'type': 'RIVER', 'province': 'Saraburi'},
    'แม่น้ำท่าจีน': {'en': 'Tha Chin River', 'type': 'RIVER', 'province': 'Suphan Buri'},
    'ทำเนียบรัฐบาล': {'en': 'Dusit District', 'type': 'DISTRICT', 'province': 'Bangkok'},
    'กระทรวงการคลัง': {'en': 'Phaya Thai District', 'type': 'DISTRICT', 'province': 'Bangkok'},
}

# Load verified 427-district OpenStreetMap Thailand Amphoe Gazetteer separately
# (Used for prefix-guarded district extraction & canonical District -> Province lookup without false substring matches on short words like 'คง'/'สอง')
AMPHOE_PROVINCE_GAZETTEER: dict[str, dict[str, str]] = {}
_AMPHOE_GAZ_PATH = Path(__file__).resolve().parent / "thai_amphoe_gazetteer.json"
if _AMPHOE_GAZ_PATH.exists():
    try:
        with open(_AMPHOE_GAZ_PATH, "r", encoding="utf-8") as _f:
            AMPHOE_PROVINCE_GAZETTEER = json.load(_f)
    except Exception:
        AMPHOE_PROVINCE_GAZETTEER = {}


# ---------------------------------------------------------------------------
# 3. Domain Glossary for Agencies & Flood Terminology
# ---------------------------------------------------------------------------

DOMAIN_AGENCIES_GLOSSARY: dict[str, str] = {
    'สำนักงานทรัพยากรน้ำแห่งชาติ': 'Office of the National Water Resources (ONWR)',
    'สทนช.': 'Office of the National Water Resources (ONWR)',
    'กรมชลประทาน': 'Royal Irrigation Department (RID)',
    'ชป.': 'Royal Irrigation Department (RID)',
    'กรมป้องกันและบรรเทาสาธารณภัย': 'Department of Disaster Prevention and Mitigation (DDPM)',
    'สำนักงานป้องกันและบรรเทาสาธารณภัย': 'Department of Disaster Prevention and Mitigation (DDPM)',
    'ปภ.': 'Department of Disaster Prevention and Mitigation (DDPM)',
    'กรมทางหลวงชนบท': 'Department of Rural Roads (DRR)',
    'ทช.': 'Department of Rural Roads (DRR)',
    'กรมโยธาธิการและผังเมือง': 'Department of Public Works and Town & Country Planning (DPT)',
    'ยผ.': 'Department of Public Works and Town & Country Planning (DPT)',
    'ศูนย์ปฏิบัติการช่วยเหลือผู้ประสบภัย วาตภัย และดินโคลนถล่ม': 'Flood, Storm and Landslide Disaster Relief Operations Center',
    'ศปช.': 'Flood, Storm and Landslide Disaster Relief Operations Center (FSLROC)',
    'ธนาคารเพื่อการเกษตรและสหกรณ์': 'Bank for Agriculture and Agricultural Cooperatives (BAAC)',
    'ธกส.': 'Bank for Agriculture and Agricultural Cooperatives (BAAC)',
}


# ---------------------------------------------------------------------------
# 4. Transliteration Helper (RTGS - Royal Thai General System)
# ---------------------------------------------------------------------------

def transliterate_thai_name(name_th: str) -> str:
    """Transliterasi nama Thai ke alfabet Latin menggunakan aturan RTGS resmi (Royin) bebas sisa diakritik."""
    if not name_th or not name_th.strip():
        return ""
    try:
        rom = romanize(name_th.strip(), engine='royin')
    except Exception:
        try:
            rom = romanize(name_th.strip())
        except Exception:
            rom = name_th.strip()
    thai_mark_map = {
        "ะ": "a", "า": "a", "ิ": "i", "ี": "i", "ึ": "ue", "ื": "ue",
        "ุ": "u", "ู": "u", "เ": "e", "แ": "ae", "โ": "o", "ำ": "am",
        "ใ": "ai", "ไ": "ai", "็": "", "์": "", "่": "", "้": "", "๊": "", "๋": ""
    }
    for k_m, v_m in thai_mark_map.items():
        rom = rom.replace(k_m, v_m)
    rom = re.sub(r'[\u0E00-\u0E7F]+', '', rom)
    cleaned = re.sub(r'\s+', ' ', rom).strip().title()
    return cleaned


# ---------------------------------------------------------------------------
# 5. Track 1: Thai Administrative & Geographic Entity Extractor (Optimized v2)
# ---------------------------------------------------------------------------

class ThaiLocationEntity(TypedDict):
    text_th: str
    text_en: str
    category: str
    confidence: float
    source: str


# Daftar stopword / partikel / kata kerja / kata sifat / unit yang tidak boleh menjadi nama tempat
ADMIN_STOPWORDS_PER_TOKEN: set[str] = {
    # Partikel, Konjungsi, Preposisi, Kata Hubung
    'ซึ่ง', 'โดย', 'ได้แก่', 'ดังนี้', 'และ', 'หรือ', 'ที่', 'ใน', 'มี', 'เป็น', 'อยู่',
    'ของ', 'ให้', 'ต่างๆ', 'ขนาด', 'เพิ่ม', 'เกิด', 'เข้า', 'ถูก', 'จึง', 'ร่วม', 'ภาค',
    'ภาคเหนือ', 'ภาคใต้', 'ภาคกลาง', 'ภาคอีสาน', 'รายงาน', 'ข้อมูล', 'พื้นที่', 'จมน้ำ',
    'จังหวัด', 'อำเภอ', 'ตำบล', 'แม่น้ำ', 'คลอง', 'เขต', 'ส่วน', 'ด้าน', 'หลาย', 'สาย',
    'ราย', 'แห่ง', 'คน', 'ศพ', 'ระบุ', 'พบว่า', 'เปิดเผย', 'สำรวจ', 'ช่วยเหลือ', 'ประชาชน',
    'ว่า', 'ได้รับ', 'เสียหาย', 'รุนแรง', 'แตก', 'พัง', 'ถล่ม', 'ดับ', 'ตาย', 'เจ็บ',
    'สูญหาย', 'อพยพ', 'เตือน', 'เฝ้าระวัง', 'ตรวจ', 'ชี้', 'แจง', 'กล่าว', 'เผย', 'เตือนภัย',
    'ประกาศ', 'การ', 'การปกครอง', 'ภายใต้', 'ออกไป', 'ยัง', 'จาก', 'สู่', 'ถึง', 'เพื่อ',
    'กับ', 'จะ', 'ต้อง', 'แล้ว', 'มาก', 'น้อย', 'สูง', 'ต่ำ', 'หนัก', 'ลด', 'ไหล', 'ท่วม',
    'หลาก', 'ล้น', 'เอ่อ', 'ระดับ', 'ปริมาณ', 'สะสม', 'ต่อเนื่อง', 'ขึ้น', 'ลง', 'ตน',
    'พวก', 'เขา', 'เรา', 'ท่าน', 'นาย', 'นาง', 'น.ส.', 'ด.ช.', 'ด.ญ.', 'เจ้าหน้าที่',
    'ชาวบ้าน', 'ผู้ประสบภัย', 'เหยื่อ', 'ครัวเรือน', 'หลัง', 'หมู่', 'หมู่ที่', 'บ้านเรือน',
    'อย่าง', 'ความ', 'ความเสียหาย', 'รอย', 'รอยแตก', 'อุ้มน้ำ', 'รับน้ำ', 'ขนาดกลาง',
    'ขนาดใหญ่', 'ขนาดเล็ก', 'ชั่วคราว', 'ถาวร', 'โครงการ', 'อาคาร', 'สะพาน', 'ถนน',
    'เส้นทาง', 'สัญจร', 'เข้า-ออก', 'เรือ', 'เรือท้องแบน', 'เมตร', 'เซนติเมตร', 'กิโลเมตร',
    'ไร่', 'งาน', 'ตารางวา', 'บาท', 'ล้านบาท', 'เวลา', 'ช่วง', 'วัน', 'เดือน', 'ปี',
    'วันนี้', 'เมื่อวาน', 'พรุ่งนี้', 'เช้า', 'บ่าย', 'เย็น', 'ค่ำ', 'ดึก', 'ขณะ', 'เมื่อ',
    'ติดตาม', 'เฝ้า', 'ระวัง', 'รับมือ', 'ผลกระทบ', 'เดือดร้อน', 'วิกฤต', 'สถานการณ์',
    'ส่งผล', 'ส่งผลให้', 'อ่วม', 'อ่วมหนัก', 'หนึ่ง', 'หนึ่งใน', 'สอง', 'สาม', 'สี่', 'ห้า',
    'อีก', 'อีกทั้ง', 'ยังมี', 'ทั้ง', 'ทั้งนี้', 'อัน', 'เนื่อง', 'มาจาก', 'ตลอด', 'ล่า',
    'สุด', 'ล่าสุด', 'ระดับน้ำ', 'มวลน้ำ', 'น้ำป่า', 'ฝนตก', 'ฝน', 'ตก', 'หนัก', 'น้ำท่วม',
    'ระบบ', 'ป้องกัน', 'ก่อสร้าง', 'ปรับปรุง', 'ขุด', 'ลอก', 'ระบาย', 'น้ำ', 'กักเก็บ',
    'ระยะ', 'ระยะที่', 'ระยะยาว', 'สัญจร', 'ตัดขาด', 'โลก', 'ภายนอก', 'กม.', 'ชป.', 'สทนช.',
    'ปภ.', 'ทช.', 'ยผ.', 'ศปช.', 'ธกส.', 'กทม.', 'อบต.', 'เทศบาล', 'อบจ.', 'จ.', 'อ.', 'ต.',
    'ชาติพันธุ์', 'กลุ่ม', 'เครือข่าย', 'ชมรม', 'สมาคม', 'สหกรณ์', 'บริษัท', 'ห้างร้าน',
    'ยังคง', 'เอ่อล้น', 'ล้นตลิ่ง', 'ชะลอ', 'แบบ', 'เรียลไทม์', 'อันดับ', 'อันดับที่',
    'ริม', 'ริมแม่น้ำ', 'ริมคลอง', 'ริมน้ำ', 'ริมฝั่ง', 'ริมถนน', 'ข้าง', 'ใกล้', 'รอบ',
    'หน้า', 'หลัง', 'นอก', 'ใน',
    # Tambahan Stopwords Baru (Scaling Test 50 Artikel)
    'ท่อระบายน้ำ', 'อ่างเก็บน้ำ', 'เขื่อน', 'ประตูระบายน้ำ', 'ทางระบายน้ำ',
    'สถานีสูบน้ำ', 'เครื่องสูบน้ำ', 'เครื่องจักรกล', 'เครื่องจักร', 'จัดซื้อ',
    'ต่ำกว่า', 'ต่ำกว่าตลิ่ง', 'สูงกว่า', 'สูงกว่าตลิ่ง', 'เพิ่มขึ้น', 'ลดลง',
    'จุดเสี่ยง', 'เยียวยา', 'งบประมาณ', 'ฉุกเฉิน', 'ไฟเขียว', 'รับทราบ',
    'แต่เท่าที่', 'เดิมไม่สามารถ', 'ได้สร้าง', 'ได้ร่วม', 'ร่วมกับ',
    'ที่อยู่อาศัย', 'ประจำ', 'ไม่ลดลง', 'ได้เอง', 'เพราะ', 'จัดส่ง',
    'ความมั่นคง', 'เป็นสำคัญ', 'รีบสร้าง', 'เนื่องจาก', 'ครอบคลุม', 'พร้อมเร่ง',
    'โทรศัพท์ติดต่อ', 'รู้สึกอึดอัดใจ', 'ปมหักหัวคิว', 'ไฟเขียวงบฉุกเฉิน',
    'ไฟเขียวงบกว่า', 'หัวไทรสั่ง', 'หัวไทรพัก', 'หัวไทรได้', 'สั่งพักหน้าที่',
    'ผู้ใหญ่บ้าน', 'เพื่อนบ้าน',
    # Verb & headline delimiters to avoid merging into location names
    'พบ', 'ลุย', 'เร่ง', 'จ่อ', 'เผย', 'เข้า', 'เห็น', 'เจอ', 'ติด', 'ค้าง',
    'กระทบ', 'ประกอบด้วย', 'ใช้', 'ไป', 'รถ', 'นาน', 'บาดาล', 'จมบาดาล', 'ตามมา', 'ติดๆ',
    'บริเวณ', 'สถานีตำรวจ', 'โรงพยาบาล', 'โรงเรียน', 'ตลาด', 'คลี่คลาย', 'ปกติ', 'เตรียม', 'พร้อม',
    'ธรรมนัส', 'พรหมเผ่า', 'ณัฐพล', 'นาคพาณิชย์', 'ประยุทธ์', 'จันทร์โอชา', 'อนุทิน', 'แพทองธาร',
}

FOREIGN_INDICATORS: set[str] = {
    'จีน', 'ประเทศจีน', 'ไต้หวัน', 'ฮ่องกง', 'ญี่ปุ่น', 'เกาหลี', 'อินเดีย',
    'สหรัฐ', 'ยุโรป', 'มณฑล', 'กว่างซี', 'หนานหนิง', 'เปรู', 'เมียนมา', 'พม่า',
    'ฟิลิปปินส์', 'อินโดนีเซีย', 'มาเลเซีย', 'กัมพูชา', 'ลาว', 'บังกลาเทศ',
    'เนปาล', 'ปากีสถาน', 'เวียดนาม', 'เนเธอร์แลนด์'
}

THAI_DOMESTIC_INDICATORS: set[str] = {
    'ไทย', 'ประเทศไทย', 'กทม.', 'กรุงเทพ', 'กรุงฯ', 'ภาคใต้', 'ภาคเหนือ',
    'ภาคกลาง', 'ภาคอีสาน', 'ภาคตะวันออก', 'ปภ.', 'สทนช.', 'ชป.', 'ทช.',
    'จ.', 'จังหวัด', 'อำเภอ', 'อ.', 'ตำบล', 'ต.', 'หมู่บ้าน'
}


def is_foreign_article(text: str) -> bool:
    """
    Deteksi apakah artikel membahas kejadian luar negeri (bukan banjir Thailand).
    Dilengkapi heuristik: jika artikel menyebut negara asing tetapi JUGA menyebut
    nama provinsi/lokasi Thailand atau konteks bantuan domestik, jangan tandai foreign.
    """
    if not text:
        return False

    snippet = text[:350]

    # Cek apakah ada foreign keyword
    found_foreign = [kw for kw in FOREIGN_INDICATORS if kw in snippet]
    if not found_foreign:
        return False

    # Cek apakah ada provinsi Thailand di snippet
    found_provinces = [p for p in THAI_PROVINCES_GAZETTEER if p in snippet and p not in ['เลย', 'ตาก', 'แพร่', 'น่าน']]
    for short_p in ['เลย', 'ตาก', 'แพร่', 'น่าน']:
        if re.search(rf'(?:จังหวัด|จ\.)\s*{short_p}', snippet):
            found_provinces.append(short_p)

    # Cek indikator domestik Thailand
    found_thai_indicators = [ind for ind in THAI_DOMESTIC_INDICATORS if ind in snippet]

    # Jika ada nama provinsi Thailand eksplisit di lead -> DOMESTIK THAILAND
    if found_provinces:
        return False

    # Jika ada indikator domestik kuat (misal กทม., กรุงฯ, ปภ., สทนช., ภาคใต้) -> DOMESTIK THAILAND
    if found_thai_indicators:
        first_line = snippet.split('\n')[0]
        has_thai_in_title = any(ind in first_line for ind in found_thai_indicators)
        # Jika judul secara dominan tentang bencana negara asing tanpa indikator Thai di judul
        if not has_thai_in_title and any(kw in first_line for kw in ['จีน', 'เปรู', 'กว่างซี', 'หนานหนิง', 'มณฑล', 'พม่า', 'ฟิลิปปินส์']):
            return True
        return False

    return True


def extract_thai_locations(text: str) -> list[dict]:
    """
    Ekstrak entitas lokasi administratif dan hidrologi langsung dari teks Thai asli (Track 1).
    Menggabungkan:
    1. Pencocokan 77 provinsi resmi (Strict Gazetteer — tidak ada tebakan RTGS untuk provinsi)
    2. Pencocokan gazetteer amphoe/tambon/hidrologi terverifikasi
    3. Filter cakupan internasional (artikel luar negeri di-skip dari pattern RTGS Thai)
    4. Ekstraksi kandidat berbasis word_tokenize per-token guard untuk nama lokal baru
    """
    if not text:
        return []

    locations: dict[str, dict] = {}

    def _add_loc(text_th: str, text_en: str, category: str, confidence: float, source: str):
        key = f"{text_th}_{category}"
        if key not in locations or confidence > locations[key]['confidence']:
            locations[key] = {
                'text_th': text_th,
                'text_en': text_en,
                'category': category,
                'confidence': confidence,
                'source': source,
            }

    # 1. Match 77 Thai Provinces (Strict Authoritative Gazetteer)
    for p_th, p_en in THAI_PROVINCES_GAZETTEER.items():
        if p_th in text:
            # Filter kata pendek seperti 'เลย', 'ตาก', 'แพร่', 'น่าน' agar tidak false match
            if p_th in ['เลย', 'ตาก', 'แพร่', 'น่าน']:
                if re.search(rf'(?:จังหวัด|จ\.)\s*{p_th}', text) or re.search(rf'[\s,(]{p_th}[\s,)]', text):
                    _add_loc(p_th, f"{p_en} Province", 'PROVINCE', 1.0, 'PROVINCE_GAZETTEER')
            else:
                _add_loc(p_th, f"{p_en} Province", 'PROVINCE', 1.0, 'PROVINCE_GAZETTEER')

    # 2. Match Known Curated Amphoe, Tambon, & Hydrological features
    for k_th, meta in KNOWN_ADMIN_GAZETTEER.items():
        if k_th in text:
            _add_loc(k_th, meta['en'], meta['type'], 0.98, 'ADMIN_GAZETTEER')

    # 2b. Match Verified 427 Amphoes when explicitly prefixed by อำเภอ / อ. / เขต (prevents short verb/number collisions)
    for amp_th, meta in AMPHOE_PROVINCE_GAZETTEER.items():
        if amp_th in text and re.search(rf'(?<![ก-ฮ\u0E00-\u0E7F\.])(?:อำเภอ|อ\.|เขต)\s*{re.escape(amp_th)}', text):
            _add_loc(amp_th, meta['en'], meta['type'], 0.98, 'AMPHOE_OSM_GAZETTEER')

    # 3. Context Filter: Untuk berita luar negeri (China, dll.), skip pattern RTGS Thai
    #    dan biarkan Track 2 (BERT NER) mengekstrak toponim internasional.
    if is_foreign_article(text):
        return list(locations.values())

    # 4. Pattern Extraction untuk entitas administratif lokal baru (dengan tokenized boundaries)
    clean_text = text

    # Pre-clean pangkat militer/kepolisian, gelar, dan akronim organisasi resmi yang berisiko bentrok dengan 'อ.'/'ต.'/'จ.'
    clean_text = re.sub(
        r'(?:พล\.ต\.อ\.|พล\.ต\.ท\.|พล\.ต\.ต\.|พล\.ร\.อ\.|พล\.อ\.อ\.|พล\.อ\.|พล\.ท\.|พล\.ต\.|'
        r'พ\.ต\.อ\.|พ\.ต\.ท\.|พ\.ต\.ต\.|พ\.อ\.|พ\.ท\.|พ\.ต\.|ร\.ต\.อ\.|ร\.อ\.|ร\.ท\.|ร\.ต\.|'
        r'จ\.ส\.อ\.|ส\.ต\.อ\.|กอ\.รมน\.|ศปช\.|รมว\.|รมช\.|ผอ\.|ส\.ส\.|ส\.ว\.|ดร\.)\s*[ก-ฮ\u0E00-\u0E7F]*',
        ' ',
        clean_text,
    )
    clean_text = re.sub(r'กกต\.', ' ', clean_text)
    clean_text = re.sub(r'นอภ\.', ' ', clean_text)
    clean_text = re.sub(r'ผวจ\.', ' ', clean_text)
    clean_text = re.sub(r'อบจ\.', ' ', clean_text)
    clean_text = re.sub(r'อบต\.', ' ', clean_text)
    clean_text = re.sub(r'ส\.ก\.', ' ', clean_text)
    clean_text = re.sub(r'ส\.ข\.', ' ', clean_text)
    clean_text = re.sub(r'รพ\.', ' ', clean_text)
    clean_text = re.sub(r'ปภ\.', ' ', clean_text)
    clean_text = re.sub(r'สทนช\.', ' ', clean_text)
    clean_text = re.sub(r'ชป\.', ' ', clean_text)

    # Pre-clean generic compound nouns that frequently mislead pattern extractors
    clean_text = re.sub(r'ชาวบ้าน(?:\s*ในพื้นที่)?', ' ', clean_text)
    clean_text = re.sub(r'เพื่อนบ้าน', ' ', clean_text)
    clean_text = re.sub(r'\d+\s*หมู่บ้าน', ' ', clean_text)
    clean_text = re.sub(r'บ้านเรือน(?:\s*ประชาชน|\s*ของประชาชน|\s*ในพื้นที่)?', ' ', clean_text)
    clean_text = re.sub(r'บ้านพัก(?:\s*อาศัย)?', ' ', clean_text)
    clean_text = re.sub(r'บ้านจัดสรร', ' ', clean_text)

    prefix_patterns = [
        (r'(?<![ก-ฮ\u0E00-\u0E7F\.])(?:อำเภอ|อ\.)\s*', 'DISTRICT', 'District'),
        (r'(?<![ก-ฮ\u0E00-\u0E7F\.])(?:ตำบล|ต\.)\s*', 'SUBDISTRICT', 'Subdistrict'),
        (r'(?<![ก-ฮ\u0E00-\u0E7F\.])(?:บ้าน|ชุมชน)\s*', 'VILLAGE', 'Village'),
        (r'(?<![ก-ฮ\u0E00-\u0E7F\.])(?:แม่น้ำ|คลอง|ลุ่มน้ำ|อ่างเก็บน้ำ|เขื่อน|ประตูระบายน้ำ)\s*', 'HYDRO_BODY', ''),
    ]

    existing_thai_names = {l['text_th'] for l in locations.values()}

    for pref_pat, cat, suffix in prefix_patterns:
        for m in re.finditer(pref_pat, clean_text):
            start_pos = m.end()
            following_snippet = clean_text[start_pos : start_pos + 60]

            # Jika potongan teks diawali oleh entitas gazetteer yang sudah dikenali, jangan buat fragmen RTGS
            matched_known = False
            for known_name in sorted(existing_thai_names, key=len, reverse=True):
                if following_snippet.startswith(known_name):
                    matched_known = True
                    break
            if matched_known:
                continue

            # Tokenisasi kata menggunakan PyThaiNLP newmm engine
            tokens = word_tokenize(following_snippet, engine='newmm')
            cand_tokens = []
            for t in tokens:
                if not t or t.isspace():
                    # Delimiter whitespace / spasi menandai akhir batas proper noun administratif/hidrologis
                    break
                t_clean_token = t.strip()
                if not t_clean_token:
                    break
                # Hapus singkatan yang menempel
                t_clean = re.sub(r'^[จอต]\.$', '', t_clean_token)
                if not t_clean or t_clean_token in ADMIN_STOPWORDS_PER_TOKEN or re.match(r'^[\d\s\.\,\:\;\(\)\[\]\-\+\/\=\%\#\@\!\?\"\']+$', t_clean_token):
                    break
                if len(t_clean_token) < 2:
                    break
                cand_tokens.append(t_clean_token)
                if len(cand_tokens) >= 3:
                    break
            if cand_tokens:
                cand_th = ''.join(cand_tokens)
                cand_th = re.sub(r'[จอต]\.$', '', cand_th).strip()
                if len(cand_th) >= 4 and cand_th not in ADMIN_STOPWORDS_PER_TOKEN and not any(sw in cand_th for sw in ADMIN_STOPWORDS_PER_TOKEN):
                    is_sub = any(cand_th in ex for ex in existing_thai_names)
                    if not is_sub and cand_th not in existing_thai_names:
                        rtgs_name = transliterate_thai_name(cand_th)
                        full_en = f"{rtgs_name} {suffix}".strip() if suffix else rtgs_name
                        _add_loc(cand_th, full_en, cat, 0.85, 'RTGS_PATTERN')
                        existing_thai_names.add(cand_th)

    return list(locations.values())
