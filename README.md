# MediChain 360
### Smart Medicine Inventory, Expiry Monitoring & Location Management System

**MediChain 360** is a full-stack, enterprise-grade pharmaceutical inventory system built with **Python Flask**, **Flask-SQLAlchemy**, **MySQL** (with SQLite zero-config fallback), **Flask-Login**, **Bootstrap 5**, and **Chart.js**.

---

## 🌟 Key Features & Core Modules

### 1. Medicine Inventory Management
- **Master Catalog**: Register, edit, search, and categorize medicines with generic active ingredient names, therapeutic categories, dosage forms, strengths, and minimum reorder alert thresholds.
- **Multi-Batch Architecture**: Maintain multiple batches per medicine, each with independent batch IDs, stock quantities, manufacturing dates, expiry dates, acquisition costs, and retail prices.
- **Stock Depletion & Safety Protection**: Automatically transitions batches to `depleted` status upon reaching zero units, preventing ghost inventory.

### 2. Intelligent Expiry Monitoring System
- Automatically calculates remaining shelf-life days and applies dynamic, colour-coded safety classifications:
  - 🔴 **RED (Expired)**: Already expired (`Days < 0`). **Strictly locked from dispensing**.
  - 🟡 **YELLOW (Critical)**: Expiring within 4 months (`0 <= Days <= 120`). Prioritized for immediate FEFO dispensing.
  - 🟠 **AMBER (Watchlist)**: Expiring in 4–6 months (`121 <= Days <= 180`). Monitored for stock rotation and potential discounts.
  - 🟢 **GREEN (Healthy)**: More than 6 months shelf life remaining (`Days > 180`). Normal stock.
- Automatically recalculates statuses each day based on current date.

### 3. Smart Storage Location & Rack Tracking
- Tracks physical storage coordinates down to **Room**, **Rack Number**, and **Shelf Number** (e.g., `Main Pharmacy → Rack A1 → Shelf S1 [MAIN-A1-S1]`).
- Displays exact physical location in **every** expiry alert, pick list, and stock notification so staff can immediately locate affected items.
- **Stock Transfer Engine**: Move whole or split batches between racks/shelves while logging complete movement audit trails.
- **Physical QR Code Labels**: Generates printable QR barcodes for racks and batches.

### 4. Expiry Notification Centre
- Centralized inbox showing active and acknowledged alerts for expired, critical, and near-expiry medicines.
- **Action Recording**: Staff can acknowledge alerts and document specific actions taken (*Quarantined*, *Disposed*, *Returned to Vendor*, *Marked for Fast-Track FEFO*).
- **Issuance Lockout**: Expired batches are strictly barred from being selected or issued.

### 5. FEFO (First Expiry, First Out) Dispensing Protocol
- Algorithmic pick-list engine that automatically identifies batches with earliest valid expiry dates and allocates quantity across them.
- Displays pick location (*Room → Rack → Shelf*) for dispensary staff.
- Intercepts and excludes any expired or quarantined batches.

### 6. Slow-Moving Medicine & Turnover Analytics
- Analyzes stock inactivity across configurable periods (30, 60, 90, 120 days).
- Detects high-quantity stagnant inventory and cross-references expiry date to assign risk tiers:
  - **CRITICAL RISK**: Inactive stock expiring within 4 months.
  - **HIGH RISK**: Inactive stock expiring in 4–6 months.
- Provides actionable interventions (promotional bundling, discount markdown, department relocation).

### 7. Stock Movement Management & Wastage Audit
- Logs every inventory transaction: `received`, `issued`, `transferred`, `adjusted`, `disposed`.
- Calculates total financial loss from expired inventory and clinical waste incinerations.
- CSV export for inventory and transaction logs.

---

## 🛠️ Technology Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend** | Python 3.12, Flask 3.1, Flask-SQLAlchemy 3.1, Flask-Login 0.6, Werkzeug |
| **Database** | MySQL (via `PyMySQL` & `cryptography`) with unified SQLite fallback |
| **Frontend** | HTML5, CSS3, JavaScript (ES6+), Bootstrap 5.3, FontAwesome 6 |
| **Charts** | Chart.js 4.4 |
| **Barcodes** | QR Code Generation (`qrcode[pil]`, Pillow) |
| **Testing** | Python `unittest` (Unit tests & Full End-to-End Integration tests) |

