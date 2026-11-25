# Secure Digital Wallet System

An academic capstone project focused on the **Analysis and Development of a Secure Digital Wallet System**, implementing defense-in-depth security principles for digital payments.

Developed progressively across an **8-Week Software Development Lifecycle (SDLC)**. **Current release: v1.0.0, all milestones complete.**

---

## 📅 8-Week Progressive Development Roadmap

| Week | Focus / Phase | Deliverable | Status |
| :---: | :--- | :--- | :---: |
| **Week 1** | **Project Initiation & Foundation** | Requirements SRS, System Architecture Blueprint, Environment Configuration, Base Flask Factory | ✅ **Done** |
| **Week 2** | **Database Schema & Persistence** | Relational SQLite Schema (`users`, `wallets`, `transactions`), Context Managers, Indexing | ✅ **Done** |
| **Week 3** | **Cryptography Subsystem** | `Fernet` Key Management, Transaction Note Encryption/Decryption, `bcrypt` Hashing Utilities | ✅ **Done** |
| **Week 4** | **Authentication & 2FA (TOTP)** | User Registration, Credential Verification, Time-based OTP via `pyotp`, Session Security | ✅ **Done** |
| **Week 5** | **Wallet Core & Balance Management** | Auto Wallet Provisioning, Balance Inquiries, Fund Loading Service & Unit Tests | ✅ **Done** |
| **Week 6** | **Peer-to-Peer Transfer Engine** | Atomic Transaction Processing, ACID Double-Entry Ledger, Rollback Verification | ✅ **Done** |
| **Week 7** | **Presentation Layer & UI** | Jinja2 Templates, Bootstrap 5 Dashboard, Transfer Interfaces, Audit History View | ✅ **Done** |
| **Week 8** | **System Testing, Security Audit & Final Report** | Test Discovery Suite (`unittest`), SQLi/CSRF/Timing Verification, Final Documentation | ✅ **Done** |

---

## ✨ Features

| Area | Capability |
| :--- | :--- |
| **Accounts** | Registration with strict validation; wallet auto-provisioned in the same transaction |
| **Authentication** | bcrypt (cost 12) + TOTP 2FA with QR-code enrolment; single-use codes; account lockout |
| **Wallet** | Balance dashboard, simulated fund loading with exact-cent `Decimal` handling |
| **Transfers** | Atomic P2P transfers under `BEGIN IMMEDIATE`; race-free conditional debit; Fernet-encrypted notes |
| **History** | Per-user audit log with decrypted notes visible only to sender and receiver |
| **Web security** | CSRF tokens, session-fixation defence, strict CSP, clickjacking protection, `no-store` caching, SRI-pinned assets |
| **Monitoring** | Security audit log (`instance/security.log`) with no secrets |

---

## 🛠️ Technology Stack

- **Backend:** Python 3.11+, Flask 3.0.0
- **Database:** SQLite 3 (ACID-compliant with parameterized execution)
- **Security & Cryptography:** `bcrypt`, `cryptography.Fernet`, `pyotp`
- **Frontend:** HTML5, CSS3, Bootstrap 5.3.3
- **Testing:** Python `unittest` + Flask test client (127 tests)

---

## 🚀 Quick Start

### 1. Clone the Repository
```bash
git clone https://github.com/utsavsah98463552/secure-digital-wallet-system.git
cd secure-digital-wallet-system
```

### 2. Create and Activate Virtual Environment
```powershell
# Windows PowerShell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Run the Test Suite
```bash
python -m unittest discover tests
# Ran 127 tests ... OK
```

### 5. Launch the Development Server
```bash
python app.py
```
Open [http://127.0.0.1:5000](http://127.0.0.1:5000), create an account, scan the QR code with an authenticator app, and sign in. See the [User & Deployment Manual](docs/user_manual.md) for production setup.

---

## 📂 Repository Structure

```
secure-digital-wallet-system/
├── app.py                     # Application factory, error handlers, security logging
├── config.py                  # Dev / Test / Prod configuration and limits
├── database.py                # SQLite access, ACID contexts, BEGIN IMMEDIATE, migrations
├── requirements.txt
├── models/                    # Domain entities
│   ├── user.py
│   ├── wallet.py
│   └── transaction.py
├── services/                  # Business logic
│   ├── encryption_service.py  # Fernet
│   ├── auth_service.py        # Registration, bcrypt, TOTP (single-use)
│   ├── wallet_service.py      # Provisioning, deposits, amount validation
│   ├── transaction_service.py # Atomic transfers, history
│   └── login_throttle.py      # Brute-force lockout
├── routes/                    # HTTP layer
│   ├── auth_routes.py
│   ├── wallet_routes.py
│   ├── transaction_routes.py
│   ├── guards.py              # CSRF + login_required
│   └── security_headers.py    # CSP, XFO, HSTS, ...
├── templates/                 # Jinja2 + Bootstrap 5
├── static/                    # CSS / JS (no inline scripts)
├── tests/                     # 127 unit, HTTP, security and end-to-end tests
└── docs/                      # Specifications and academic reports
```

---

## 📄 Documentation

**Final reports**
- [Final Project Report](docs/final_project_report.md)
- [Consolidated Progress Report (Weeks 1–8)](docs/weeks_1_to_8_consolidated_report.md)
- [Security Audit Report](docs/security_audit.md)
- [Test Plan & Test Report](docs/testing.md)
- [User & Deployment Manual](docs/user_manual.md)

**Technical specifications**
- [System Architecture Blueprint](docs/architecture.md)
- [Database Architecture & Schema](docs/database.md)
- [Security & Cryptography Specification](docs/security.md)
- [Authentication & 2FA Specification](docs/authentication.md)
- [Transfer Engine & Ledger Specification](docs/transactions.md)

**Weekly progress reports**
- [Week 1](docs/week1_progress_report.md) · [Week 2](docs/week2_progress_report.md) · [Week 3](docs/week3_progress_report.md) · [Week 4](docs/week4_progress_report.md) · [Week 5](docs/week5_progress_report.md) · [Week 6](docs/week6_progress_report.md) · [Week 7](docs/week7_progress_report.md) · [Week 8](docs/week8_progress_report.md)
- [Consolidated Weeks 1–3 (mid-term)](docs/weeks_1_to_3_consolidated_report.md)
