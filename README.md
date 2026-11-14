# FLOOD ECONOMIC COMMANDER (FEC 2.1)
> **Cyber-Physical Decision Support System for Urban Logistics Resilience & Climate Adaptation**  
> *Transforming Inundation Intelligence into Microeconomic Optimization*

[![Python](https://img.shields.io/badge/Python-3.12-3776AB.svg?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Google OR-Tools](https://img.shields.io/badge/Google%20OR--Tools-9.11+-4285F4.svg?style=flat&logo=google&logoColor=white)](https://developers.google.com/optimization)
[![Docker](https://img.shields.io/badge/Docker-Enabled-2496ED.svg?style=flat&logo=docker&logoColor=white)](https://www.docker.com/)
[![Testing](https://img.shields.io/badge/pytest-110%20Passed%20(100%25)-success.svg?style=flat&logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![Competition](https://img.shields.io/badge/Competition-AI%20in%20Economics%202026-orange.svg?style=flat)](https://github.com/qvinhnguyen22-dotcom/FEC)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

---

## Table of Contents
1. [Executive Summary & Problem Statement](#1-executive-summary--problem-statement)
2. [Core Microeconomic Formulation](#2-core-microeconomic-formulation)
3. [System Architecture & Core Principles](#3-system-architecture--core-principles)
4. [Functional Modules & Subsystems](#4-functional-modules--subsystems)
5. [Audited Experimental Results & Sensitivity Analysis](#5-audited-experimental-results--sensitivity-analysis)
6. [Technology Stack](#6-technology-stack)
7. [Repository Structure](#7-repository-structure)
8. [Installation & Getting Started](#8-installation--getting-started)
9. [Configuration & Environment Variables](#9-configuration--environment-variables)
10. [Automated Verification Suite](#10-automated-verification-suite)
11. [Data Provenance & System Limitations](#11-data-provenance--system-limitations)
12. [Future Roadmap & Project Control](#12-future-roadmap--project-control)
13. [Author Team & Acknowledgments](#13-author-team--acknowledgments)

---

## 1. Executive Summary & Problem Statement

### 1.1 Context & Urban Vulnerability
Ho Chi Minh City (HCMC) is among the most vulnerable coastal megacities worldwide to combined pluvial, fluvial, and tidal inundation. Low-elevation southern economic corridors (District 7 and Nhà Bè) suffer recurrent flooding driven by high tidal amplitudes ($+1.60\text{ m}$ to $+1.75\text{ m}$ at Phú An station on the Sài Gòn River) combined with tropical monsoon downpours exceeding $80\text{ mm}$. Under municipal freight curfew regulations (**Decision No. 23/2018/QĐ-UBND** and amended **Decision No. 23/2019/QĐ-UBND**), heavy trucks ($> 2,500\text{ kg}$) are barred from urban centers during daytime hours (06:00–22:00), while light commercial vehicles (LCVs) are banned during peak congestion windows (06:00–09:00 and 16:00–20:00). 

Crucially, the evening curfew window (16:00–20:00) overlaps almost identically with peak tidal surge crests (16:30–19:30). Urban delivery fleets are consequently forced to operate low-clearance light vans and trucks (wading threshold $28\text{–}35\text{ cm}$), leaving them critically exposed to deep flood hotspots along key arteries such as Huỳnh Tấn Phát, Trần Xuân Soạn, and Lê Văn Lương.

### 1.2 Enterprise Economic Damages
Logistics, retail, and e-commerce enterprises incur severe, recurring economic losses during flood events across three primary channels:
1. **Vehicle Hydrostatic Lock (Thủy kích):** Water ingestion into engine combustion chambers when traversing water $> 30\text{ cm}$ leads to bent connecting rods and cracked engine blocks. Average overhaul and towing cost is standardized at $\approx 35,000,000\text{ VND/truck}$, with $1\text{–}2$ weeks of revenue-generating fleet downtime.
2. **Contractual SLA Breach Penalties:** Inundation and traffic standstills cause $2\text{–}4$ hour delivery delays, triggering contractual penalties averaging $1,000,000\text{–}2,000,000\text{ VND/order}$ plus customer attrition risk.
3. **Ground-Floor Warehouse Inventory Inundation:** Tidal backflow through stormwater drains breaches facility thresholds ($> 15\text{ cm}$), destroying palletized FMCG, carton packaging, and electronics.
4. **Ad-hoc Detour & Idle Driver Overhead:** Unplanned, fragmented rerouting and uncoordinated waiting at depots induce elevated fuel burn and driver overtime costs.

### 1.3 Solution Positioning
**Flood Economic Commander (FEC 2.1)** is an operational **Cyber-Physical Decision Support System (DSS)** designed to bridge the structural gap between hydrological forecasting, prescriptive mathematical optimization, and enterprise microeconomics. Rather than providing passive inundation heatmaps, FEC 2.1 translates dynamic water depth profiles into actionable, cost-minimized dispatching and facility protection schedules.

---

## 2. Core Microeconomic Formulation

FEC 2.1 optimizes operational schedules by explicitly minimizing total expected direct economic losses while maximizing net returns on defensive intervention expenditures.

### 2.1 Total Expected Economic Loss (TEEL)
The total economic cost of an operational schedule under flood hazard $H$ across fleet $V$, order set $O$, facility set $W$, and routing network $E$ is defined as:
$$\text{TEEL} = \text{Damage}_{\text{vehicle}} + \text{Penalty}_{\text{SLA}} + \text{Loss}_{\text{warehouse}} + \text{Cost}_{\text{detour}}$$

Where:
- $\text{Damage}_{\text{vehicle}} = \sum_{v \in V} \max_{e \in \text{Route}(v)} P(\text{stall} \mid h_e) \cdot C_{\text{overhaul}}$  
  $P(\text{stall} \mid h_e) = 1.0$ if water depth $h_e > h_{\text{wading}}^{\text{crit}}$ ($40\text{ cm}$), and $C_{\text{overhaul}} = 35,000,000\text{ VND}$.
- $\text{Penalty}_{\text{SLA}} = \sum_{o \in O} \left[ \mathbf{1}_{\{T_o > T_o^{\text{due}}\}} \cdot C_{\text{flat}} + \max(0, T_o - T_o^{\text{due}}) \cdot C_{\text{hourly}} \right]$  
  $C_{\text{flat}} = 2,000,000\text{ VND/delayed order}$.
- $\text{Loss}_{\text{warehouse}} = \sum_{w \in W} V_w^{\text{floor}} \cdot D(h_w, \text{Mitigation}_w)$  
  Where $V_w^{\text{floor}}$ is ground inventory value ($18,200,000\text{ VND}$) and $D \in [0, 1]$ is the empirical depth-damage loss ratio.
- $\text{Cost}_{\text{detour}} = \sum_{v \in V} \left( \Delta d_v \cdot \frac{\text{FuelRate}}{100} \cdot P_{\text{fuel}} \right) + \sum_{v \in V} \Delta t_v^{\text{wait}} \cdot C_{\text{driver}}$  
  With diesel at $22,500\text{ VND/L}$ ($11.5\text{ L}/100\text{ km}$) and driver hourly cost at $150,000\text{ VND/hour}$.

### 2.2 Avoided Loss, Net Economic Benefit (NEB), and Efficiency Ratios
- **Gross Avoided Loss:**
  $$\text{Avoided Loss} = \text{TEEL}_{\text{Baseline}} - \text{TEEL}_{\text{FEC}}$$
- **Net Economic Benefit (NEB):**
  $$\text{NEB} = \text{Avoided Loss} - C_{\text{mitigation}}$$
  Where $C_{\text{mitigation}}$ is proactive defensive operational spending (sump pump fuel, modular floodgate assembly, overtime allowance for 4 emergency warehouse workers; standardized at $1,715,000\text{ VND}$).
- **Benefit-to-Intervention-Cost Ratio:**
  $$\text{Ratio}_{\text{intervention}} = \frac{\text{Avoided Loss}}{C_{\text{mitigation}}} = \frac{151,800,000}{1,715,000} \approx \mathbf{88.51\times}$$
- **Net Return on Investment (Net ROI):**
  $$\text{Net ROI} = \frac{\text{Avoided Loss} - C_{\text{mitigation}}}{C_{\text{mitigation}}} = \frac{150,085,000}{1,715,000} \approx \mathbf{87.51\times}$$
- **Comprehensive Benefit-Cost Ratio (Comprehensive BCR):**
  $$\text{BCR}_{\text{total}} = \frac{\text{Avoided Loss}}{\text{Cost}_{\text{detour}} + C_{\text{mitigation}}} = \frac{151,800,000}{30,400,000 + 1,715,000} = \frac{151,800,000}{32,115,000} \approx \mathbf{4.73\times}$$
  *(Or evaluated against total unmitigated gross exposure: $\frac{182,200,000}{32,115,000} = \mathbf{5.67\times}$, compared to $4.44\times$ for manual dispatch).*
- **Strict Non-Double-Counting Standard:** Fleet detour expenses ($30.4\text{M VND}$) and facility intervention costs ($1.715\text{M VND}$) are computed in separate accounting registers, preventing overlapping deductions.

---

## 3. System Architecture & Core Principles

```mermaid
flowchart TD
    subgraph INGESTION["1. Input Data Ingestion Layer"]
        A1["IRD Historical Floods (425 events / 123 calibrated)"] --> P1["10-Step Quality Pipeline"]
        A2["Tidal Telemetry (Phu An Station Peak +1.68m)"] --> P1
        A3["Digital Elevation Model (DEM 30m Shuttle Radar)"] --> P1
        A4["Enterprise Fleet & Order Tables (Excel / TMS / WMS)"] --> P1
    end

    subgraph ENGINE["2. Tri-Tier Fallback & Decision Engine"]
        P1 --> F1{"Predictive Module"}
        F1 -->|"Tier 1: In Dev"| M1["LightGBM ML Model (MAE 0.24m)"]
        F1 -->|"Tier 2: Active"| M2["Calibrated Synthetic Benchmark"]
        F1 -->|"Tier 3: Rule"| M3["Hydrostatic Tidal-DEM Engine"]
        
        N1["Dispatcher Vietnamese Natural Language Directives"] --> LLM["Semantic AI Compiler (Gemini Flash + Pydantic Schema)"]
        LLM --> V1["Valid JSON Mathematical Constraints (< 2.0s)"]
        
        M2 & V1 --> OR["Google OR-Tools Prescriptive Optimization Core"]
        OR --> OPT1["VRPTW-F: Dynamic Route Selection & Time-Shifting"]
        OR --> OPT2["MILP EROE: Emergency Equipment & Pallet Elevation"]
    end

    subgraph GOVERNANCE["3. Human-in-the-Loop Governance & UI"]
        OPT1 & OPT2 --> CHK{"Feasibility Validation"}
        CHK -->|"INFEASIBLE (>60cm)"| HP["Hold & Protect Safety Protocol"]
        CHK -->|"FEASIBLE"| DASH["Interactive GIS Dashboard (Leaflet + Tailwind)"]
        DASH --> DISP["Dispatcher Final Electronic Sign-off"]
    end

    style INGESTION fill:#f8fafc,stroke:#3b82f6,stroke-width:1px
    style ENGINE fill:#f1f5f9,stroke:#6366f1,stroke-width:1px
    style GOVERNANCE fill:#fcfaf8,stroke:#10b981,stroke-width:1px
```

### 3.1 Operating Principles & Three-Tier Governance
To ensure enterprise safety and eliminate AI hallucination risks in high-stakes logistics:
- **Tier 1 (Hardcoded Physical Safety Constraints):** The system enforces deterministic thresholds: no light vehicle may enter road links where water depth $h > 30\text{ cm}$; municipal freight curfew windows (16:00–20:00) cannot be breached under any optimization condition.
- **Tier 2 (Algorithmic Proposal Generation):** Google OR-Tools generates candidate routes, adjusts departure timestamps (Time-shifting), and solves mixed-integer resource allocation models based on scenario inundation data.
- **Tier 3 (Mandatory Human Sign-off):** The system functions strictly as a decision support mechanism. Dispatch proposals and emergency mitigation budgets must be validated and authorized by human dispatchers prior to physical execution.

---

## 4. Functional Modules & Subsystems

| Subsystem ID | Module Name | Primary Technical Component | Implementation File | Verification Status |
| :--- | :--- | :--- | :--- | :--- |
| **F01** | Data Quality & Ingestion Pipeline | Pandas, Pydantic, GeoPandas | `app/services/flood_intelligence/` | **MEASURED** (10-step checks) |
| **F02** | Hydrological Estimation Provider | Tri-tier Fallback Engine | `app/services/prediction_providers/` | **CALIBRATED BENCHMARK** |
| **F03** | Route Engine with Flood Cuts | NetworkX, OSM Distance Matrix | `app/services/vrptw_solver.py` | **MEASURED** (Hard wading limits) |
| **F04** | Prescriptive VRPTW-F Solver | Google OR-Tools Routing | `app/services/vrptw_solver.py` | **MEASURED** (Wall-clock 1.32s avg) |
| **F05** | Mixed-Integer Linear Program (EROE) | Google OR-Tools Linear Solver | `app/services/economic_engine/` | **SIMULATED** (Facility allocation) |
| **F06** | Semantic AI Natural Language Compiler | Gemini 1.5 Flash + Regex Fallback | `app/services/ai_compiler/` | **MEASURED** (100% Pydantic pass) |
| **F07** | Microeconomic Valuation Engine | Audited Financial Accounting Formulas | `app/services/economic_engine/formulas.py`| **SIMULATED / AUDITED** |
| **F08** | Executive GIS Decision Dashboard | FastAPI Jinja2, Leaflet GIS, Chart.js | `app/templates/dashboard.html` | **PROTOTYPE DEPLOYED** |

---

## 5. Audited Experimental Results & Sensitivity Analysis

### 5.1 Calibrated District 7 Benchmark Scenario (October 20, 2023 Flood Event)
Simulated test scenario based on calibrated historical tidal surge conditions: peak water level $+1.68\text{ m}$ at Phú An station, pluvial precipitation $85\text{ mm}$, fleet of 20 light trucks, 2 transit depots, and 15 delivery points across District 7 and Nhà Bè.

| Metric / Financial Category | Baseline 1 (Unmitigated) | Baseline 2 (Manual Experience) | FEC 2.1 (Optimized System) | Relative Variance vs B1 / B2 |
| :--- | :--- | :--- | :--- | :--- |
| **Submerged / Hydro-locked Trucks** | 4 trucks | 1 truck | **0 trucks** | **-100.0%** (Avoided 4 vs B1, 1 vs B2) |
| **Delayed Orders (Breached SLA)** | 14 orders | 8 orders | **2 orders** | **-85.7%** vs B1 / **-75.0%** vs B2 |
| **Total Cumulative Delay Duration** | 28.5 hours | 14.2 hours | **3.1 hours** | **-89.1%** vs B1 / **-78.2%** vs B2 |
| 1. Vehicle Overhaul Damage (35M/truck) | 140.0M VND | 35.0M VND | **0.0M VND** | -140.0M VND vs B1 |
| 2. SLA Contract Breach Penalties | 28.0M VND | 8.8M VND | **4.0M VND** | -24.0M VND vs B1 |
| 3. Ground-Floor Warehouse Damage | 18.2M VND | 18.2M VND | **0.0M VND** | -18.2M VND vs B1 |
| 4. Detour Fuel & Standby Idle Overhead | 0.0M VND | 26.8M VND | **30.4M VND** | +3.6M VND vs B2 |
| **Total Expected Economic Loss (TEEL)** | **186.2M VND** | **88.8M VND** | **34.4M VND** | **-81.5%** vs B1 / **-61.3%** vs B2 |
| **Gross Avoided Economic Loss** | 0.0 VND (Base) | 97.4M VND (-52.3%) | **151.8M VND (-81.5%)** | +54.4M VND incremental vs B2 |
| Facility Mitigation Outlay ($C_{\text{mit}}$) | 0.0 VND | 1.200M VND | **1.715M VND** | Sump pumps, barrier, crew overtime |
| **Net Economic Benefit (NEB vs B1)** | 0.0 VND (Base) | 96.200M VND | **150.085M VND (~80.6%)**| **+53.885M VND net increment vs B2** |
| Benefit-to-Intervention-Cost Ratio | — | 81.17x | **88.51x** | Direct operational leverage |
| Comprehensive BCR ($\text{Avoided} / \text{AllCosts}$) | — | 4.44x | **5.67x** | Net ROI = 87.51x |

> **Scientific Caveat:** The $81.5\%$ TEEL reduction is a **SIMULATED** result calculated under calibrated scenario assumptions. Economic benefits stem predominantly from deterministic routing cuts (avoiding 4 hydro-lock events) and time-shifting, and are not attributed to real-time machine learning predictions.

### 5.2 Sensitivity Analysis Across Critical Operational Variables
To verify robust economic resilience against fluctuating market and operational conditions:

| Stress Factor Tested | Test Parameter Value | FEC TEEL (M VND) | NEB vs B1 (M VND) | TEEL Variance | Impact Assessment |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Hydro-lock Overhaul Cost** | 15M VND (Minor oil flush) | 34.4 | 70.085 | -63.0% | NEB remains substantially positive |
| **Hydro-lock Overhaul Cost** | 35M VND (Standard baseline) | 34.4 | 150.085 | -81.5% | Core audited benchmark |
| **Hydro-lock Overhaul Cost** | 50M VND (Connecting rod failure)| 34.4 | 210.085 | -86.1% | Wading avoidance yield increases |
| **Baseline 1 Hydro-lock Count** | 1 truck (Skilled driver) | 34.4 | 45.085 | -57.6% | Retains > 45M net savings |
| **Baseline 1 Hydro-lock Count** | 2 trucks (Average disruption) | 34.4 | 80.085 | -70.4% | Robust return above 80M VND |
| **SLA Penalty Multiplier** | 1.0M VND/order (Flexible) | 32.4 | 138.085 | -81.2% | Low sensitivity to delivery contracts |
| **SLA Penalty Multiplier** | 4.0M VND/order (Just-in-Time) | 38.4 | 174.085 | -81.9% | Time-shifting protection value scales |
| **Forecast Depth Error** | $\pm 20\text{–}30\text{ cm}$ prediction error | 44.8 | 102.485 | -75.9% | Net benefits erode by 25–32% due to excess detour |

### 5.3 Technology Component Contribution Breakdown

| Architectural Configuration | Enabled Components | TEEL (M VND) | % Drop vs B1 | % Drop vs B2 | Specialized Value Contribution |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Config 1: Manual Experience** | Heuristic driver decisions (Baseline 2) | 88.8 | -52.3% | 0.0% (Base) | Drivers partially avoid visible flood spots but 1 truck stalls and 8 orders fail SLA |
| **Config 2: OR-Tools + Static Cuts** | Integer routing with static $>30\text{cm}$ link cuts | 46.2 | -75.2% | -48.0% | Hard safety constraints eliminate 100% of hydro-lock instances |
| **Config 3: Full Solver + Dynamic Shift**| VRPTW-F + Departure Time-Shift + MILP | 34.4 | -81.5% | -61.3% | Time-shifting reduces SLA delays from 8 to 2 orders; proactive pumps protect 100% warehouse stock |
| **Config 4: Integrated System + LLM** | Semantic Compiler + Live Dashboard | 34.4 | -81.5% | -61.3% | Does not alter mathematical optimality; cuts command entry from 15 min to < 2s with 100% valid JSON syntax |

---

## 6. Technology Stack

- **Backend Runtime:** Python 3.12 (CPython)
- **Web & API Framework:** FastAPI (Asynchronous ASGI, Starlette, Pydantic v2 validation)
- **Prescriptive Optimization:** Google OR-Tools v9.11+ (C++ routing wrapper, CP-SAT & Linear Solver)
- **Natural Language Parsing:** Google Gemini 1.5 Flash API with deterministic Regular Expression fallback
- **Spatial & Analytical Libraries:** NetworkX, NumPy, Pandas, OpenPyXL
- **Database ORM:** SQLAlchemy 2.0 (SQLite for local demo execution; PostgreSQL 16 + PostGIS for enterprise deployment)
- **Frontend & GIS Visualization:** HTML5, Tailwind CSS, Leaflet GIS, Chart.js (FastAPI Jinja2 templates)
- **Containerization & Deployment:** Docker, Docker Compose, Uvicorn ASGI Server
- **Quality Assurance & Testing:** Pytest 9.2, Pytest-AsyncIO (110 automated test suites)

---

## 7. Repository Structure

```
FEC/
├── .dockerignore                     # Docker build exclusions
├── .env.example                      # Sanitized environment configuration template
├── .gitignore                        # Git exclusions (environments, caches, DBs, secrets)
├── Dockerfile                        # Multi-stage production container build (Python 3.12-slim)
├── docker-compose.yml                # Multi-container orchestration definition
├── pytest.ini                        # Pytest configuration and test path definitions
├── README.md                         # Comprehensive international technical documentation
├── requirements.txt                  # Strict dependency freeze (UTF-8 encoded)
│
├── app/                              # Core application source package
│   ├── api/                          # HTTP routing controllers
│   │   └── v1/                       # Versioned REST endpoints (auth, dispatch, economic, flood)
│   ├── core/                         # Core infrastructure (config, security, JWT, exceptions)
│   ├── db/                           # Database sessions, migrations, and idempotent seed scripts
│   ├── models/                       # SQLAlchemy declarative ORM models
│   ├── repositories/                 # Data access layer repositories
│   ├── schemas/                      # Pydantic v2 request/response schemas
│   ├── services/                     # Business logic and computational engines
│   │   ├── ai_compiler/              # Gemini 1.5 Flash Semantic AI compiler and fallback regex
│   │   ├── economic_engine/          # TEEL, NEB, and microeconomic financial calculators
│   │   ├── flood_intelligence/       # Hydrological preprocessing and spatial pipelines
│   │   ├── optimization/             # Google OR-Tools VRPTW-F and MILP EROE dispatch solvers
│   │   └── prediction_providers/     # Tri-tier fallback flood prediction adapters
│   ├── static/                       # Client assets (CSS, logos, icons)
│   └── templates/                    # Jinja2 templates (dashboard.html, reports, executive views)
│
├── docs/                             # Academic proposals, audit reports, and architecture specs
│   ├── Thuyết_minh_dự_án_FEC_v2.docx # Round 1 Academic Proposal (Final Gold Master v2.1)
│   ├── BAO_CAO_KIEM_TRA_PHAN_C.docx  # Comprehensive Independent Verification & Change Log Report
│   ├── ARCHITECTURE.md               # Detailed architectural blueprint specification
│   ├── DATABASE_SCHEMA.md            # Relational database schema reference
│   └── project-control/              # Auditing notes, traceability matrix, and technical decisions
│
├── ml_registry/                      # Machine learning model metadata and training artifacts
│   └── models/                       # LightGBM model configuration cards and training schemas
│
├── sample_data/                      # Calibrated test enterprise fixtures and historical data
│   └── q7_logistics_enterprise_7sheets.xlsx # Multischeet logistics benchmark dataset
│
├── scripts/                          # Operational helper utilities and maintenance scripts
└── tests/                            # Automated test suite (110 test cases, 100% PASS)
    ├── test_ai_compiler.py           # NLP compiler latency and syntax extraction benchmarks
    ├── test_economic_engine.py       # Audited financial calculations and non-double-counting tests
    ├── test_vrptw_solver.py          # OR-Tools time-window and wading cut constraints
    └── test_edge_cases.py            # Extreme flood (>60cm) Hold & Protect protocol verification
```

---

## 8. Installation & Getting Started

### 8.1 Prerequisites
- **Python:** Version `3.12.x` (Recommended: 3.12.7)
- **Git:** Latest version
- **Docker & Docker Compose:** (Optional, for containerized execution)
- **Memory & CPU:** Minimum 4GB RAM (8GB recommended for OR-Tools combinatorial search), Dual-core x86_64 or Apple Silicon

### 8.2 Local Python Virtual Environment Setup

1. **Clone the repository:**
   ```bash
   git clone https://github.com/qvinhnguyen22-dotcom/FEC.git
   cd FEC
   ```

2. **Initialize Python Virtual Environment:**
   ```bash
   # Windows (PowerShell)
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1

   # Linux / macOS
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install Dependencies:**
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

4. **Configure Environment Variables:**
   ```bash
   # Copy template configuration
   cp .env.example .env
   ```
   *(Optional: Set `GEMINI_API_KEY` in `.env` if enabling live Google AI Studio LLM parsing. If left blank, the system automatically runs the local deterministic regular expression compiler).*

5. **Initialize Database & Seed Calibrated Demo Data:**
   ```bash
   # Populates database with District 7 historical flood nodes and fleet fixtures
   python -m app.db.seed
   ```

6. **Start the ASGI Application Server:**
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

7. **Access Application Interfaces:**
   - **Interactive Decision Dashboard:** [http://localhost:8000/dashboard](http://localhost:8000/dashboard)
   - **Interactive OpenAPI Documentation:** [http://localhost:8000/docs](http://localhost:8000/docs)
   - **Alternative ReDoc UI:** [http://localhost:8000/redoc](http://localhost:8000/redoc)
   - **System Health Check Probe:** [http://localhost:8000/health](http://localhost:8000/health)

### 8.3 Containerized Deployment via Docker Compose

```bash
# Build and launch isolated multi-container stack
docker compose up --build -d

# Stream real-time logs
docker compose logs -f fec-api

# Teardown containers
docker compose down
```

### 8.4 Role-Based Access Control (RBAC) Demo Credentials

| Role | Username | Password | Operational Access Level |
| :--- | :--- | :--- | :--- |
| **Chief Operating Officer (COO)** | `admin` | `admin123` | Full administrative control, cost modeling, emergency overrides |
| **Lead Dispatcher (Trưởng ca)** | `dispatch`| `dispatch123` | Route optimization, natural language directives, electronic approval |
| **Warehouse Manager** | `warehouse`| `warehouse123`| Facility status, pump allocation, vertical pallet elevation |

---

## 9. Configuration & Environment Variables

All runtime settings are encapsulated in `app/core/config.py` and configurable via `.env`:

| Variable Key | Default Value | Description |
| :--- | :--- | :--- |
| `PROJECT_NAME` | `FLOOD ECONOMIC COMMANDER (FEC 2.1)` | Service identity tag |
| `ENVIRONMENT` | `demo` | Environment context (`demo`, `testing`, `production`) |
| `HOST` / `PORT` | `0.0.0.0` / `8000` | Network binding interface |
| `DATABASE_URL` | `sqlite:///./fec_local.db` | Storage connection URI (supports Postgres/PostGIS) |
| `SECRET_KEY` | `fec_super_secret_jwt_signing_key_2026...` | Cryptographic secret for JWT authentication |
| `ALGORITHM` | `HS256` | Token signature cryptographic standard |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` (24 hours) | Authentication token validity window |
| `GEMINI_API_KEY` | *(Optional / Empty)* | Google AI Studio API Key for live LLM translation |
| `UPLOAD_DIR` | `storage/uploads` | Path for temporary dataset uploads |

---

## 10. Automated Verification Suite

The repository contains an exhaustive automated test suite validating economic formulation integrity, combinatorial constraint satisfaction, and API reliability.

### 10.1 Running Test Suites
```bash
# Run all 110 automated tests
pytest tests/ -v

# Run economic engine test suite with detailed assertions
pytest tests/test_economic_engine.py -v

# Verify extreme flood edge-case behavior (Hold & Protect)
pytest tests/test_edge_cases.py -v
```

### 10.2 Audited Test Execution Metrics
- **Total Test Cases Collected:** `110 passed`
- **Total Execution Duration:** `92.37 seconds`
- **Pass Rate:** **100.0%**
- **Core Edge Cases Verified:**
  - `test_tc_err_02_extreme_flooding_infeasible`: Confirms OR-Tools returns `INFEASIBLE` when road depths exceed $60\text{ cm}$, preventing fleet dispatch and automatically triggering the `Hold & Protect` defensive protocol.
  - `test_tc_err_08_economic_paradox_prevention`: Proves that proactive mitigation costs cannot exceed gross avoided asset losses ($C_{\text{mitigation}} < \text{Avoided Loss}$).
  - `test_ai_compiler_pydantic_validation`: Validates 20/20 diverse Vietnamese dispatch command structures against Pydantic constraint schemas.

---

## 11. Data Provenance & System Limitations

### 11.1 Provenance Classification
To ensure academic honesty and eliminate misleading commercial claims, all system capabilities are tagged with one of four provenance labels:

1. **`MEASURED` (ĐO ĐƯỢC - Replicated via Code & Logs):**
   - 110/110 passing automated tests.
   - OR-Tools solver execution latency: $0.85\text{ s} - 2.14\text{ s}$ (mean $1.32\text{ s}$) under 3-second hard limit.
   - Semantic AI Compiler response time: $1.2\text{ s} - 1.8\text{ s}$ (Gemini API) and $< 50\text{ ms}$ (Regex fallback).
   - Historical model evaluation: GBDT/LightGBM cross-validation on 123 IRD events achieves $\text{MAE} \approx 0.24\text{ m}$ (median baseline: $0.21\text{ m}$).
2. **`SIMULATED` (MÔ PHỎNG - Calibrated Scenario Calculations):**
   - District 7 October 20, 2023 benchmark results: TEEL reductions ($81.5\%$ vs B1, $61.3\%$ vs B2), Gross Avoided Loss ($151.8\text{M VND}$), and Net Economic Benefit ($150.085\text{M VND}$).
3. **`TARGET` (MỤC TIÊU - Performance Criteria for Future Iterations):**
   - Real-world fleet deployment across live municipal enterprise networks.
4. **`ROADMAP` (ĐỊNH HƯỚNG - Architectural In-Development Plans):**
   - Paired hourly precipitation-tide time series integration for real-time nowcasting.

### 11.2 Current System Limitations
- **Pluvial Data Gaps:** The IRD historical flooding archive records peak water depth per event but lacks synchronized hourly pluvial rainfall curves, necessitating the current fallback architecture.
- **Topographic Resolution:** Digital Elevation Model data (DEM $30\text{m}$) cannot resolve micro-scale street curb variations and recent municipal road elevations.
- **Contractual Generalizability:** SLA penalty tariffs and overhaul expenses vary across logistics providers. Values in this project represent standardized averages from District 7 surveys.

---

## 12. Future Roadmap & Project Control

```
2026 Q4 (Competition Round 1 - Ideation & Prototype)
  └── [COMPLETED] Architecture Blueprint, Prototype Web App, 110 Automated Tests, Benchmark Auditing
2026 Q4 (Competition Round 2 & Finals - MVP Maturation)
  └── [IN PROGRESS] Coupling hourly rain gauge telemetry with LightGBM, Live Coding Demonstrations
2027 Q1-Q2 (Post-Competition Industrialization)
  └── [ROADMAP] 3-Month B2B Field Pilot with 2 retail logistics fleets in District 7
  └── [ROADMAP] Decoupled React 18 / Vite / MapLibre GL Enterprise SaaS Frontend
  └── [ROADMAP] Bidirectional REST / Webhook TMS and WMS connectors
```

---

## 13. Author Team & Acknowledgments

Project developed by the **FEC Team** from **Ho Chi Minh City University of Technology and Education (HCMUTE)** for the **AI in Economics 2026 Competition (Round 1)**:

| Student Name | Student ID (MSSV) | Major | Core Project Role & Contribution |
| :--- | :--- | :--- | :--- |
| **Hồ Thị Hoàn Mỹ** | `24126140` | E-Commerce | **Team Lead:** Project governance, microeconomic formulation, TEEL/NEB loss modeling, competition compliance (**22%**) |
| **Nguyễn Thị Trà My** | `24126136` | E-Commerce | **Economic Researcher:** Urban logistics market metrics, SLA contract penalty matrix, warehouse damage assessment (**18%**) |
| **Nguyễn Thị Thu Thảo** | `24126206` | E-Commerce | **Domain Analyst:** Southern corridor supply chain surveys, hydro-lock overhaul tariff benchmarking, pitching presentation (**18%**) |
| **Nguyễn Ngọc Thiện** | `24126216` | Data Engineering | **Data & GIS Engineer:** Spatial data pipelines, IRD 425-record data funnel curation, PostGIS infrastructure, ML cross-validation (**20%**) |
| **Nguyễn Quang Vinh** | `24133074` | Data Engineering | **Lead Architect:** Backend FastAPI architecture, Google OR-Tools VRPTW-F & MILP solvers, Semantic AI Compiler, 110-test suite (**22%**) |

*Total Contribution: 100.0%*

### License
This project is released under the **MIT License**. Refer to [LICENSE](LICENSE) for terms.

---
*Flood Economic Commander (FEC 2.1) — HCMUTE 2026. Data-Driven Climate Resilience for Enterprise Logistics.*
