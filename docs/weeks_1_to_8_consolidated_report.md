# ACADEMIC PROGRESS REPORT (WEEKS 1 — 8 CONSOLIDATED)

**Project Title:** E-Wallets and Digital Payments: Analysis and Development of a Secure Digital Wallet System  
**Course / Degree:** Bachelor of Science in Computer Science / Information Technology / Software Engineering  
**Academic Term:** Capstone Project / Final Year Project (8-Week Lifecycle)  
**Reporting Period:** Weeks 1 to 8 — Complete Software Development Lifecycle  
**Submission Date:** November 9, 2026  
**Student Name:** Utsav Sah  
**Project Supervisor:** [Supervisor / Professor Name]  
**Repository:** [https://github.com/utsavsah98463552/secure-digital-wallet-system](https://github.com/utsavsah98463552/secure-digital-wallet-system)

---

## 1. Executive Summary

This report consolidates the full 8-week development of the **Secure Digital Wallet System**, a prototype e-wallet built to show how defence-in-depth security controls address the main threats to digital payment platforms: credential compromise, non-atomic or race-prone money movement, plaintext exposure of sensitive data, and web-layer attacks.

The project moved through eight weekly increments:

| Phase | Weeks | Theme |
| :--- | :---: | :--- |
| Foundation | 1–3 | Requirements, architecture, persistence, cryptography |
| Core Features | 4–6 | Authentication & 2FA, wallet core, transfer engine |
| Delivery & Assurance | 7–8 | Web interface, security audit, hardening, system testing |

**Final status:** all **7 functional** and **5 non-functional** requirements implemented; **127 automated tests passing (100 %)**; **7 audit findings remediated**; release **v1.0.0**.

---

## 2. 8-Week SDLC Milestone Schedule

| Week | Focus / Phase | Deliverable | Status |
| :---: | :--- | :--- | :---: |
| **Week 1** | **Project Initiation & Foundation** | Requirements SRS, System Architecture Blueprint, Multi-Env Config (`config.py`), Base Flask Factory | ✅ **Done** |
| **Week 2** | **Database Schema & Persistence** | Relational SQLite Schema (`users`, `wallets`, `transactions`), Context Managers, Indexing | ✅ **Done** |
| **Week 3** | **Cryptography Subsystem** | `Fernet` Key Management, Transaction Note Encryption/Decryption, `bcrypt` Hashing Utilities | ✅ **Done** |
| **Week 4** | **Authentication & 2FA (TOTP)** | User Registration, Credential Verification, Time-based OTP via `pyotp`, Session Security | ✅ **Done** |
| **Week 5** | **Wallet Core & Balance Management** | Auto Wallet Provisioning, Balance Inquiries, Fund Loading Service & Unit Tests | ✅ **Done** |
| **Week 6** | **Peer-to-Peer Transfer Engine** | Atomic Transaction Processing, ACID Double-Entry Ledger, Rollback Verification | ✅ **Done** |
| **Week 7** | **Presentation Layer & UI** | Jinja2 Templates, Bootstrap 5 Dashboard, Transfer Interfaces, Audit History View | ✅ **Done** |
| **Week 8** | **System Testing, Security Audit & Final Report** | Test Discovery Suite (`unittest`), SQLi/CSRF/Timing Verification, Final Documentation | ✅ **Done** |

---

## 3. Detailed Weekly Progress Breakdown

### 3.1 Week 1: Initiation, Requirements & Environment Bootstrap
- **Formal Requirements Specification (SRS):** 7 functional requirements (FR1–FR7: registration, 2FA, wallet lifecycle, fund loading, P2P transfers, encrypted memos, audit history) and 5 non-functional requirements (NFR1–NFR5: confidentiality, atomicity, SQLi immunity, session security, modularity).
- **4-Tier Service Layer Architecture:** Presentation (`routes/`), Business Logic (`services/`), Domain (`models/`), Persistence (`database.py`). Routes may not contain SQL or cryptography.
- **Configuration Management:** `DevelopmentConfig`, `TestingConfig`, `ProductionConfig` with `HttpOnly`, `SameSite=Lax` and 30-minute session lifetime.
- **Repository hygiene:** `.gitignore` excludes `*.db`, `.env`, `*.key`, `instance/`.
- **Verification:** `tests/test_config.py`, 4 tests.

### 3.2 Week 2: Relational Schema & Persistence Layer
- **Schema:** `users` (unique username/email, password hash, OTP seed), `wallets` (strict 1:1 via `user_id UNIQUE`, `ON DELETE CASCADE`), `transactions` (sender/receiver FKs, amount, encrypted note).
- **ACID context manager:** `Database.get_connection()` commits on success and rolls back on any exception, with `PRAGMA foreign_keys = ON`.
- **Indexes:** `idx_transactions_sender`, `idx_transactions_receiver`, `idx_wallets_user`.
- **Verification:** `tests/test_database.py`, 4 tests (schema, parameterised I/O, UNIQUE, rollback). Cumulative total: 8.

### 3.3 Week 3: Security & Cryptography Subsystem
- **`EncryptionService`:** Fernet (AES-128-CBC, PKCS7, random 128-bit IV, HMAC-SHA256), with UTF-8 handling and None/empty sanitisation.
- **bcrypt analysis:** adaptive cost and per-password salt; why fast hashes are unsuitable.
- **Verification:** `tests/test_encryption.py`, 7 tests (round-trip, Unicode/emoji, tamper → `InvalidToken`, bcrypt). Cumulative total: 15.

### 3.4 Week 4: Authentication & Two-Factor Authentication
- **`User` model:** frozen dataclass; credentials excluded from `repr()`.
- **`AuthService.register`:** allow-list username regex; case-insensitive uniqueness; password ≥ 8 chars with letter + digit and ≤ 72 bytes; bcrypt cost 12; 160-bit TOTP seed **encrypted with Fernet at rest**.
- **`authenticate`:** generic error message, plus a dummy-hash comparison so timing does not reveal valid usernames.
- **`verify_totp`:** RFC 6238, 6 digits, ±1 step window, provisioning URI for authenticator apps.
- **Defect fixed:** the dev encryption key was regenerated on restart, which would have made every OTP seed undecryptable. Keys are now persisted in `instance/` (dev only).
- **Verification:** `tests/test_auth.py`, 19 tests. Cumulative total: 34.

### 3.5 Week 5: Wallet Core & Balance Management
- **`Wallet` model** with exact `Decimal` balances.
- **`parse_amount`:** rejects non-numeric, NaN/Infinity, ≤ 0, sub-cent and over-limit values (deposit limit 10,000.00).
- **Atomic signup:** user row and wallet row in **one transaction**. Tested by injecting a failure into wallet creation.
- **`deposit`:** balance update + `deposit` ledger entry in one transaction.
- **Float-drift mitigation:** Decimal in, `ROUND(…, 2)` on write, Decimal out. Ten deposits of 0.10 give exactly 1.00.
- **Schema hardening:** `CHECK (balance >= 0)`, `CHECK (amount > 0)`, `transaction_type ∈ {deposit, transfer}`, plus an in-place migration (`_ensure_column`).
- **Verification:** `tests/test_wallet.py`, 15 tests. Cumulative total: 49.

### 3.6 Week 6: Peer-to-Peer Transfer Engine
- **`Database.transaction()`:** `BEGIN IMMEDIATE` write lock with a 10 s busy timeout.
- **Transfer pipeline:** validate → encrypt note → lock → resolve recipient (case-insensitive) → block self-transfer → **conditional debit (`WHERE balance >= ?`)** → credit → ledger insert → commit.
- **Double-spend race eliminated** by two independent controls (atomic conditional update + pessimistic lock), with the DB `CHECK` as a backstop.
- **Authorised history:** ownership predicate in every query; tampered notes show `[note unavailable]`; dashboard summary totals.
- **Verification:** `tests/test_transactions.py`, 21 tests, including a crash injected mid-transfer, a **20-thread overdraft attack** (exactly 10 of 20 succeed), and bidirectional concurrent transfers. Cumulative total: 70.

### 3.7 Week 7: Presentation Layer & User Interface
- **Blueprints:** `auth` (register, login, verify-otp, logout), `wallet` (dashboard, deposit), `transactions` (send, history).
- **Two-step login state machine:** `pending_user_id` (300 s, limited attempts) → `user_id` only after TOTP; `session.clear()` at each transition (fixation defence).
- **CSRF:** 256-bit synchroniser token, constant-time check on every unsafe method, rotated at login; POST-only logout.
- **UI:** 11 Bootstrap 5.3.3 templates (SRI-pinned), QR-code enrolment, colour-coded history, custom error pages; **no inline JavaScript**.
- **Testability:** `create_app(..., config_overrides)` and a `WebTestCase` helper that generates real TOTP codes.
- **Verification:** `tests/test_routes.py`, 28 HTTP tests. Cumulative total: 98.

### 3.8 Week 8: Security Audit, Hardening & System Testing
- **Audit:** STRIDE threat model + OWASP Top 10 (2021) review → 7 findings (1 High, 3 Medium, 2 Low, 1 Info), all remediated.
- **F-01 Account lockout:** 5 password/OTP failures in 15 min → 15-min lock; unknown usernames are treated identically; per-session OTP limit lowered to 3.
- **F-02 Single-use TOTP:** `users.last_otp_step` compare-and-set update.
- **F-03 Security headers:** CSP without `unsafe-inline`, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, COOP, `Cache-Control: no-store`, HSTS.
- **F-04 Production key enforcement:** start-up fails without `SECRET_KEY` / `ENCRYPTION_KEY`.
- **F-05 Audit log:** rotating `instance/security.log`; secrets never logged.
- **F-06 `:memory:` defect:** named shared-cache in-memory database.
- **Verification:** `tests/test_security.py` (27) + `tests/test_integration.py` (2). These include SQLi/XSS payload suites, a 3-user ledger reconciliation and a raw database-file plaintext scan. **Final total: 127.**
- **Documentation:** security audit report, test report, user manual, final project report, this consolidated report.

---

## 4. Requirements Fulfilment

| Requirement | Implemented In | Week | Key Tests |
| :--- | :--- | :---: | :--- |
| FR1 Registration | `AuthService.register`, `/auth/register` | 4, 7 | `TestRegistration` |
| FR2 Two-factor login | `authenticate`, `verify_totp`, `/auth/login`, `/auth/verify-otp` | 4, 7, 8 | `TestTOTP`, `test_full_two_factor_login`, `TestOTPReplay` |
| FR3 Wallet lifecycle | `WalletService.create_wallet` (atomic with signup) | 5 | `TestWalletProvisioning` |
| FR4 Fund loading | `WalletService.deposit`, `/wallet/deposit` | 5, 7 | `TestDeposits` |
| FR5 P2P transfers | `TransactionService.transfer`, `/transactions/send` | 6, 7 | `TestTransferSuccess`, `TestTransferRejections` |
| FR6 Encrypted notes | `EncryptionService` + `transfer` | 3, 6 | `TestEncryptedNotes` |
| FR7 Audit history | `get_history`, `/transactions/history` | 6, 7 | `TestHistory` |
| NFR1 Confidentiality | bcrypt, Fernet, env keys | 3, 4, 8 | `test_sensitive_data_never_stored_in_plaintext` |
| NFR2 Atomicity | `get_connection`, `transaction()` | 2, 6 | `TestAtomicity` |
| NFR3 SQLi immunity | Parameterised queries | 2–8 | `TestSQLInjection` |
| NFR4 Session security | Config + two-step login | 1, 7 | `test_session_cookie_flags` |
| NFR5 Modularity | 4-tier architecture | 1–8 | Services tested without Flask |

---

## 5. Final Verification & System Health

```text
$ python -m unittest discover tests
...............................................................................................................................
----------------------------------------------------------------------
Ran 127 tests in 17.258s

OK
```

| Test Module | Tests |
| :--- | :---: |
| test_config | 4 |
| test_database | 4 |
| test_encryption | 7 |
| test_auth | 19 |
| test_wallet | 15 |
| test_transactions | 21 |
| test_routes | 28 |
| test_security | 27 |
| test_integration | 2 |
| **Total** | **127** |

`GET /health`:
```json
{
  "status": "healthy",
  "database": "connected",
  "cryptography": { "algorithm": "Fernet (AES-128-CBC + HMAC-SHA256)", "status": "operational" },
  "authentication": { "password_hashing": "bcrypt (cost 12)", "second_factor": "TOTP (RFC 6238, 30s step)" },
  "security": {
    "csrf_protection": true,
    "login_lockout": "5 attempts / 15 min",
    "security_headers": true,
    "session_httponly": true,
    "session_lifetime_sec": 1800
  }
}
```

---

## 6. Version Control Summary

Each week was committed as three conventional commits (`feat:`, `test:`, `docs:`), so the repository history reflects the incremental lifecycle:

| Week | Version | Commits |
| :---: | :---: | :--- |
| 1 | 0.1.0 | config & dependencies · app factory + config tests · architecture + week 1 report |
| 2 | 0.2.0 | SQLite persistence layer · database tests · database docs + week 2 report |
| 3 | 0.3.0 | Fernet encryption service · crypto tests · security spec + week 3 report |
| 4 | 0.4.0 | registration, bcrypt login, TOTP · auth tests · auth spec + week 4 report |
| 5 | 0.5.0 | wallet provisioning & deposits · wallet tests · schema docs + week 5 report |
| 6 | 0.6.0 | atomic transfer engine · transfer/concurrency tests · ledger spec + week 6 report |
| 7 | 0.7.0 | blueprints, templates, CSRF · HTTP tests · route map + week 7 report |
| 8 | 1.0.0 | audit hardening · security + e2e tests · audit/test/user/final reports |

---

## 7. Conclusion

The Secure Digital Wallet System was delivered on schedule over eight weeks, and every milestone in the Week 1 roadmap is complete. Each security property claimed in the documentation is backed by an automated test that would fail if the control were removed. Remaining risks (phishable TOTP, lockout-based DoS, single-process throttle state, SQLite scalability) are documented with concrete mitigation paths in [`docs/security_audit.md`](security_audit.md) §5 and [`docs/final_project_report.md`](final_project_report.md) §9–10.

---

**Supervisor Review Notes:**
- *Supervisor Signature:* ___________________________
- *Date:* ___________________________
- *Final Assessment / Feedback:*
