# FINAL PROJECT REPORT

# E-Wallets and Digital Payments: Analysis and Development of a Secure Digital Wallet System

**Course / Degree:** Bachelor of Science in Computer Science / Information Technology / Software Engineering  
**Academic Term:** Capstone Project / Final Year Project (8-Week Lifecycle)  
**Student Name:** Utsav Sah  
**Project Supervisor:** [Supervisor / Professor Name]  
**Submission Date:** November 9, 2026  
**Release:** v1.0.0  
**Repository:** [https://github.com/utsavsah98463552/secure-digital-wallet-system](https://github.com/utsavsah98463552/secure-digital-wallet-system)

---

## Abstract

Digital wallets have become core financial infrastructure, but they concentrate several high-value attack surfaces: credentials, account balances and private payment metadata. This project analysed the main security risks of e-wallet systems and built a prototype that addresses each one with an explicit, tested control. The system is written in Python 3.11 with Flask 3.0 and SQLite. It combines adaptive password hashing (bcrypt), RFC 6238 time-based one-time passwords with replay protection, field-level authenticated encryption (Fernet: AES-128-CBC + HMAC-SHA256) for TOTP seeds and transaction notes, and an atomic transfer engine. The engine uses conditional debits and `BEGIN IMMEDIATE` write locks to prevent double-spending under concurrency. The web layer adds synchroniser-token CSRF protection, session-fixation defence, a strict Content-Security-Policy and per-account brute-force lockout. Development followed an 8-week incremental lifecycle with a progress report each week. The final system meets all 7 functional and 5 non-functional requirements, passes 127 automated tests (unit, HTTP integration, security and end-to-end), and addresses or documents every category of the OWASP Top 10 (2021) that applies.

**Keywords:** digital wallet, e-payment security, two-factor authentication, TOTP, bcrypt, Fernet, ACID transactions, race conditions, CSRF, OWASP Top 10

---

## Table of Contents

1. Introduction
2. Background & Literature Review
3. Requirements Analysis
4. Methodology
5. System Design
6. Implementation
7. Testing & Evaluation
8. Security Evaluation
9. Discussion
10. Conclusion & Future Work
11. References
12. Appendices

---

## 1. Introduction

### 1.1 Context
Mobile and web wallets such as PayPal, Paytm, Alipay, eSewa and Khalti in Nepal let users store value and pay peers without cash. For many users they are the main financial account, so a security flaw causes direct financial loss.

### 1.2 Problem Statement
The Week 1 analysis identified four recurring weaknesses in wallet prototypes and in reported incidents:
1. **Weak authentication.** Fast or unsalted password hashes and no second factor.
2. **Non-atomic money movement.** A crash or race between the debit and the credit loses or creates money.
3. **Plaintext sensitive data.** Memos and MFA secrets readable from a leaked database.
4. **Injection and web-layer flaws.** SQL injection, XSS and CSRF.

### 1.3 Aim & Objectives
**Aim:** to design, implement and evaluate a digital wallet prototype in which each of these weaknesses is addressed by a specific, verifiable control.

| # | Objective | Achieved in |
| :---: | :--- | :---: |
| O1 | Salted adaptive password hashing and TOTP 2FA | Weeks 3–4, 8 |
| O2 | Wallet provisioning, balance inquiry and deposits | Week 5 |
| O3 | Atomic, race-free P2P transfers | Week 6 |
| O4 | Authenticated encryption of sensitive fields at rest | Weeks 3, 4, 6 |
| O5 | Defensive web architecture (layering, parameterised SQL, CSRF, headers) | Weeks 1, 2, 7, 8 |
| O6 | Verification through automated testing and a security audit | All weeks, 8 |

### 1.4 Scope
In scope: single-currency P2P transfers, simulated fund loading, TOTP 2FA, encrypted memos, audit history, a web UI and automated tests. Out of scope: real payment gateways, multi-currency, KYC, email verification, password reset, distributed databases.

---

## 2. Background & Literature Review

### 2.1 Password Storage
General-purpose hashes (MD5, SHA-1, SHA-256) are designed to be fast, and GPUs compute billions per second. OWASP's Password Storage Cheat Sheet and NIST SP 800-63B recommend deliberately slow, salted functions such as bcrypt, scrypt or Argon2. bcrypt (Provos & Mazières, 1999) is based on the Blowfish key schedule, has a tunable cost parameter and a built-in 128-bit salt. Its input is limited to 72 bytes, which this project handles explicitly.

### 2.2 Multi-Factor Authentication
HOTP (RFC 4226) derives a one-time code from HMAC-SHA1 over a counter. TOTP (RFC 6238) replaces the counter with ⌊t / 30 s⌋. RFC 6238 §5.2 recommends that a verifier **should not accept the same OTP twice**; this project implements that recommendation in Week 8. TOTP protects against password reuse and credential stuffing, but not against real-time phishing proxies. That limitation is discussed in §9.

### 2.3 Authenticated Encryption
Encryption without integrity (e.g. raw AES-CBC) is vulnerable to padding-oracle and bit-flipping attacks. Fernet combines AES-128-CBC with HMAC-SHA256 in an encrypt-then-MAC construction, using a random IV per token, and rejects any modified token before decrypting it.

### 2.4 Transaction Integrity
ACID properties (Härder & Reuter, 1983) are the basis of financial persistence. The *check-then-act* race, also called *time-of-check to time-of-use*, is a well-known cause of double-spending in wallet and gift-card systems. Standard mitigations are atomic conditional updates, pessimistic locking (`SELECT … FOR UPDATE`, or SQLite's `BEGIN IMMEDIATE`) and database constraints.

### 2.5 Web Application Security
The OWASP Top 10 (2021) is the reference taxonomy for web risks. CSRF is mitigated by the synchroniser-token pattern (OWASP CSRF Prevention Cheat Sheet) together with `SameSite` cookies. XSS is mitigated by contextual output encoding and a Content-Security-Policy (W3C CSP Level 3).

---

## 3. Requirements Analysis

### 3.1 Functional Requirements

| ID | Requirement | Status |
| :--- | :--- | :---: |
| FR1 | Register with unique username, valid email, ≥ 8-char password; generate 160-bit TOTP seed | ✅ |
| FR2 | Login requires password **and** a valid 6-digit TOTP (30 s step) | ✅ |
| FR3 | Every account automatically gets a wallet with balance 0.00 | ✅ |
| FR4 | Add simulated funds with positive-amount validation | ✅ |
| FR5 | Transfer to another user by username; reject insufficient funds and self-transfer | ✅ |
| FR6 | Optional transaction note, Fernet-encrypted at rest, decrypted only for the parties | ✅ |
| FR7 | Chronological history for sender and receiver with decrypted notes | ✅ |

### 3.2 Non-Functional Requirements

| ID | Requirement | Status |
| :--- | :--- | :---: |
| NFR1 | No plaintext passwords; keys from environment variables | ✅ (enforced in production) |
| NFR2 | Transfers atomic with rollback on any failure | ✅ (verified under crash and concurrency) |
| NFR3 | 100 % parameterised SQL | ✅ |
| NFR4 | HttpOnly, SameSite=Lax, 30-minute idle sessions | ✅ |
| NFR5 | Modular, layered, SOLID design | ✅ |

### 3.3 Requirements Added During Development
Security analysis during implementation led to these extra requirements: CSRF protection (Week 7), account lockout, OTP replay protection, security headers and audit logging (all Week 8).

---

## 4. Methodology

An **incremental, iterative SDLC** with eight one-week increments was used. Each increment followed the same cycle:

```
 plan (previous week's report) → design → implement → unit-test → document → progress report → commit
```

Each week ended with three commits (`feat:`, `test:`, `docs:`), so the git history mirrors the academic progression. **Test-first verification** was applied to all security-relevant behaviour. Every control is accompanied by a test that would fail if the control were removed.

| Week | Increment | Cumulative Tests |
| :---: | :--- | :---: |
| 1 | Initiation, SRS, architecture, configuration | 4 |
| 2 | Relational schema & ACID persistence | 8 |
| 3 | Cryptography subsystem | 15 |
| 4 | Authentication & TOTP 2FA | 34 |
| 5 | Wallet core | 49 |
| 6 | Transfer engine | 70 |
| 7 | Presentation layer | 98 |
| 8 | Audit, hardening, system test | 127 |

---

## 5. System Design

### 5.1 Architecture
A four-tier service-layer architecture (Week 1):

```
┌──────────────────────────────────────────────────────────────────────┐
│ Presentation  routes/ (auth, wallet, transactions) + templates/      │
│               guards: CSRF, login_required · security headers        │
├──────────────────────────────────────────────────────────────────────┤
│ Services      AuthService · WalletService · TransactionService       │
│               EncryptionService · LoginThrottle                      │
├──────────────────────────────────────────────────────────────────────┤
│ Domain        User · Wallet · Transaction  (immutable dataclasses)   │
├──────────────────────────────────────────────────────────────────────┤
│ Persistence   Database: get_connection() · transaction() (IMMEDIATE) │
│               SQLite: users · wallets · transactions                 │
└──────────────────────────────────────────────────────────────────────┘
```

Dependency rule: each layer calls only the layer below it. Routes contain no SQL or cryptography, and services do not import Flask. All services can therefore be unit-tested without a web server.

### 5.2 Data Model

```
users (1) ──── (1) wallets
  │ id, username UNIQUE, email UNIQUE,            id, user_id UNIQUE FK,
  │ password_hash (bcrypt), otp_secret (Fernet),  balance REAL CHECK(≥0)
  │ last_otp_step, created_at
  │
  └── (1) ──── (N) transactions
                   id, sender_id FK, receiver_id FK, amount CHECK(>0),
                   encrypted_note (Fernet), transaction_type ∈ {deposit, transfer},
                   timestamp
```

### 5.3 Key Sequences

**Two-factor login:**
```
Browser            auth_routes            AuthService / LoginThrottle          DB
  │ POST /login ──▶ │ throttle.locked? ─────▶│                                    │
  │                 │ authenticate() ───────▶│ bcrypt.checkpw ──────────────────▶ │
  │ ◀─ 302 /verify ─│ session = {pending}    │                                    │
  │ POST /verify ──▶│ verify_totp() ────────▶│ HMAC match → UPDATE last_otp_step ▶│
  │ ◀─ 302 /wallet ─│ session.clear(); user_id; rotate CSRF                       │
```

**Atomic transfer:** validate → encrypt note → `BEGIN IMMEDIATE` → resolve recipient → conditional debit → credit → ledger insert → `COMMIT` (any failure → `ROLLBACK`).

---

## 6. Implementation

### 6.1 Technology Stack

| Layer | Technology | Version |
| :--- | :--- | :--- |
| Language | Python | 3.11 |
| Web framework | Flask (Jinja2, Werkzeug) | 3.0.0 |
| Database | SQLite | 3 (stdlib) |
| Password hashing | bcrypt | 4.1.2 |
| Encryption | cryptography (Fernet) | 41.0.7 |
| TOTP | pyotp | 2.9.0 |
| UI | Bootstrap (SRI-pinned), qrcodejs | 5.3.3, 1.0.0 |
| Testing | unittest, Flask test client | stdlib |

### 6.2 Code Metrics

| Area | Files |
| :--- | :--- |
| Configuration & factory | `config.py`, `app.py` |
| Persistence | `database.py` |
| Domain models | `models/user.py`, `wallet.py`, `transaction.py` |
| Services | `services/encryption_service.py`, `auth_service.py`, `wallet_service.py`, `transaction_service.py`, `login_throttle.py` |
| Routes & guards | `routes/auth_routes.py`, `wallet_routes.py`, `transaction_routes.py`, `guards.py`, `security_headers.py` |
| Templates & assets | 11 Jinja2 templates, `static/css/style.css`, `static/js/app.js` |
| Tests | 9 test modules + `tests/helpers.py`, 127 tests |

### 6.3 Selected Implementation Highlights

**Race-free conditional debit** (`services/transaction_service.py`):
```python
with self.db.transaction() as conn:            # BEGIN IMMEDIATE
    debited = conn.execute(
        'UPDATE wallets SET balance = ROUND(balance - ?, 2) '
        'WHERE user_id = ? AND balance >= ?',
        (float(amount), sender_id, float(amount))).rowcount
    if debited != 1:
        raise InsufficientFundsError(...)
    ...                                        # credit + ledger insert, same transaction
```

**Single-use TOTP** (`services/auth_service.py`):
```python
if hmac.compare_digest(totp.generate_otp(step), code):
    return self.db.execute_update(
        'UPDATE users SET last_otp_step = ? WHERE id = ? AND last_otp_step < ?',
        (step, user.id, step)) == 1
```

**Monetary precision** (`services/wallet_service.py`): `Decimal` parsing rejects sub-cent, non-finite and out-of-range values. Writes use `ROUND(…, 2)` and reads are converted back with `to_money()`.

**CSRF guard** (`routes/guards.py`): a global `before_request` validates a 256-bit session token with `hmac.compare_digest` on every unsafe method.

### 6.4 User Interface
Bootstrap 5 pages: registration, 2FA enrolment (QR code, shown once), two-step sign-in, dashboard (balance card, totals, recent activity), add funds, send money, history (colour-coded Deposit / Received / Sent), and error pages. The pages contain no inline JavaScript, so a strict CSP can be applied.

---

## 7. Testing & Evaluation

### 7.1 Results

| Level | Modules | Tests | Pass |
| :--- | :--- | :---: | :---: |
| Unit / service | config, database, encryption, auth, wallet, transactions | 70 | 70 |
| HTTP integration | routes | 28 | 28 |
| Security | security | 27 | 27 |
| System (end-to-end) | integration | 2 | 2 |
| **Total** | | **127** | **127 (100 %)** |

Runtime: 17.3 s. Every functional and non-functional requirement is traced to specific tests in [`docs/testing.md`](testing.md) §4.

### 7.2 Correctness Under Failure and Concurrency

| Experiment | Expected | Result |
| :--- | :--- | :---: |
| Crash injected after debit + credit, before ledger insert | Both balances restored, no ledger row | ✅ |
| Wallet insert fails during signup | No orphan user row | ✅ |
| 20 threads × 10.00 from a 100.00 wallet | 10 succeed, 10 rejected, final 0.00 | ✅ (stable over repeated runs) |
| Concurrent A→B and B→A streams | Σ balances unchanged | ✅ |
| 10 × 0.10 deposits | Exactly 1.00 | ✅ |
| 3-user scenario, 6 money movements + 1 rejection | Σ balances = Σ deposits | ✅ |

### 7.3 Data-at-Rest Verification
The integration test reads the raw SQLite file and confirms that the test password, the TOTP seed and the note text do **not** appear. bcrypt (`$2b$`) and Fernet (`gAAAAA`) markers do appear.

---

## 8. Security Evaluation

The Week 8 audit ([`docs/security_audit.md`](security_audit.md)) applied STRIDE and the OWASP Top 10 (2021) to the Week 7 release candidate.

| Result | Count |
| :--- | :---: |
| Findings | 7 (1 High, 3 Medium, 2 Low, 1 Info) |
| Remediated | 7 |
| OWASP categories mitigated | 8 of 9 applicable (A06 partial: no automated CVE scanning) |

**Security controls by layer:**

| Layer | Controls |
| :--- | :--- |
| Browser | CSP (no inline script), X-Frame-Options, nosniff, HSTS, SRI, `no-store` |
| Session | HttpOnly, SameSite=Lax, Secure (prod), 30-min idle, fixation defence, CSRF token |
| Authentication | bcrypt-12, TOTP 2FA, single-use codes, generic errors, timing equalisation, lockout |
| Business logic | Decimal validation, limits, self-transfer block, ownership checks in SQL |
| Persistence | Parameterised SQL, `BEGIN IMMEDIATE`, conditional debit, `CHECK` constraints, FKs |
| Data at rest | Fernet for seeds and notes; keys outside DB; production refuses default keys |
| Monitoring | Security audit log without secrets |

---

## 9. Discussion

### 9.1 Achievements
- Every requirement is met and traced to a test that would fail if the control were removed.
- Concurrency safety was **demonstrated**, not only asserted: multi-threaded tests show that money is conserved and no overdraft occurs.
- The project goes beyond the Week 1 SRS with CSRF protection, lockout, OTP replay protection, CSP and audit logging, all found through the project's own security analysis.

### 9.2 Limitations
| Limitation | Impact | Mitigation path |
| :--- | :--- | :--- |
| TOTP is phishable by real-time proxies | An attacker relaying credentials and code live can log in | WebAuthn / passkeys (FIDO2) |
| Lockout enables targeted DoS | A known username can be locked repeatedly | IP rate limiting, CAPTCHA, email unlock |
| In-memory lockout state | Lost on restart; not shared across processes | Redis / DB-backed counters |
| Client-side sessions | Cannot be revoked server-side before expiry | Server-side session store |
| `REAL` money column | Relies on rounding discipline | Integer minor units (cents) |
| SQLite | Serialised writes limit throughput | PostgreSQL with row-level locks |
| No account recovery | Losing the phone means losing access | Recovery codes, verified email reset |

### 9.3 Lessons Learned
1. **Security controls interact.** Adding account lockout in Week 8 made the Week 7 per-session OTP limit redundant until the limits were rebalanced. Tests caught this immediately.
2. **Key management is a data-durability concern, not only a confidentiality one.** A regenerated key silently destroys all encrypted data.
3. **Put invariants in the database.** `CHECK (balance >= 0)` turns an application bug into a failed transaction rather than corrupted money.
4. **Testability shapes design.** Injectable clocks, the `config_overrides` factory parameter and shared-connection service methods were all added to make behaviour provable.

---

## 10. Conclusion & Future Work

The project met its aim. Its prototype digital wallet shows how adaptive hashing, two-factor authentication, authenticated encryption, atomic and race-free transactions, and layered web defences combine to address the main threats to e-wallet systems. The 8-week incremental process produced working software, a test suite of 127 cases, and a documented security evaluation.

**Future work:**
1. FIDO2/WebAuthn passwordless authentication.
2. PostgreSQL migration with integer-cent amounts and row-level locking.
3. Real payment-gateway integration (sandbox) with idempotency keys and webhooks.
4. Key rotation with `MultiFernet` and KMS-held keys.
5. Fraud heuristics: velocity limits, anomaly detection on transfer patterns.
6. CI pipeline with `pip-audit`, static analysis (Bandit) and coverage reporting.
7. A REST API with token authentication for a mobile client.

---

## 11. References

1. Provos, N. & Mazières, D. (1999). *A Future-Adaptable Password Scheme.* USENIX Annual Technical Conference.
2. M'Raihi, D. et al. (2005). *RFC 4226: HOTP: An HMAC-Based One-Time Password Algorithm.* IETF.
3. M'Raihi, D. et al. (2011). *RFC 6238: TOTP: Time-Based One-Time Password Algorithm.* IETF.
4. Grassi, P. et al. (2017, updated). *NIST SP 800-63B: Digital Identity Guidelines: Authentication and Lifecycle Management.* NIST.
5. OWASP Foundation (2021). *OWASP Top 10: 2021.* https://owasp.org/Top10/
6. OWASP Foundation. *Password Storage Cheat Sheet; CSRF Prevention Cheat Sheet; Session Management Cheat Sheet.* https://cheatsheetseries.owasp.org/
7. Fernet Specification. https://github.com/fernet/spec/blob/master/Spec.md
8. Härder, T. & Reuter, A. (1983). *Principles of Transaction-Oriented Database Recovery.* ACM Computing Surveys 15(4).
9. Shostack, A. (2014). *Threat Modeling: Designing for Security.* Wiley. (STRIDE)
10. W3C (2023). *Content Security Policy Level 3.* https://www.w3.org/TR/CSP3/
11. SQLite Documentation. *Transactions; Locking and Concurrency; In-Memory Databases.* https://www.sqlite.org/docs.html
12. Pallets Projects. *Flask 3.0 Documentation: Security Considerations.* https://flask.palletsprojects.com/

---

## 12. Appendices

- **A.** Weekly progress reports: `docs/week1_progress_report.md` … `docs/week8_progress_report.md`
- **B.** Consolidated progress report: `docs/weeks_1_to_8_consolidated_report.md`
- **C.** Architecture blueprint: `docs/architecture.md`
- **D.** Database specification: `docs/database.md`
- **E.** Security specification: `docs/security.md`
- **F.** Authentication specification: `docs/authentication.md`
- **G.** Transfer engine specification: `docs/transactions.md`
- **H.** Security audit report: `docs/security_audit.md`
- **I.** Test plan & report: `docs/testing.md`
- **J.** User & deployment manual: `docs/user_manual.md`

---

**Declaration:** [Insert your institution's required declaration of originality, including any disclosure of AI-assisted tools used during development.]

*Student Signature:* ___________________________  *Date:* ___________________________

*Supervisor Signature:* ___________________________  *Date:* ___________________________
