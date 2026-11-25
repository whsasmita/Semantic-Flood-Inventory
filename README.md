# 🌊 Semantic Flood Inventory — NLP, Geocoding & Knowledge Graph Engine

[![Python Version](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![RDF / OWL](https://img.shields.io/badge/ontology-OWL%2FRDF-orange.svg)](https://www.w3.org/OWL/)
[![Triples](https://img.shields.io/badge/triples-60%2C199-success.svg)](https://graphdb.ontotext.com/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**Semantic Flood Inventory** is the core research and data engineering engine for the Thai Flood Knowledge Graph system. It processes raw Thai natural disaster news articles through an advanced NLP, Named Entity Recognition (NER), hierarchical geocoding, and semantic role labeling pipeline to construct a fully validated OWL/RDF Knowledge Graph.

---

## 🏛️ System Architecture Context

This repository is the foundation of the **4-Microservice Semantic Flood Ecosystem**:

```mermaid
flowchart TB
    subgraph ENGINE["1. Core Data Science Engine (This Repo)"]
        SFI["📦 Semantic-Flood-Inventory\n- NLP & NER Entity Extraction\n- Hierarchical Geocoding & Strict Geofencing\n- RDF Triplification Engine\n- 60,199 Validated Triples"]
    end

    subgraph APPS["2. Production Application Microservices"]
        ADMIN["📦 SFi-admin-service\n(REST API / MySQL / Staging CMS)"]
        GQL["📦 SFi-graphql-service\n(GraphQL Gateway / GraphDB SPARQL)"]
        FE["📦 SFi-frontend\n(React 19 / Leaflet GIS Map / Visual Graph)"]
    end

    SFI -->|Populates Knowledge Graph| GQL
    ADMIN -->|Publishes New Articles| GQL
    FE -->|Queries| GQL
    FE -->|Manages Data| ADMIN
```

---

## 🛠️ Technology Stack

| Component | Technologies |
| :--- | :--- |
| **Language & Core** | Python 3.10+, NumPy, Pandas |
| **Semantic Web & RDF** | `rdflib` (v7+), OWL, RDF Schema (RDFS), WGS84 Pos |
| **Graph Database** | Ontotext GraphDB (SPARQL 1.1 Endpoint) |
| **NLP & Language Processing** | `PyThaiNLP`, `spacy`, Custom Thai-English Tokenizers |
| **Geospatial & Geocoding** | `geopy` (Nominatim), OSM Overpass API, Bounding Box Validator |
| **Validation & Auditing** | Custom Automated Multi-Check Suite (6-Check Integrity Suite) |

---

## 📂 Project Structure

```text
Semantic-Flood-Inventory/
├── data/
│   ├── raw/                        # 695 Scraped Thai flood news articles
│   └── processed/
│       ├── ner/                    # Extracted Named Entities (LOC, TIME, QUANTITY)
│       ├── geocoder/               # Hierarchically geocoded location datasets
│       └── rdf/                    # Generated RDF Turtle files (full_graph_695.ttl)
│
├── ontology/
│   └── thai_flood_ontology.ttl     # Formal OWL Flood Domain Ontology definition
│
├── src/
│   ├── ner/                        # NER extraction and temporal parsing scripts
│   ├── geocoder/                   # Hierarchical resolver and geofence validators
│   └── ontology/
│       ├── build_rdf_graph.py      # Main Triplification Generator (Sentence-level linking)
│       └── verify_full_graph.py    # 6-Check Comprehensive Graph Verification Suite
│
├── reports/
│   ├── full_scale_rdf_audit_report.md  # Detailed verification audit report
│   └── skipped_nodes_log.json          # Audit log of rejected/out-of-bounds nodes
│
├── full_graph_695.ttl              # Production RDF Knowledge Graph (60,199 triples)
└── requirements.txt                # Python dependencies
```

---

## 🚀 Key Pipeline Steps

1. **Named Entity Recognition (NER):** Extracts Location (`LOCATION`), Time (`TIME`), and Quantitative Impact (`QUANTITY`) entities from Thai and translated texts.
2. **Hierarchical Geocoding & Foreign Toponym Filtering:**
   * Resolves Province (L1), District (L2), Subdistrict (L3), Village (L4), Hydro (L5), and POI (L6).
   * Filters out 134+ non-domestic foreign toponyms with a strict Thailand bounding box ($5.61^\circ \le \text{Lat} \le 20.46^\circ$, $97.34^\circ \le \text{Lng} \le 105.64^\circ$).
3. **Sentence-Level Semantic Role Labeling:** Disambiguates between **Hazard Inundation** (`flood:hasLocation_Flood`) and **Evacuation Shelters / Safe Zones** (`flood:hasLocation_Evacuation`).
4. **Triplification & Visual Labeling:** Attaches bidirectional properties (`isFloodLocationOf`, `isEvacuationLocationOf`) and standard `rdfs:label` for instant GraphDB Visual Graph rendering.

---

## ⚡ Quick Start

### 1. Setup Virtual Environment
```bash
# Clone and enter directory
cd Semantic-Flood-Inventory

# Create and activate virtual environment
python -m venv .venv
# On Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# On Linux/macOS:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 2. Generate RDF Knowledge Graph
```bash
python src/ontology/build_rdf_graph.py
```

### 3. Run Full-Scale Verification Suite
```bash
python src/ontology/verify_full_graph.py
```

---

## 📊 Knowledge Graph Metrics (Scale: 695 Articles)

* **Total Triples:** `60,199`
* **Administrative Locations in Graph:** `5,778`
* **Flood Occurrence Relations:** `5,732`
* **Evacuation & Safe Zone Relations:** `145` across 79 disaster events
* **Bidirectional Symmetry:** `100.00%`
* **Foreign Toponym Leakage:** `0 cases (100% clean)`

---

## 📄 License
This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
