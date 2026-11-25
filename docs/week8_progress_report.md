# ACADEMIC PROJECT PROGRESS REPORT — WEEK 8 (FINAL)

**Project Title:** E-Wallets and Digital Payments: Analysis and Development of a Secure Digital Wallet System  
**Course / Degree:** Bachelor of Science in Computer Science / Information Technology / Software Engineering  
**Academic Term:** Capstone Project / Final Year Project (8-Week Lifecycle)  
**Reporting Period:** Week 8 — System Testing, Security Audit, Hardening & Final Documentation  
**Submission Date:** November 9, 2026  
**Student Name:** Utsav Sah  
**Project Supervisor:** [Supervisor / Professor Name]  
**Repository Link:** [https://github.com/utsavsah98463552/secure-digital-wallet-system](https://github.com/utsavsah98463552/secure-digital-wallet-system)

---

## 1. Executive Summary

Week 8 closed the 8-week lifecycle. Instead of adding features, it treated the Week 7 build as a **release candidate** and attacked it. A STRIDE threat model and an OWASP Top 10 (2021) review of the finished system produced **seven findings**: one High, three Medium, two Low and one Informational. All seven were remediated, and each testable finding now has a regression test.

The week produced:
- four hardening features: **account lockout**, **single-use TOTP codes**, **HTTP security headers / CSP**, **security audit logging**;
- two configuration and defect fixes: **production key enforcement** and the **`:memory:` database defect**;
- **29 new tests** (27 security + 2 end-to-end), giving **127 automated tests, 100 % passing**;
- the final documentation set: security audit report, test report, user manual, final project report and consolidated Weeks 1–8 report.

The release is tagged **v1.0.0**.

---

## 2. Objectives for Week 8

| # | Objective | Outcome |
| :---: | :--- | :---: |
| 1 | Threat-model and audit the complete system | ✅ STRIDE + OWASP Top 10 (`docs/security_audit.md`) |
| 2 | Remediate all High/Medium findings | ✅ F-01 … F-04 fixed |
| 3 | Remediate Low/Info findings | ✅ F-05 … F-07 fixed |
| 4 | Security verification test suite | ✅ `tests/test_security.py` (27 tests) |
| 5 | End-to-end system test | ✅ `tests/test_integration.py` (2 tests) |
| 6 | Final documentation | ✅ 5 documents + updated specs |

---

## 3. Security Audit Summary

| ID | Severity | Finding | Fix |
| :---: | :---: | :--- | :--- |
| F-01 | High | No brute-force protection | `LoginThrottle`: 5 failures / 15 min → 15-min lockout (password **and** OTP failures) |
| F-02 | Medium | TOTP codes reusable within window | `users.last_otp_step` compare-and-set |
| F-03 | Medium | No HTTP security headers | CSP (no inline script), XFO, nosniff, Referrer/Permissions-Policy, COOP, no-store, HSTS |
| F-04 | Medium | Production silently used random keys | `ProductionConfig.init_app` raises without env keys |
| F-05 | Low | No audit trail | `security` logger → rotating `instance/security.log` |
| F-06 | Low | `:memory:` DB lost schema per connection | Named shared-cache in-memory URI + anchor connection |
| F-07 | Info | `/health` echoed exception text | Generic status (fixed in Week 7 refactor, confirmed) |

Full analysis, STRIDE table, OWASP mapping and residual risks: [`docs/security_audit.md`](security_audit.md).

---

## 4. Implementation Details

### 4.1 Account Lockout (`services/login_throttle.py`)

```
failed password / failed OTP ──▶ record_failure(username)
                                     │ failures in last 15 min ≥ 5 ?
                                     ├── no  → keep counting
                                     └── yes → locked_until = now + 15 min   (HTTP 429)
successful OTP ──────────────────▶ record_success(username) → counters cleared
```

Design decisions:
- **Keyed by the submitted username (lower-cased), not by user ID.** Unknown usernames lock exactly like real ones, so the lockout cannot be used to discover which accounts exist.
- **OTP failures feed the same counter.** Previously an attacker who knew the password could log in again and again to get fresh OTP attempts. Combined with a per-session limit lowered from 5 to **3**, the most OTP guesses possible before lockout is now 5 per 15 minutes. Against a 1-in-10⁶ guess (×3 accepted steps), the success probability is about 1.5 × 10⁻⁵ per lockout period.
- A thread-safe lock and an injectable clock make the logic testable deterministically.

### 4.2 Single-Use TOTP (`AuthService.verify_totp`)

```python
for offset in (-1, 0, +1):
    step = current_step + offset
    if hmac.compare_digest(totp.generate_otp(step), code):
        return db.execute_update(
            "UPDATE users SET last_otp_step = ? WHERE id = ? AND last_otp_step < ?",
            (step, user.id, step)) == 1
```

The check and the update are **one atomic statement**. Two concurrent requests with the same code cannot both succeed, and once a newer code has been used, an older step is rejected too. The constant-time comparison also replaces pyotp's convenience `verify()`.

### 4.3 Security Headers (`routes/security_headers.py`)

Week 7 deliberately removed all inline JavaScript, so the Content-Security-Policy can forbid `unsafe-inline` entirely. A successful HTML injection therefore still cannot run script. Pages that show balances are sent with `Cache-Control: no-store`, so the Back button after logout cannot show a cached dashboard.

### 4.4 Production Key Enforcement (`config.py`)

```python
class ProductionConfig(Config):
    @staticmethod
    def init_app(app):
        missing = [n for n in ('SECRET_KEY', 'ENCRYPTION_KEY') if not os.environ.get(n)]
        if missing:
            raise RuntimeError('Production requires environment variables: ' + ', '.join(missing))
```

Failing at start-up is better than generating random keys silently: random keys would make every TOTP seed and note permanently undecryptable after the first restart.

### 4.5 Security Audit Log

| Event | Example log line |
| :--- | :--- |
| Failed login | `INFO login_failed username='alice' ip=127.0.0.1` |
| Lockout | `WARNING account_locked username='alice' ip=127.0.0.1` |
| Login | `INFO login_success user_id=1 ip=127.0.0.1` |
| Transfer | `INFO transfer_ok tx_id=7 from=1 to=2 amount=40.00` |

Passwords, OTP codes and note contents are never logged, and tests assert this.

### 4.6 `:memory:` Database Fix (`database.py`)

The defect was found in Week 7: SQLite gives **each connection** to `:memory:` its own private database, so tables created in `init_db()` were gone by the next query. The fix maps `:memory:` to `file:wallet-<uuid>?mode=memory&cache=shared`. This is unique per `Database` object, so tests stay isolated, and an anchor connection keeps the database alive.

---

## 5. Testing & Verification

### 5.1 New Suites

| Suite | Tests | Highlights |
| :--- | :---: | :--- |
| `TestSQLInjection` | 5 | 5 classic payloads in login username/password, registration, transfer recipient; schema intact |
| `TestXSS` | 2 | `<script>` / `onerror` payload in a note rendered as `&lt;script&gt;`; reflected form values escaped |
| `TestSecurityHeaders` | 4 | CSP has no `unsafe-inline`/`unsafe-eval`; XFO; nosniff; no-store; HSTS only with secure cookies; `HttpOnly` + `SameSite=Lax` |
| `TestBruteForceProtection` | 5 | Correct password refused when locked (429); case-insensitive; identical for unknown users; reset on success; OTP failures count |
| `TestLoginThrottleUnit` | 2 | Exact lockout expiry; sliding window forgets old failures |
| `TestOTPReplay` | 3 | Same code twice rejected (service + full login); older step rejected after newer |
| `TestErrorDisclosure` | 1 | 500 page hides the exception message and traceback; error still logged server-side |
| `TestAuditLogging` | 2 | Events logged; password and note **not** logged |
| `TestConfigurationHardening` | 3 | Production refuses/accepts keys; `:memory:` regression |
| `TestEndToEndScenario` | 2 | 3 users, 2 deposits, 4 transfers, 1 rejected; **ledger reconciliation** (Σ balances = Σ deposits); **raw DB file scan** finds no plaintext password, seed or note |

### 5.2 Final Regression Run

```text
$ python -m unittest discover tests
...............................................................................................................................
----------------------------------------------------------------------
Ran 127 tests in 17.258s

OK
```

The suite was run four consecutive times, including the multi-threaded tests, with identical results. Full matrix: [`docs/testing.md`](testing.md).

---

## 6. Challenges & Resolutions

| Challenge | Resolution |
| :--- | :--- |
| Account lockout (5) and per-session OTP limit (5) overlapped, so a Week 7 test failed | Lowered the session limit to 3 so each control has a distinct, documented role |
| Lockout message showed "16 minutes" for a 15-minute lock | `int(x) + 1` replaced with `math.ceil(x)` |
| Testing a 500 handler while `TESTING=True` propagates exceptions | `PROPAGATE_EXCEPTIONS=False` for that test + `assertLogs` on the app logger |
| Logging noise in test output | `NullHandler` for the security logger under `TESTING` |

---

## 7. Final Project Status (Weeks 1 — 8)

| Week | Milestone | Status |
| :---: | :--- | :---: |
| 1 | Initiation, SRS, architecture, configuration | ✅ Complete |
| 2 | Relational schema & ACID persistence | ✅ Complete |
| 3 | Fernet encryption & bcrypt | ✅ Complete |
| 4 | Authentication & TOTP 2FA | ✅ Complete |
| 5 | Wallet core, deposits, schema hardening | ✅ Complete |
| 6 | Atomic P2P transfer engine & concurrency control | ✅ Complete |
| 7 | Presentation layer, CSRF, session security | ✅ Complete |
| 8 | Security audit, hardening, system testing, final docs | ✅ Complete |

**All 7 functional and 5 non-functional requirements from the Week 1 SRS are implemented and traced to automated tests.**

---

## 8. Final Deliverables

| Deliverable | Location |
| :--- | :--- |
| Source code (v1.0.0) | repository root |
| Automated test suite (127 tests) | `tests/` |
| Final Project Report | `docs/final_project_report.md` |
| Consolidated Weeks 1–8 Report | `docs/weeks_1_to_8_consolidated_report.md` |
| Security Audit Report | `docs/security_audit.md` |
| Test Plan & Report | `docs/testing.md` |
| User & Deployment Manual | `docs/user_manual.md` |
| Technical specifications | `docs/architecture.md`, `database.md`, `security.md`, `authentication.md`, `transactions.md` |
| Weekly progress reports | `docs/week1_progress_report.md` … `week8_progress_report.md` |

---

**Supervisor Review Notes:**
- *Supervisor Signature:* ___________________________
- *Date:* ___________________________
- *Final Grade / Feedback:*
