# Security Audit Report — Week 8

**System:** Secure Digital Wallet System v1.0.0  
**Audit Scope:** All source code in the repository (configuration, persistence, services, routes, templates), the running application, and the SQLite database file  
**Methodology:** STRIDE threat modelling, OWASP Top 10 (2021) checklist review, manual code review, automated security tests (`tests/test_security.py`, `tests/test_integration.py`)  
**Audit Date:** November 9, 2026

---

## 1. Assets & Trust Boundaries

| Asset | Location | Sensitivity |
| :--- | :--- | :--- |
| Wallet balances | `wallets.balance` | **Critical** (integrity) |
| Ledger entries | `transactions` | **Critical** (integrity, non-repudiation) |
| Passwords | `users.password_hash` (bcrypt) | High |
| TOTP seeds | `users.otp_secret` (Fernet) | High |
| Transaction notes | `transactions.encrypted_note` (Fernet) | Medium (confidentiality) |
| Fernet key / Flask secret key | Environment variables / `instance/` (dev) | **Critical** |
| Session cookie | Browser | High |

```
 ┌───────────── Untrusted ─────────────┐        ┌──────────────── Trusted ────────────────┐
 │  Browser / attacker-controlled site │ ─HTTP─▶ │ Flask routes ─▶ services ─▶ SQLite file │
 └─────────────────────────────────────┘   ▲    └───────────────────────▲─────────────────┘
                                   Trust boundary 1              Trust boundary 2
                              (all input validated here)   (keys in env, not in DB or code)
```

---

## 2. STRIDE Threat Model

| Category | Threat | Control(s) | Verified By |
| :--- | :--- | :--- | :--- |
| **S**poofing | Password guessing / credential stuffing | bcrypt cost 12, TOTP second factor, **account lockout (5 / 15 min)** | `TestBruteForceProtection` |
| **S**poofing | Stolen / shoulder-surfed OTP reused | **Single-use TOTP steps** (`last_otp_step` compare-and-set) | `TestOTPReplay` |
| **S**poofing | Session fixation | `session.clear()` at login, CSRF token rotation | `test_session_cleared_on_login_prevents_fixation` |
| **T**ampering | Modified ciphertext in DB | Fernet HMAC-SHA256 → `InvalidToken`, handled safely | `test_tampered_note_does_not_crash_history` |
| **T**ampering | SQL injection altering balances | 100 % parameterised queries | `TestSQLInjection` |
| **T**ampering | Cross-site request forgery (forged transfer) | Synchroniser token + `SameSite=Lax` | `test_cross_site_transfer_blocked` |
| **T**ampering | Double-spend race | Conditional debit + `BEGIN IMMEDIATE` + `CHECK (balance >= 0)` | `test_concurrent_transfers_never_overdraw` |
| **R**epudiation | User denies a transfer | Immutable ledger rows + **security audit log** | `TestAuditLogging` |
| **I**nformation disclosure | DB file leaked | bcrypt hashes, encrypted seeds and notes; **raw-file scan** | `test_sensitive_data_never_stored_in_plaintext` |
| **I**nformation disclosure | Username enumeration | Generic errors, dummy-hash timing, identical lockout for unknown users | `test_unknown_usernames_lock_identically` |
| **I**nformation disclosure | Stack traces in responses | Custom 500 page; debug off in production | `test_500_page_hides_internal_details` |
| **I**nformation disclosure | Cached balance pages after logout | `Cache-Control: no-store` | `test_html_response_headers` |
| **I**nformation disclosure | Another user's notes | Authorisation predicate in every history query | `test_third_party_cannot_read_transaction` |
| **D**enial of service | Lockout abused to block a victim | *Accepted risk* (see §5) | — |
| **E**levation of privilege | Using wallet routes after password only | `login_required` checks the post-OTP `user_id` only | `test_password_alone_does_not_grant_access` |
| **E**levation of privilege | XSS stealing a session | Jinja2 autoescape, `HttpOnly` cookie, **strict CSP (no inline script)** | `TestXSS`, `TestSecurityHeaders` |
| **E**levation of privilege | Clickjacking the transfer form | `X-Frame-Options: DENY`, `frame-ancestors 'none'` | `test_html_response_headers` |

---

## 3. OWASP Top 10 (2021) Assessment

| ID | Category | Status | Evidence |
| :--- | :--- | :---: | :--- |
| A01 | Broken Access Control | ✅ Mitigated | `login_required` on all wallet/transaction routes; ownership enforced in SQL; POST-only logout |
| A02 | Cryptographic Failures | ✅ Mitigated | bcrypt (adaptive), Fernet (AES-128-CBC + HMAC-SHA256), HSTS + `Secure` cookies in production, keys outside the DB |
| A03 | Injection | ✅ Mitigated | Parameterised SQL everywhere; allow-list username validation; Jinja2 autoescape |
| A04 | Insecure Design | ✅ Mitigated | Two-step auth state machine, atomic transfers, DB `CHECK` constraints, transfer and deposit limits |
| A05 | Security Misconfiguration | ✅ Mitigated (Week 8) | Security headers, production refuses default keys, generic error pages |
| A06 | Vulnerable & Outdated Components | ⚠️ Partial | Dependencies pinned; CDN assets SRI-pinned. No automated CVE scanning (recommend `pip-audit`) |
| A07 | Identification & Authentication Failures | ✅ Mitigated (Week 8) | MFA, lockout, OTP replay protection, 30-min idle sessions, session fixation defence |
| A08 | Software & Data Integrity Failures | ✅ Mitigated | Subresource Integrity on all CDN scripts and styles; Fernet HMAC on stored ciphertext |
| A09 | Security Logging & Monitoring Failures | ✅ Mitigated (Week 8) | `security` logger → `instance/security.log` (rotating); secrets excluded |
| A10 | Server-Side Request Forgery | N/A | The application makes no outbound requests |

