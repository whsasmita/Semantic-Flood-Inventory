# Panduan Deployment Multi-Service VPS Linux (Production Ready)
## Semantic Flood Inventory (SFi) Ecosystem

> **Peran & Standar:** Panduan ini disusun oleh Senior DevOps Engineer & Cloud Infrastructure Architect untuk deployment skala produksi pada VPS Linux (Ubuntu 22.04 / 24.04 LTS). Panduan ini mencakup orkestrasi 5 komponen ekosistem SFi, database relasional (MySQL), triple store semantik (Ontotext GraphDB), reverse proxy Nginx berkinerja tinggi, konfigurasi systemd, isolasi sumber daya (RAM/Swap/CPU), serta SSL/HTTPS gratis otomatis via Let's Encrypt.

---

## Daftar Isi
1. [Arsitektur Sistem & Spesifikasi Minimum VPS](#1-arsitektur-sistem--spesifikasi-minimum-vps)
2. [Topologi Port & Matriks Komponen](#2-topologi-port--matriks-komponen)
3. [Standar Struktur Direktori di VPS](#3-standar-struktur-direktori-di-vps)
4. [Persiapan Awal VPS & Hardening Lingkungan](#4-persiapan-awal-vps--hardening-lingkungan)
   - 4.1. Update Sistem & Dependensi Dasar
   - 4.2. Konfigurasi Firewall (UFW)
   - 4.3. Konfigurasi Swap Memory (Wajib untuk NLP & Build)
   - 4.4. Instalasi Runtimes (Python 3.10+, Node.js 20+, Java 17 OpenJDK)
5. [Deployment Infrastruktur Dasar: Database & Triple Store](#5-deployment-infrastruktur-dasar-database--triple-store)
   - 5.1. MySQL 8.0 (Setup Database `semantic_flood_db` & Import Schema)
   - 5.2. Ontotext GraphDB 10.x (Setup Service, Heap JVM, & Repository `flood-events-db`)
6. [Deployment 5 Komponen Aplikasi (Step-by-Step)](#6-deployment-5-komponen-aplikasi-step-by-step)
   - 6.1. Komponen 1: `Semantic-Flood-Inventory` (FastAPI NLP Microservice & Pipeline Core)
   - 6.2. Komponen 2: `sfi-admin-service` (Backend REST API)
   - 6.3. Komponen 3: `sfi-graphql-service` (GraphQL Gateway)
   - 6.4. Komponen 4: `sfi-admin-page` (Admin Web Dashboard - Static Build)
   - 6.5. Komponen 5: `sfi-frontend` (Public Web GIS / Knowledge Graph - Static Build)
7. [Strategi Eksekusi Pipeline NLP & Manajemen Beban (Batch Processing)](#7-strategi-eksekusi-pipeline-nlp--manajemen-beban-batch-processing)
8. [Konfigurasi Reverse Proxy Nginx & Routing](#8-konfigurasi-reverse-proxy-nginx--routing)
   - 8.1. Opsi A: Berbasis Subdomain (Direkomendasikan untuk Skala Besar)
   - 8.2. Opsi B: Berbasis Single Domain & Path-Prefix (Ekonomis)
   - 8.3. Header Keamanan, Buffer, dan Extended Timeout (NLP/SPARQL)
9. [Instalasi SSL / HTTPS Otomatis (Let's Encrypt Certbot)](#9-instalasi-ssl--https-otomatis-lets-encrypt-certbot)
10. [Checklist Verifikasi End-to-End & Health Check](#10-checklist-verifikasi-end-to-end--health-check)
11. [Playbook Troubleshooting Kendala Umum](#11-playbook-troubleshooting-kendala-umum)

---

## 1. Arsitektur Sistem & Spesifikasi Minimum VPS

Ekosistem **Semantic Flood Inventory (SFi)** terdiri dari perpaduan teknologi komputasi intensif (*heavy NLP transformer inference*, *geoparsing*, *triple store reasoning*) serta antarmuka web modern reaktif.

```
                     ┌─────────────────────────────────────────────────────────┐
                     │                    KLIEN / BROWSER                      │
                     └───────────────┬─────────────────────────┬───────────────┘
                                     │ HTTPS (Port 443)        │ HTTPS (Port 443)
                                     ▼                         ▼
        ┌──────────────────────────────────────────────────────────────────────────────┐
        │                          NGINX REVERSE PROXY & SSL                           │
        └───────┬───────────────────┬───────────────────┬───────────────────┬──────────┘
                │ /                 │ /admin            │ /api              │ /graphql
                ▼                   ▼                   ▼                   ▼
        ┌───────────────┐   ┌───────────────┐   ┌───────────────┐   ┌───────────────┐
        │ sfi-frontend  │   │sfi-admin-page │   │sfi-admin-serv │   │sfi-graphql-srv│
        │ Static HTML/JS│   │ Static HTML/JS│   │ Express API   │   │ Apollo GraphQL│
        │ (Root Nginx)  │   │ (Root Nginx)  │   │ (Port 5000)   │   │ (Port 4000)   │
        └───────────────┘   └───────────────┘   └───────┬───────┘   └───────┬───────┘
                                                        │                   │
                                          ┌─────────────┴─────┐             │
                                          │                   │             │
                                          ▼                   ▼             ▼
                                  ┌───────────────┐   ┌───────────────┐┌───────────────┐
                                  │ sfi-nlp-serv  │   │ MySQL 8.0     ││ Ontotext      │
                                  │ FastAPI/PyTorch   │ semantic_flood││ GraphDB       │
                                  │ (Port 8000)   │   │ (Port 3306)   ││ (Port 7200)   │
                                  └───────────────┘   └───────────────┘└───────────────┘
```

### Rekomendasi Spesifikasi Server (VPS):
* **OS:** Ubuntu 22.04 LTS atau 24.04 LTS (64-bit x86_64).
* **CPU:** Minimum 4 vCPU (Disarankan 6-8 vCPU jika inferensi NLLB-200 berjalan di CPU).
* **RAM:** 
  * Minimum: **8 GB RAM Fisik + 8 GB Swap Memory**.
  * Ideal: **16 GB RAM Fisik + 4 GB Swap Memory**.
* **Storage:** Minimum 50 GB SSD / NVMe (Model Hugging Face `nllb-200-distilled-1.3B` memakan ~5.5 GB disk, GraphDB data ~5 GB, Docker/Node dependencies ~3 GB).
* **Network:** Koneksi internet stabil tanpa limitasi request HTTP/HTTPS outbound (diperlukan untuk Hugging Face Hub, OpenStreetMap Nominatim, dan Apify Crawler).

---

## 2. Topologi Port & Matriks Komponen

Untuk menjaga keamanan tingkat tinggi, **hanya port 80 dan 443 (Nginx) serta port SSH (22 atau custom) yang boleh dibuka ke publik**. Semua service internal wajib diikat (*bound*) ke `127.0.0.1` (localhost).

| Komponen | Runtime / Engine | Port Internal | Ekspos Publik via Nginx | Fungsi Utama |
| :--- | :--- | :--- | :--- | :--- |
| **sfi-frontend** | Static Web (Vite/React) | File static | `https://sfi.domain.com/` | Web GIS publik & Visualizer Knowledge Graph |
| **sfi-admin-page** | Static Web (Vite/React) | File static | `https://admin.sfi.domain.com/` | Portal manajemen artikel, validasi, dan sync KG |
| **sfi-admin-service** | Node.js 20+ (Express) | `127.0.0.1:5000` | `https://admin-api.sfi.domain.com/api` | REST API, Auth JWT, Staging DB, GraphDB publisher |
| **sfi-graphql-service** | Node.js 20+ (Apollo) | `127.0.0.1:4000` | `https://graphql.sfi.domain.com/graphql` | GraphQL Gateway query ke SPARQL Ontotext GraphDB |
| **Semantic-Flood-Inventory** (NLP Microservice) | Python 3.10+ (FastAPI/Uvicorn) | `127.0.0.1:8000` | *Private Internal Only* | Inferensi NLLB, Dual-Track NER, Fusion & Geocoding |
| **MySQL Server** | MySQL 8.0 Engine | `127.0.0.1:3306` | *Private Internal Only* | Database relasional `semantic_flood_db` |
| **Ontotext GraphDB** | Java 17 JVM | `127.0.0.1:7200` | *Private Internal Only* (Opsional admin via SSH Tunnel) | Triple Store RDF/OWL & SPARQL 1.1 Endpoint |

---

## 3. Standar Struktur Direktori di VPS

Gunakan direktori standar `/opt/sfi` untuk isolasi aplikasi dan `/var/www/sfi` untuk build static frontend:

```
/opt/sfi/
├── Semantic-Flood-Inventory/        # Core NLP, Pipeline, & FastAPI Microservice
│   ├── .venv/                      # Python Virtual Environment
│   ├── .env                        # Environment variables NLP & DB
│   ├── data/                       # Dataset, cache OSM geocoder, & interim files
│   └── src/
├── sfi-admin-service/              # Node.js Express REST API
│   ├── node_modules/
│   ├── .env
│   └── database/schema.sql
├── sfi-graphql-service/            # Node.js Apollo GraphQL Gateway
│   ├── node_modules/
│   └── .env
├── sfi-admin-page/                 # Source code frontend Admin
│   ├── .env.production
│   └── dist/                       # Output build Vite
├── sfi-frontend/                   # Source code frontend Publik
│   ├── .env.production
│   └── dist/                       # Output build Vite
└── backups/                        # Tempat snapshot SQL & GraphDB exports

/opt/graphdb/                       # Instalasi Ontotext GraphDB Home & Data
/var/log/sfi/                       # Direktori terpusat log aplikasi (systemd/pm2)
/var/www/sfi/
├── frontend/                       # Symlink atau target copy sfi-frontend/dist
└── admin/                          # Symlink atau target copy sfi-admin-page/dist
```

---

## 4. Persiapan Awal VPS & Hardening Lingkungan

### 4.1. Update Sistem & Dependensi Dasar
Login sebagai `root` atau user dengan hak akses `sudo`, lalu jalankan:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y curl wget git build-essential ufw software-properties-common \
    htop fail2ban unzip libssl-dev libffi-dev pkg-config nginx certbot python3-certbot-nginx
```

### 4.2. Konfigurasi Firewall (UFW)
Amankan VPS dari akses liar port database dan internal microservice:

```bash
# Izinkan koneksi SSH (Ganti 22 jika Anda menggunakan custom port SSH)
sudo ufw allow OpenSSH

# Izinkan Nginx HTTP & HTTPS
sudo ufw allow 'Nginx Full'

# Pastikan default policy menolak incoming yang tidak diizinkan
sudo ufw default deny incoming
sudo ufw default allow outgoing

# Aktifkan UFW
sudo ufw enable
sudo ufw status verbose
```

### 4.3. Konfigurasi Swap Memory (Wajib untuk NLP & Build)
Model NLLB-200 1.3B dan proses bundling Vite React Compiler memerlukan lonjakan RAM (*memory spike*). Tanpa Swap yang cukup, kernel Linux akan memicu **OOM Killer** yang menghentikan proses Python/Node secara tiba-tiba.

Buat **8 GB Swap**:
```bash
# Periksa apakah sudah ada swap aktif
sudo swapon --show

# Jika belum ada atau masih kecil, buat 8GB swapfile
sudo fallocate -l 8G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile

# Pastikan swap otomatis aktif setelah server reboot
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# Optimasi swappiness kernel (nilai 20 ideal untuk VPS server dengan beban burst)
sudo sysctl vm.swappiness=20
sudo sysctl vm.vfs_cache_pressure=50
echo 'vm.swappiness=20' | sudo tee -a /etc/sysctl.conf
echo 'vm.vfs_cache_pressure=50' | sudo tee -a /etc/sysctl.conf
```

### 4.4. Instalasi Runtimes (Python 3.10+, Node.js 20+, Java 17)

```bash
# 1. Python 3 & Pip & venv
sudo apt install -y python3 python3-pip python3-venv python3-dev

# 2. Node.js 20.x LTS via NodeSource
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
sudo npm install -g pm2

# 3. Java OpenJDK 17 (Wajib untuk Ontotext GraphDB 10+)
sudo apt install -y openjdk-17-jdk-headless
java -version  # Pastikan OpenJDK 17 terdeteksi
```

---

## 5. Deployment Infrastruktur Dasar: Database & Triple Store

### 5.1. MySQL 8.0 (Database Relasional)

#### Langkah 1: Instalasi & Pengamanan MySQL
```bash
sudo apt install -y mysql-server
sudo systemctl enable --now mysql

# Jalankan pengamanan instalasi MySQL
sudo mysql_secure_installation
```

#### Langkah 2: Buat Database, User Khusus, & Import Schema
Buka MySQL shell:
```bash
sudo mysql
```

Jalankan perintah SQL berikut:
```sql
-- Buat database dengan encoding utf8mb4 standar SFi
CREATE DATABASE IF NOT EXISTS `semantic_flood_db` 
CHARACTER SET utf8mb4 
COLLATE utf8mb4_unicode_ci;

-- Buat user dedicated untuk aplikasi SFi (GANTI password_aman_sfi_2026!)
CREATE USER 'sfi_user'@'localhost' IDENTIFIED BY 'password_aman_sfi_2026';
GRANT ALL PRIVILEGES ON `semantic_flood_db`.* TO 'sfi_user'@'localhost';
FLUSH PRIVILEGES;
EXIT;
```

#### Langkah 3: Import Schema Database
Setelah repo `sfi-admin-service` di-clone ke `/opt/sfi/sfi-admin-service`:
```bash
mysql -u sfi_user -p semantic_flood_db < /opt/sfi/sfi-admin-service/database/schema.sql
```

Verifikasi tabel yang terbentuk:
```bash
mysql -u sfi_user -p -e "USE semantic_flood_db; SHOW TABLES;"
# Output yang diharapkan: articles, article_locations, article_impacts, article_times, sync_logs, users
```

---

### 5.2. Ontotext GraphDB 10.x (Triple Store & SPARQL)

Ontotext GraphDB menyimpan Knowledge Graph semantik berbasis ontologi OWL/RDF.

#### Langkah 1: Download & Ekstrak GraphDB
Unduh paket ZIP GraphDB Standalone Distribution (Free/SE Version 10.x) dari portal Ontotext, lalu upload ke VPS di `/tmp/graphdb.zip`.
```bash
sudo mkdir -p /opt/graphdb
sudo unzip /tmp/graphdb.zip -d /opt/graphdb
# Sesuaikan symlink jika folder hasil ekstrak memiliki nomor versi
sudo ln -s /opt/graphdb/graphdb-* /opt/graphdb/current
sudo chown -R $USER:$USER /opt/graphdb
```

#### Langkah 2: Setup Systemd Service untuk GraphDB
Buat file service di `/etc/systemd/system/graphdb.service`:
```bash
sudo nano /etc/systemd/system/graphdb.service
```

Isi konfigurasi berikut (alokasikan heap RAM 2GB - 4GB sesuai kapasitas server):
```ini
[Unit]
Description=Ontotext GraphDB Triple Store
After=network.target

[Service]
Type=simple
User=root
Environment="GDB_JAVA_OPTS=-Xmx3g -Xms1g -XX:+UseG1GC"
ExecStart=/opt/graphdb/current/bin/graphdb -Dgraphdb.home=/opt/graphdb/data
Restart=on-failure
RestartSec=10
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
```

Jalankan dan aktifkan service:
```bash
sudo mkdir -p /opt/graphdb/data
sudo systemctl daemon-reload
sudo systemctl enable --now graphdb
sudo systemctl status graphdb
```

#### Langkah 3: Buat Repository `flood-events-db`
GraphDB menyediakan REST API untuk pembuatan repositori otomatis. Buat file konfigurasi repository `repo-config.ttl`:
```turtle
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix rep: <http://www.openrdf.org/config/repository#> .
@prefix sr: <http://www.openrdf.org/config/repository/sail#> .
@prefix sail: <http://www.openrdf.org/config/sail#> .
@prefix owlim: <http://www.ontotext.com/trree/owlim#> .

[] a rep:Repository ;
    rep:repositoryID "flood-events-db" ;
    rdfs:label "Semantic Flood Inventory Knowledge Graph" ;
    rep:repositoryImpl [
        rep:repositoryType "openrdf:SailRepository" ;
        sr:sailImpl [
            sail:sailType "owlim:Sail" ;
            owlim:ruleset "rdfs-plus-optimized" ;
            owlim:storage-folder "storage" ;
            owlim:base-URL "http://example.org/ontology/flood#" ;
            owlim:defaultNS "http://example.org/ontology/flood#" ;
            owlim:entity-index-size "10000000" ;
            owlim:enable-context-index "true" ;
            owlim:enablePredicateList "true" ;
            owlim:in-memory-literal-properties "true" ;
            owlim:enable-fts-index "false"
        ]
    ] .
```

Kirim konfigurasi ke GraphDB REST API:
```bash
curl -X POST http://127.0.0.1:7200/rest/repositories \
     -H "Content-Type: multipart/form-data" \
     -F "config=@repo-config.ttl"
```

Verifikasi kesehatan endpoint GraphDB:
```bash
curl http://127.0.0.1:7200/repositories/flood-events-db/size
# Mengembalikan jumlah triple (awalnya triples dasar ontologi ~70)
```

---

## 6. Deployment 5 Komponen Aplikasi (Step-by-Step)

Clone kelima repositori ke dalam direktori kerja server `/opt/sfi/`:
```bash
sudo mkdir -p /opt/sfi /var/log/sfi /var/www/sfi/frontend /var/www/sfi/admin
sudo chown -R $USER:$USER /opt/sfi /var/log/sfi /var/www/sfi
cd /opt/sfi

# Clone repositori Anda (gunakan token / deploy key GitHub/GitLab Anda)
git clone <URL_REPO_SEMANTIC_FLOOD_INVENTORY> Semantic-Flood-Inventory
git clone <URL_REPO_SFI_ADMIN_SERVICE> sfi-admin-service
git clone <URL_REPO_SFI_GRAPHQL_SERVICE> sfi-graphql-service
git clone <URL_REPO_SFI_ADMIN_PAGE> sfi-admin-page
git clone <URL_REPO_SFI_FRONTEND> sfi-frontend
```

---

### 6.1. Komponen 1: `Semantic-Flood-Inventory` (FastAPI NLP Microservice)

Komponen ini menangani:
1. Translasi NLLB-200 (`facebook/nllb-200-distilled-1.3B` atau `600M`)
2. Ekstraksi NER Dual-Track (`dslim/bert-base-NER` + `thai_gazetteer`)
3. Hierarchical Fusion & OSM Nominatim Geocoding dengan Caching
4. REST API server `src/nlp_service/server.py` pada port 8000.

#### Langkah 1: Setup Python Virtual Environment & Install Dependensi
```bash
cd /opt/sfi/Semantic-Flood-Inventory
python3 -m venv .venv
source .venv/bin/activate

# Upgrade pip & packaging tools
pip install --upgrade pip setuptools wheel

# Install PyTorch CPU (atau CUDA jika VPS memiliki GPU khusus)
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu

# Install dependensi utama
pip install -r requirements.txt

# Install library web microservice & database client
pip install fastapi uvicorn pymysql python-dotenv pydantic requests
```

#### Langkah 2: Setup `.env`
Buat file `/opt/sfi/Semantic-Flood-Inventory/.env`:
```ini
# SFi NLP Service & Database Config
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=sfi_user
DB_PASSWORD=password_aman_sfi_2026
DB_NAME=semantic_flood_db

# Microservice Port & Host
NLP_PORT=8000
NLP_HOST=127.0.0.1

# Path Cache HuggingFace Model (agar tidak boros download saat restart)
HF_HOME=/opt/sfi/Semantic-Flood-Inventory/.cache/huggingface

# Pembatasan thread CPU PyTorch agar tidak menghabiskan seluruh resource CPU
OMP_NUM_THREADS=2
MKL_NUM_THREADS=2
```

#### Langkah 3: Pre-download Model AI (Mencegah Cold-Start Timeout)
Jalankan script python singkat untuk memvalidasi model terunduh sempurna ke disk:
```bash
python3 -c "
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM, pipeline
print('Downloading NLLB-200 Tokenizer & Model...')
AutoTokenizer.from_pretrained('facebook/nllb-200-distilled-1.3B')
print('Downloading BERT NER Tokenizer & Model...')
pipeline('ner', model='dslim/bert-base-NER')
print('Models verified successfully!')
"
```
> **Tips Optimasi VPS RAM Rendah (<8 GB):** Jika server Anda memiliki keterbatasan memori fisik, Anda dapat mengarahkan model translasi di `src/nlp/mt/nllb_processor.py` ke checkpoint yang lebih ringan: `facebook/nllb-200-distilled-600M` (~1.8 GB RAM footprint).

#### Langkah 4: Setup Systemd Service `sfi-nlp.service`
Buat file `/etc/systemd/system/sfi-nlp.service`:
```bash
sudo nano /etc/systemd/system/sfi-nlp.service
```

Isikan:
```ini
[Unit]
Description=SFi Python NLP and Geoparsing FastAPI Microservice
After=network.target mysql.service

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/opt/sfi/Semantic-Flood-Inventory
Environment="PATH=/opt/sfi/Semantic-Flood-Inventory/.venv/bin"
EnvironmentFile=/opt/sfi/Semantic-Flood-Inventory/.env
# Jalankan uvicorn dengan 1 worker untuk menghemat alokasi RAM PyTorch/Transformers
ExecStart=/opt/sfi/Semantic-Flood-Inventory/.venv/bin/uvicorn src.nlp_service.server:app --host 127.0.0.1 --port 8000 --workers 1 --timeout-keep-alive 300
Restart=always
RestartSec=5
StandardOutput=append:/var/log/sfi/nlp-service.log
StandardError=append:/var/log/sfi/nlp-service-err.log

[Install]
WantedBy=multi-user.target
```

Aktifkan service:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now sfi-nlp
sudo systemctl status sfi-nlp
```

---

### 6.2. Komponen 2: `sfi-admin-service` (Backend REST API)

Service ini mengelola autentikasi admin, staging artikel berita dari crawler/scraper, sinkronisasi ke GraphDB, serta orchestrasi pemrosesan NLP.

#### Langkah 1: Install Dependensi Node.js
```bash
cd /opt/sfi/sfi-admin-service
npm ci --omit=dev
```

#### Langkah 2: Setup File `.env`
Buat file `/opt/sfi/sfi-admin-service/.env`:
```ini
# Server Configuration
PORT=5000
NODE_ENV=production

# MySQL Database Configuration
DB_HOST=127.0.0.1
DB_PORT=3306
DB_USER=sfi_user
DB_PASSWORD=password_aman_sfi_2026
DB_NAME=semantic_flood_db

# JWT Secret Authentication (Gunakan string acak panjang untuk produksi!)
JWT_SECRET=sfi_production_jwt_secret_key_super_secure_9837423984729384
JWT_EXPIRES_IN=7d

# GraphDB Configuration
GRAPHDB_BASE_URL=http://127.0.0.1:7200
GRAPHDB_REPOSITORY=flood-events-db

# Python NLP Microservice URL
NLP_SERVICE_URL=http://127.0.0.1:8000

# Apify Crawler Configuration (Opsional - isi jika integrasi scraper aktif)
APIFY_TOKEN=your_apify_token_here
CheerioActorId=apify/cheerio-scraper
TaskCheerioId=your_username/cheerio-scraper-task
```

#### Langkah 3: Setup Systemd Service `sfi-admin-service.service`
Buat file `/etc/systemd/system/sfi-admin-service.service`:
```bash
sudo nano /etc/systemd/system/sfi-admin-service.service
```

Isikan:
```ini
[Unit]
Description=SFi Admin REST API Microservice
After=network.target mysql.service graphdb.service sfi-nlp.service

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/opt/sfi/sfi-admin-service
EnvironmentFile=/opt/sfi/sfi-admin-service/.env
ExecStart=/usr/bin/node src/server.js
Restart=always
RestartSec=5
StandardOutput=append:/var/log/sfi/admin-service.log
StandardError=append:/var/log/sfi/admin-service-err.log

[Install]
WantedBy=multi-user.target
```

Aktifkan service:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now sfi-admin-service
sudo systemctl status sfi-admin-service
```

---

### 6.3. Komponen 3: `sfi-graphql-service` (GraphQL Gateway)

Service ini menjembatani query front-end publik ke triple store GraphDB via SPARQL 1.1.

#### Langkah 1: Install Dependensi Node.js
```bash
cd /opt/sfi/sfi-graphql-service
npm ci --omit=dev
```

#### Langkah 2: Setup File `.env`
Buat file `/opt/sfi/sfi-graphql-service/.env`:
```ini
# Server Configuration
PORT=4000
NODE_ENV=production

# GraphDB Triple Store Configuration
GRAPHDB_BASE_URL=http://127.0.0.1:7200
GRAPHDB_REPOSITORY=flood-events-db

# In-Memory Cache TTL (Detik)
CACHE_TTL_SECONDS=300
```

#### Langkah 3: Setup Systemd Service `sfi-graphql-service.service`
Buat file `/etc/systemd/system/sfi-graphql-service.service`:
```bash
sudo nano /etc/systemd/system/sfi-graphql-service.service
```

Isikan:
```ini
[Unit]
Description=SFi GraphQL Gateway Microservice
After=network.target graphdb.service

[Service]
Type=simple
User=ubuntu
WorkingDirectory=/opt/sfi/sfi-graphql-service
EnvironmentFile=/opt/sfi/sfi-graphql-service/.env
ExecStart=/usr/bin/node src/server.js
Restart=always
RestartSec=5
StandardOutput=append:/var/log/sfi/graphql-service.log
StandardError=append:/var/log/sfi/graphql-service-err.log

[Install]
WantedBy=multi-user.target
```

Aktifkan service:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now sfi-graphql-service
sudo systemctl status sfi-graphql-service
```

---

### 6.4. Komponen 4: `sfi-admin-page` (Admin Web Dashboard)

Frontend admin dibangun menggunakan React 19 + Vite. Hasil build statis akan di-*serve* langsung oleh Nginx untuk kecepatan optimal dan nol konsumsi RAM latar belakang.

#### Langkah 1: Konfigurasi Environment Build `.env.production`
```bash
cd /opt/sfi/sfi-admin-page
nano .env.production
```

Isikan URL endpoint API admin publik (sesuaikan dengan domain Anda):
* Jika menggunakan arsitektur **Subdomain**:
  ```ini
  VITE_ADMIN_API_URL=https://admin-api.sfi.yourdomain.com/api
  ```
* Jika menggunakan arsitektur **Single Domain (Path-based)**:
  ```ini
  VITE_ADMIN_API_URL=/api
  ```

#### Langkah 2: Install Dependensi & Build
```bash
npm install
npm run build
```

#### Langkah 3: Salin Aset Build ke Web Root Nginx
```bash
sudo rm -rf /var/www/sfi/admin/*
sudo cp -r dist/* /var/www/sfi/admin/
sudo chown -R www-data:www-data /var/www/sfi/admin
```

---

### 6.5. Komponen 5: `sfi-frontend` (Public Web GIS / Knowledge Graph)

Frontend publik menampilkan Web GIS (Leaflet), visualisasi relasi ontologi, dan query GraphQL publik.

#### Langkah 1: Konfigurasi Environment Build `.env.production`
```bash
cd /opt/sfi/sfi-frontend
nano .env.production
```

Isikan parameter berikut:
* Jika menggunakan arsitektur **Subdomain**:
  ```ini
  VITE_GRAPHQL_URI=https://graphql.sfi.yourdomain.com/graphql
  VITE_CARTO_API_KEY=cb1_329n_1_9cd3d4f15f4eee4b1cf0a4aa
  ```
* Jika menggunakan arsitektur **Single Domain (Path-based)**:
  ```ini
  VITE_GRAPHQL_URI=/graphql
  VITE_CARTO_API_KEY=cb1_329n_1_9cd3d4f15f4eee4b1cf0a4aa
  ```

#### Langkah 2: Install Dependensi & Build
```bash
npm install
npm run build
```

#### Langkah 3: Salin Aset Build ke Web Root Nginx
```bash
sudo rm -rf /var/www/sfi/frontend/*
sudo cp -r dist/* /var/www/sfi/frontend/
sudo chown -R www-data:www-data /var/www/sfi/frontend
```

---

## 7. Strategi Eksekusi Pipeline NLP & Manajemen Beban (Batch Processing)

Pemrosesan pipeline NLP downstream (`run_full_pipeline.py` atau batch endpoint di FastAPI) memakan komputasi CPU, I/O, dan rate-limiting eksternal (OSM Nominatim).

### Aturan Keamanan Eksekusi Pipeline di VPS:
1. **Prioritas Proses Rendah (`nice` & `ionice`):**
   Gunakan utilitas Linux `nice` dan `ionice` agar proses pipeline tidak merebut alokasi CPU dari Nginx atau database:
   ```bash
   nice -n 15 ionice -c 3 python3 run_full_pipeline.py
   ```
2. **Kepatuhan Rate Limit OpenStreetMap:**
   Modul `src/geocoder/geocoder_data.py` telah dikonfigurasi dengan jeda minimum 1.0 detik per request dan User-Agent riset. Jangan hilangkan rate-limiter ini agar IP VPS tidak diblokir permanen oleh OpenStreetMap.
3. **Pemanfaatan Cache Geocoder (`geocode_cache.json`):**
   Pastikan file cache `/opt/sfi/Semantic-Flood-Inventory/data/processed/geocoder/geocode_cache.json` berizin tulis (`chmod 664`) sehingga ribuan toponim yang sudah terpetakan tidak di-request ulang.
4. **Penjadwalan Otomatis (Cron Job Malam Hari):**
   Jika Anda menjalankan sinkronisasi batch terjadwal, jadwalkan di luar jam sibuk pengguna (misal pukul 02:00 dini hari):
   ```bash
   crontab -e
   # Jalankan batch processing maksimal 30 artikel setiap jam 02:00 pagi
   0 2 * * * curl -X POST http://127.0.0.1:8000/api/nlp/batch-process -H "Content-Type: application/json" -d '{"process_all_scraped": true, "limit": 30}' >> /var/log/sfi/cron_nlp.log 2>&1
   ```

---

## 8. Konfigurasi Reverse Proxy Nginx & Routing

Pilih salah satu dari 2 pola arsitektur berikut sesuai kepemilikan DNS domain Anda.

### 8.1. Opsi A: Berbasis Subdomain (Standar Produksi)
* `sfi.yourdomain.com` $\rightarrow$ Frontend Publik
* `admin.sfi.yourdomain.com` $\rightarrow$ Admin Dashboard
* `admin-api.sfi.yourdomain.com` $\rightarrow$ Admin Service (`http://127.0.0.1:5000`)
* `graphql.sfi.yourdomain.com` $\rightarrow$ GraphQL Service (`http://127.0.0.1:4000`)

Buat file konfigurasi Nginx: `/etc/nginx/sites-available/sfi-subdomains.conf`
```nginx
# ==============================================================================
# 1. FRONTEND PUBLIK (sfi.yourdomain.com)
# ==============================================================================
server {
    listen 80;
    server_name sfi.yourdomain.com;
    root /var/www/sfi/frontend;
    index index.html;

    # Gzip Compression
    gzip on;
    gzip_types text/plain text/css application/json application/javascript text/xml application/xml application/xml+rss text/javascript;

    # Single Page Application (SPA) Routing
    location / {
        try_files $uri $uri/ /index.html;
    }

    # Static Assets Caching
    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff|woff2|ttf|eot)$ {
        expires 30d;
        add_header Cache-Control "public, no-transform";
    }
}

# ==============================================================================
# 2. ADMIN DASHBOARD (admin.sfi.yourdomain.com)
# ==============================================================================
server {
    listen 80;
    server_name admin.sfi.yourdomain.com;
    root /var/www/sfi/admin;
    index index.html;

    gzip on;
    gzip_types text/plain text/css application/json application/javascript text/xml;

    location / {
        try_files $uri $uri/ /index.html;
    }

    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff|woff2|ttf|eot)$ {
        expires 30d;
        add_header Cache-Control "public, no-transform";
    }
}

# ==============================================================================
# 3. ADMIN REST API (admin-api.sfi.yourdomain.com)
# ==============================================================================
server {
    listen 80;
    server_name admin-api.sfi.yourdomain.com;

    client_max_body_size 50M;

    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # Extended Timeouts untuk proses batch NLP dan Sync GraphDB
        proxy_connect_timeout 300s;
        proxy_send_timeout 300s;
        proxy_read_timeout 300s;
    }
}

# ==============================================================================
# 4. GRAPHQL SERVICE (graphql.sfi.yourdomain.com)
# ==============================================================================
server {
    listen 80;
    server_name graphql.sfi.yourdomain.com;

    client_max_body_size 10M;

    location / {
        proxy_pass http://127.0.0.1:4000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # Timeout query SPARQL kompleks
        proxy_connect_timeout 180s;
        proxy_send_timeout 180s;
        proxy_read_timeout 180s;
    }
}
```

---

### 8.2. Opsi B: Berbasis Single Domain & Path-Prefix (Ekonomis)
Jika Anda hanya memiliki 1 nama domain (`flood.yourdomain.com`):

Buat file `/etc/nginx/sites-available/sfi-single-domain.conf`:
```nginx
server {
    listen 80;
    server_name flood.yourdomain.com;

    client_max_body_size 50M;
    gzip on;
    gzip_types text/plain text/css application/json application/javascript text/xml;

    # 1. Routing REST API Admin
    location /api/ {
        proxy_pass http://127.0.0.1:5000/api/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_connect_timeout 300s;
        proxy_send_timeout 300s;
        proxy_read_timeout 300s;
    }

    # 2. Routing GraphQL Gateway
    location /graphql {
        proxy_pass http://127.0.0.1:4000/graphql;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_connect_timeout 180s;
        proxy_send_timeout 180s;
        proxy_read_timeout 180s;
    }

    # 3. Routing Admin Web UI (/admin)
    location /admin {
        alias /var/www/sfi/admin;
        try_files $uri $uri/ /admin/index.html;
    }

    # 4. Routing Frontend Publik (Root /)
    location / {
        root /var/www/sfi/frontend;
        try_files $uri $uri/ /index.html;
    }

    # Static Assets Caching
    location ~* \.(js|css|png|jpg|jpeg|gif|ico|svg|woff|woff2|ttf|eot)$ {
        expires 30d;
        add_header Cache-Control "public, no-transform";
    }
}
```

Aktifkan konfigurasi Nginx yang dipilih:
```bash
sudo ln -s /etc/nginx/sites-available/sfi-subdomains.conf /etc/nginx/sites-enabled/
# Hapus default Nginx site jika ada
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl reload nginx
```

---

### 8.3. Header Keamanan, Buffer, dan Extended Timeout

Tambahkan konfigurasi keamanan universal di `/etc/nginx/conf.d/security_headers.conf`:
```nginx
# Header Keamanan Universal
add_header X-Content-Type-Options "nosniff" always;
add_header X-XSS-Protection "1; mode=block" always;
add_header X-Frame-Options "SAMEORIGIN" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;

# Pengaturan Buffer Nginx
client_body_buffer_size 128k;
proxy_buffers 8 64k;
proxy_buffer_size 128k;
```

---

## 9. Instalasi SSL / HTTPS Otomatis (Let's Encrypt Certbot)

Pastikan seluruh record DNS A Record domain/subdomain sudah mengarah ke IP publik VPS Anda sebelum menjalankan Certbot.

Jalankan perintah berikut:
```bash
# Untuk Opsi Subdomain:
sudo certbot --nginx -d sfi.yourdomain.com \
                     -d admin.sfi.yourdomain.com \
                     -d admin-api.sfi.yourdomain.com \
                     -d graphql.sfi.yourdomain.com

# Atau Untuk Opsi Single Domain:
sudo certbot --nginx -d flood.yourdomain.com
```

Certbot akan otomatis memverifikasi domain, menghasilkan sertifikat SSL, dan mengkonfigurasi redirect HTTP $\rightarrow$ HTTPS di Nginx.

Uji coba auto-renewal:
```bash
sudo certbot renew --dry-run
```
*Sertifikat akan otomatis diperbarui setiap 60 hari melalui systemd timer `certbot.timer`.*

---

## 10. Checklist Verifikasi End-to-End & Health Check

Setelah seluruh konfigurasi selesai, lakukan pengujian bertahap menggunakan checklist berikut:

### 1. Verifikasi Status Seluruh Service Systemd
```bash
systemctl is-active mysql graphdb sfi-nlp sfi-admin-service sfi-graphql-service nginx
# Seluruh output harus menghasilkan: active
```

### 2. Pengujian Port Lokal (Local Socket Listening)
```bash
sudo ss -tulpn | grep -E '3306|7200|8000|5000|4000|80|443'
```

### 3. Matriks Health Check via `curl`

| Target Endpoint | Perintah Pengujian | Respon Diharapkan |
| :--- | :--- | :--- |
| **GraphDB Size** | `curl -s http://127.0.0.1:7200/repositories/flood-events-db/size` | Angka integer count triples ($>0$) |
| **NLP Microservice** | `curl -s http://127.0.0.1:8000/api/nlp/health` | `{"status":"OK","service":"SFi-nlp-service",...}` |
| **Admin Service** | `curl -s http://127.0.0.1:5000/api/health` | `{"status":"OK","service":"SFi-admin-service",...}` |
| **GraphQL Service** | `curl -s http://127.0.0.1:4000/health` | `{"status":"OK","service":"SFi-graphql-service",...}` |
| **GraphQL Query Test**| `curl -X POST http://127.0.0.1:4000/graphql -H "Content-Type: application/json" -d '{"query":"{ __typename }"}'` | `{"data":{"__typename":"Query"}}` |

### 4. Pengujian Integrasi Alur Data (Data Flow Verification)
1. **Flow Ingestion $\rightarrow$ NLP:**
   Masuk ke Admin UI $\rightarrow$ Navigasi ke menu Articles $\rightarrow$ Klik "Process Article". Periksa log di `/var/log/sfi/nlp-service.log` untuk memastikan translasi NLLB dan NER berjalan lancar.
2. **Flow Validation $\rightarrow$ GraphDB Sync:**
   Di Admin UI, lakukan validasi lokasi/dampak, lalu klik "Publish to Knowledge Graph". Pastikan triple tersimpan dan bertambah di GraphDB.
3. **Flow GraphDB $\rightarrow$ GraphQL $\rightarrow$ Public Frontend:**
   Buka Frontend Publik di browser. Pastikan peta Leaflet menampilkan marker banjir dan modal Knowledge Graph mampu merender node triples yang baru saja di-publish.

---

## 11. Playbook Troubleshooting Kendala Umum

### Isu 1: Service Python NLP Tiba-Tiba Berhenti (*Process Killed*)
* **Gejala:** Log systemd menunjukkan `status=9/KILL` atau pesan `Killed` saat inferensi artikel.
* **Penyebab:** Linux Out-Of-Memory (OOM) Killer menghentikan proses Python karena lonjakan konsumsi memori model transformer NLLB-200.
* **Solusi:**
  1. Periksa alokasi swap dengan perintah `free -m`. Pastikan swap minimal 8 GB aktif.
  2. Batasi konsumsi thread CPU PyTorch di `.env`:
     ```ini
     OMP_NUM_THREADS=2
     ```
  3. Ganti model ke versi 600M yang lebih ringan di `src/nlp/mt/nllb_processor.py`:
     ```python
     MODEL_NAME = "facebook/nllb-200-distilled-600M"
     ```

### Isu 2: Error 504 Gateway Timeout pada Admin Dashboard
* **Gejala:** Saat memproses artikel panjang atau sinkronisasi massal, browser menampilkan `504 Gateway Timeout`.
* **Penyebab:** Translasi NLLB dan geocoding bertingkat memerlukan waktu lebih dari 60 detik (timeout default Nginx).
* **Solusi:**
  Naikkan parameter timeout di blok `location` Nginx:
  ```nginx
  proxy_connect_timeout 300s;
  proxy_send_timeout 300s;
  proxy_read_timeout 300s;
  ```
  Lalu jalankan `sudo systemctl reload nginx`.

### Isu 3: GraphDB Gagal Start atau Error `OutOfMemoryError: Java heap space`
* **Gejala:** `systemctl status graphdb` menampilkan status failed.
* **Penyebab:** Parameter `-Xmx` terlalu besar melebihi kapasitas RAM VPS atau terlalu kecil (<1GB).
* **Solusi:**
  Edit `/etc/systemd/system/graphdb.service`, sesuaikan heap size dengan ketersediaan RAM:
  ```ini
  Environment="GDB_JAVA_OPTS=-Xmx2g -Xms1g -XX:+UseG1GC"
  ```
  Lalu jalankan `sudo systemctl daemon-reload && sudo systemctl restart graphdb`.

### Isu 4: Nominatim Geocoder Error `429 Too Many Requests`
* **Gejala:** Ekstraksi geocoding lambat dan memunculkan error status 429 di log NLP.
* **Penyebab:** Pengiriman request ke OpenStreetMap melebihi batas 1 request per detik atau User-Agent tidak valid.
* **Solusi:**
  Pastikan `USER_AGENT` di `src/geocoder/geocoder_data.py` berisi identitas riset yang valid dan email aktif, serta file `data/processed/geocoder/geocode_cache.json` tersedia agar tidak terjadi lookup berulang.

### Isu 5: Kendala CORS (Cross-Origin Resource Sharing) di Browser
* **Gejala:** Browser console menampilkan `Access to XMLHttpRequest blocked by CORS policy`.
* **Penyebab:** Frontend memanggil port backend langsung (misalnya `:5000` atau `:4000`) alih-alih melalui reverse proxy Nginx yang memiliki domain/protokol yang sama.
* **Solusi:**
  Pastikan `.env.production` pada `sfi-frontend` dan `sfi-admin-page` menggunakan path reverse proxy (`/graphql` dan `/api` atau subdomain HTTPS yang sudah memiliki header CORS valid).

---

## 12. Panduan Backup & Pemulihan Darurat (Disaster Recovery)

Untuk mencegah kehilangan data artikel dan triples pengetahuan, buat script backup otomatis `/opt/sfi/backups/backup.sh`:

```bash
#!/bin/bash
BACKUP_DIR="/opt/sfi/backups/$(date +%Y%m%d)"
mkdir -p "$BACKUP_DIR"

# 1. Backup MySQL Relational DB
mysqldump -u sfi_user -p'password_aman_sfi_2026' semantic_flood_db > "$BACKUP_DIR/semantic_flood_db.sql"

# 2. Export Seluruh Triples GraphDB ke format Turtle
curl -s -H "Accept: application/x-turtle" \
     http://127.0.0.1:7200/repositories/flood-events-db/statements > "$BACKUP_DIR/full_graph_backup.ttl"

# 3. Backup Cache Geocoder
cp /opt/sfi/Semantic-Flood-Inventory/data/processed/geocoder/geocode_cache.json "$BACKUP_DIR/"

# Kompresi file backup
tar -czf "$BACKUP_DIR.tar.gz" -C "/opt/sfi/backups" "$(date +%Y%m%d)"
rm -rf "$BACKUP_DIR"

# Hapus backup yang lebih lama dari 14 hari
find /opt/sfi/backups -name "*.tar.gz" -mtime +14 -exec rm {} \;

echo "Backup SFi berhasil disimpan pada $BACKUP_DIR.tar.gz"
```

Beri izin eksekusi dan pasang di crontab:
```bash
chmod +x /opt/sfi/backups/backup.sh
# Pasang cron harian pukul 01:00 pagi
(crontab -l 2>/dev/null; echo "0 1 * * * /opt/sfi/backups/backup.sh >> /var/log/sfi/backup.log 2>&1") | crontab -
```