---

## 📋 Installation & Running Guide

### 1. Prerequisites
- Python 3.10+ (Python 3.12 recommended)
- MySQL Server (Optional — SQLite runs out of the box with zero setup)

### 2. Setup Virtual Environment
```bash
# Navigate to the project directory
cd C:\Users\Hp\.gemini\antigravity\scratch\medichain360

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows PowerShell:
.\venv\Scripts\Activate.ps1
# On Linux / macOS:
source venv/bin/activate

# Install required dependencies
pip install -r requirements.txt
```

### 3. Database Configuration
By default, the application runs on **SQLite** for instant zero-configuration local execution.

To switch to **MySQL**:
1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Update the `.env` settings:
   ```ini
   DB_TYPE=mysql
   DB_USER=root
   DB_PASSWORD=your_mysql_password
   DB_HOST=localhost
   DB_PORT=3306
   DB_NAME=medichain360
   ```
3. Ensure MySQL service is running and create the database:
   ```sql
   CREATE DATABASE medichain360 CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   ```

### 4. Initialize Database & Seed Realistic Demo Data
Run the seeding script to create tables, demo accounts, physical storage racks, medicines, multi-batches (covering Red, Yellow, Amber, and Green tiers), and initial expiry alerts:
```bash
python seed_data.py
```

### 5. Start the Application Server
```bash
python run.py
```
Open your web browser and navigate to:
**http://127.0.0.1:5000**

---

## 👥 Default Demo Accounts

| Role | Username | Password | Purpose |
| :--- | :--- | :--- | :--- |
| **Administrator** | `admin` | `admin123` | Full administrative control, system settings, waste authorizations |
| **Clinical Pharmacist** | `pharmacist` | `pharma123` | FEFO dispensing, prescription fulfillment, batch intake |
| **Inventory Lead** | `inventory` | `inv123` | Rack stock transfers, location management, vendor intake |

---

## 🧪 Running Automated Tests

Run the complete test suite (Unit tests + Integration tests):
```bash
# Run unit tests
python -m unittest tests/test_medichain360.py

# Run full integration tests
python -m unittest tests/test_integration.py

# Run all tests together
python -m unittest discover tests
```

---

## 📁 Project Directory Structure

```
medichain360/
├── app/
│   ├── __init__.py           # Application Factory & Jinja Filters
│   ├── models.py             # SQLAlchemy Database Models & Relationships
│   ├── api/                  # RESTful API endpoints for Chart.js & dynamic UI
│   ├── auth/                 # Flask-Login authentication routes
│   ├── dashboard/            # KPI metrics, analytics, and overview
│   ├── expiry/               # Expiry monitor matrix & notifications centre
│   ├── inventory/            # Medicine & multi-batch catalog controllers
│   ├── locations/            # Rack & shelf management, stock transfers, QR codes
│   ├── movements/            # FEFO stock issuing, transactions, waste disposal
│   ├── reports/              # Slow-moving analytics, wastage loss, inventory valuation
│   ├── services/
│   │   ├── expiry_service.py      # Automated daily expiry scan & shelf-life calculation
│   │   ├── fefo_service.py        # FEFO pick allocation & safety lockouts
│   │   ├── slow_moving_service.py # Inactivity detection & capital risk tiers
│   │   └── qr_service.py          # Barcode & QR generator for physical shelving
│   ├── static/
│   │   ├── css/custom.css    # Polished healthcare dashboard styling & color codes
│   │   └── qrcodes/          # Generated QR code assets
│   └── templates/            # Modular Jinja2 HTML5 Bootstrap 5 templates
├── tests/
│   ├── test_medichain360.py  # Unit tests for core algorithms
│   └── test_integration.py   # End-to-end integration test flows
├── config.py                 # MySQL / SQLite database & application config
├── seed_data.py              # Demonstration data generator with realistic pharmaceutical data
├── run.py                    # Server startup script
├── requirements.txt          # Production Python dependencies
├── .env.example              # Environment variables template
└── README.md                 # System documentation
```