---

## 4. Findings & Remediation

The audit reviewed the Week 7 release candidate (v0.7.0). Findings are rated with a simplified CVSS-style scale.

| ID | Severity | Finding | Remediation (Week 8) | Regression Test |
| :---: | :---: | :--- | :--- | :--- |
| F-01 | **High** | No brute-force protection. Unlimited password attempts were possible, and OTP attempts were limited only per session (the limit reset with each new password login). | `LoginThrottle`: 5 failures (password **or** OTP) in 15 min → 15-min lockout, keyed by username, so unknown names behave identically. Per-session OTP limit reduced from 5 to 3. | `TestBruteForceProtection` (5), `TestLoginThrottleUnit` (2) |
| F-02 | **Medium** | A TOTP code could be replayed within its ~90 s acceptance window. | `users.last_otp_step` column. `verify_totp` accepts a step only via `UPDATE … WHERE last_otp_step < ?` (atomic compare-and-set). | `TestOTPReplay` (3) |
| F-03 | **Medium** | No HTTP security headers (clickjacking, MIME sniffing, no CSP, balance pages cacheable). | `routes/security_headers.py`: CSP without `unsafe-inline`, `X-Frame-Options`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, COOP, `Cache-Control: no-store`, HSTS when secure cookies are on. | `TestSecurityHeaders` (4) |
| F-04 | **Medium** | `ProductionConfig` silently generated random `SECRET_KEY` / `ENCRYPTION_KEY`. A restart would log everyone out and make every encrypted field undecryptable (data loss). | `ProductionConfig.init_app` raises `RuntimeError` unless both environment variables are set. | `TestConfigurationHardening` (2) |
| F-05 | **Low** | No audit trail of authentication or money-movement events. | `security` logger: registration, login success/failure, lockout, OTP failure, deposits, transfers. Passwords and notes are never logged. | `TestAuditLogging` (2) |
| F-06 | **Low** (defect) | `TestingConfig` used `DATABASE_PATH=':memory:'`, but each new SQLite connection gets its own empty in-memory DB, so the schema disappeared after `init_db()`. | `Database` maps `:memory:` to a uniquely named shared-cache URI, kept alive by an anchor connection. | `test_in_memory_database_now_usable` |
| F-07 | Info | `/health` returned raw exception text (`f"error: {e}"`) on failure. | Fixed during the Week 7 factory refactor (returns a generic `"error"` status); confirmed in this audit. | Code review |

**All seven findings were remediated and have regression tests where testable.**

---

## 5. Residual Risks & Accepted Limitations

| Risk | Rationale / Recommendation |
| :--- | :--- |
| Lockout can be abused to block a known username (targeted DoS) | Standard trade-off. Production would add IP-based rate limiting and CAPTCHA, and send unlock links by email |
| Throttle state is in process memory | Correct for a single-process prototype; multi-instance deployments need Redis or DB-backed counters |
| Client-side signed session cookies cannot be revoked server-side before expiry | Acceptable with a 30-min idle lifetime; production would use server-side sessions (e.g. Flask-Session + Redis) |
| Single symmetric key for all notes and seeds; no rotation tooling | Use `cryptography.fernet.MultiFernet` for key rotation and a KMS/HSM for key custody |
| `REAL` monetary column | Mitigated by Decimal + `ROUND(…,2)`; migrating to integer minor units is recommended |
| No email verification or password reset | Out of scope (Week 1 SRS); needed before any real deployment |
| SQLite write concurrency | Serialised writers are correct but limit throughput; PostgreSQL with `SELECT … FOR UPDATE` for scale |
| No automated dependency CVE scanning | Add `pip-audit` / Dependabot to CI |

---

## 6. Manual Verification Checklist

| # | Check | Result |
| :---: | :--- | :---: |
| 1 | `grep` for `execute(f"` / `%` string-formatted SQL. Only `PRAGMA table_info({table})` / `ALTER TABLE` in `_ensure_column`, with **hard-coded** identifiers. | ✅ |
| 2 | `grep` for `\|safe` / `Markup(` in templates. None found. | ✅ |
| 3 | `grep` for inline `<script>` blocks / `on*=` handlers. None found (CSP-compatible). | ✅ |
| 4 | Secrets in git history (`*.key`, `.env`, `*.db`). Excluded by `.gitignore`; none committed. | ✅ |
| 5 | Raw `ewallet.db` inspected for plaintext passwords, seeds or notes. None found. | ✅ |
| 6 | Logout via GET (`<img src=/auth/logout>`). Returns 405. | ✅ |
| 7 | Browser back button after logout shows a cached dashboard. Prevented by `no-store`. | ✅ |
