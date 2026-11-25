# ACADEMIC PROJECT PROGRESS REPORT — WEEK 7

**Project Title:** E-Wallets and Digital Payments: Analysis and Development of a Secure Digital Wallet System  
**Course / Degree:** Bachelor of Science in Computer Science / Information Technology / Software Engineering  
**Academic Term:** Capstone Project / Final Year Project (8-Week Lifecycle)  
**Reporting Period:** Week 7 — Presentation Layer, Flask Blueprints, Bootstrap 5 Interface & Web Security Controls  
**Submission Date:** November 2, 2026  
**Student Name:** Utsav Sah  
**Project Supervisor:** [Supervisor / Professor Name]  
**Repository Link:** [https://github.com/utsavsah98463552/secure-digital-wallet-system](https://github.com/utsavsah98463552/secure-digital-wallet-system)

---

## 1. Executive Summary

By the end of Week 6, all business logic (FR1–FR7) existed as tested service-layer code but could not be used through a browser. Week 7 delivered the **Presentation Layer**: three Flask blueprints, ten Jinja2 templates styled with Bootstrap 5, and the web-specific security controls that a browser-facing financial application needs:
- a **two-step login flow** that grants nothing until both factors are verified,
- **synchroniser-token CSRF protection** on every state-changing request,
- **session-fixation defence** (session cleared and CSRF token rotated at privilege change),
- a **QR-code enrolment page** for authenticator apps,
- custom error pages that never expose stack traces.

The architectural rule from Week 1, *no database queries or cryptography inside routes*, was followed throughout. Every view function parses the form, calls one service method and renders the result.

---

## 2. Objectives for Week 7

| # | Objective | Outcome |
| :---: | :--- | :---: |
| 1 | Flask blueprints for auth, wallet and transactions | ✅ Achieved |
| 2 | Bootstrap 5 templates: register, 2FA setup, login, OTP, dashboard, deposit, send, history, errors | ✅ Achieved |
| 3 | Access control (`login_required`) and the two-step login state machine | ✅ Achieved |
| 4 | CSRF protection for all forms | ✅ Achieved |
| 5 | Flash-message feedback and form-value preservation on errors | ✅ Achieved |
| 6 | HTTP-level integration tests | ✅ Achieved (28 new tests) |

---

## 3. Design & Implementation

### 3.1 Blueprint Structure

| Blueprint | Prefix | Routes |
| :--- | :--- | :--- |
| `auth_bp` | `/auth` | `register`, `login`, `verify-otp`, `logout` |
| `wallet_bp` | `/wallet` | `/` (dashboard), `deposit` |
| `transactions_bp` | `/transactions` | `send`, `history` |

The application factory now calls `register_routes(app)`, which installs the request guards and registers the blueprints. The old JSON root endpoint moved to `/api/status`, and `/` now redirects to the dashboard or the login page.

### 3.2 Two-Step Login State Machine

```
        ┌──────────────┐  valid password   ┌────────────────────┐  valid TOTP   ┌───────────────┐
        │  ANONYMOUS   │ ────────────────▶ │  PENDING_2FA       │ ────────────▶ │ AUTHENTICATED │
        │              │                   │  pending_user_id   │               │ user_id       │
        └──────────────┘                   │  pending_since     │               │ permanent=1   │
               ▲                           │  pending_attempts  │               └───────┬───────┘
               │   5 wrong codes / >300 s  └─────────┬──────────┘                       │
               └─────────────────────────────────────┘          POST /auth/logout       │
               ▲                                                 or 30 min idle          │
               └─────────────────────────────────────────────────────────────────────────┘
```

Key decisions:
- `login_required` checks `session['user_id']`, which is **only** set after TOTP succeeds. `pending_user_id` alone gives no access. A test confirms that a correct password without the OTP still redirects to login.
- `session.clear()` runs at **both** transitions. Any data an attacker planted in the session before login is discarded (session-fixation defence), and the CSRF token is rotated.
- The OTP step allows **5 attempts** and **300 seconds**. After that the user must enter the password again, which stops a 6-digit code from being brute-forced against a single password success.

### 3.3 CSRF Protection (Synchroniser Token Pattern)

| Property | Implementation |
| :--- | :--- |
| Token generation | `secrets.token_urlsafe(32)` (256 bits), stored in the signed session |
| Token delivery | `{{ csrf_token() }}` hidden field in every form (Jinja global) |
| Validation | Global `before_request` for POST/PUT/PATCH/DELETE; form field or `X-CSRF-Token` header |
| Comparison | `hmac.compare_digest` (constant-time) |
| Rotation | New token after successful login |
| Failure | HTTP 400 with a friendly error page |

Logout is **POST-only**. A GET-based logout could be triggered by any `<img src="/auth/logout">` on another site.

This defence works alongside `SameSite=Lax` cookies (Week 1). SameSite is a browser feature that older browsers may not enforce; the token is enforced on the server in every case.

### 3.4 Output Encoding (XSS Defence)

All dynamic values (usernames, decrypted notes, error messages) are rendered with Jinja2 `{{ }}`, which **auto-escapes** HTML in `.html` templates. No `|safe` filter appears anywhere in the codebase. The QR-code script is in `static/js/app.js` and reads the URI from a `data-` attribute, so **no inline JavaScript** exists. This allows Week 8 to apply a strict Content-Security-Policy.

### 3.5 Third-Party Assets & Supply-Chain Integrity

| Asset | Version | Source | Integrity |
| :--- | :--- | :--- | :--- |
| Bootstrap CSS | 5.3.3 | jsDelivr | `sha384-QWTKZyjp…` (SRI) |
| Bootstrap JS bundle | 5.3.3 | jsDelivr | `sha384-YvpcrYf0…` (SRI) |
| qrcodejs | 1.0.0 | cdnjs | `sha384-3zSEDfvl…` (SRI) |

Subresource Integrity hashes were computed locally from the downloaded files. If a CDN served modified code, the browser would refuse to run it.

### 3.6 User Interface

| Page | Highlights |
| :--- | :--- |
| Register | Client-side `pattern`/`minlength` hints mirror server rules (the server remains authoritative) |
| 2FA Setup | QR code + copyable setup key, "shown only once" warning, step-by-step instructions |
| Login / Verify | "Step 1 of 2" / "Step 2 of 2" labels, `autocomplete="one-time-code"` and numeric keypad on mobile |
| Dashboard | Gradient balance card, deposited/received/sent totals, security status, last 5 transactions |
| Send Money | Shows available balance, note marked as encrypted, values kept after a validation error |
| History | Colour-coded Deposit / Received / Sent badges, signed amounts, decrypted notes |
| Errors | Shared template for 400/404/405/500; no internal details |

### 3.7 Testability Improvement
`create_app(config_name, config_overrides=None)` now accepts overrides. Each HTTP test runs against its own temporary SQLite file. `tests/helpers.py` provides a `WebTestCase` with `register()`, `login()` (generating real TOTP codes with `pyotp`) and CSRF-aware `post()` helpers.

---

## 4. Testing & Verification

New suite: `tests/test_routes.py` (28 integration tests using the Flask test client).

| Test Class | Coverage | Result |
| :--- | :--- | :---: |
| `TestPublicPages` | root redirect, login/register render with CSRF field, `/api/status` + `/health`, custom 404 | ✅ Pass |
| `TestAccessControl` | 4 protected URLs redirect when anonymous, **password-only session denied**, OTP page needs the password step first | ✅ Pass |
| `TestRegistrationAndLogin` | enrolment page shows otpauth URI, secret not kept in session, password mismatch, input preserved, **full 2FA login**, generic wrong-password message, wrong OTP, **5-attempt OTP lockout**, **300 s pending expiry**, **session-fixation defence**, POST-only logout | ✅ Pass |
| `TestWalletPages` | deposit via form, invalid deposit message, dashboard formatting `1,234.50` | ✅ Pass |
| `TestTransferPages` | transfer and **both parties see decrypted note**, insufficient funds, unknown recipient, form values preserved | ✅ Pass |
| `TestCSRF` | missing token → 400, forged token → 400, **cross-site transfer with valid session blocked and balance unchanged**, token rotation on login | ✅ Pass |

**Full regression run:**
```text
$ python -m unittest discover tests
..................................................................................................
----------------------------------------------------------------------
Ran 98 tests in 12.370s

OK
```

---

## 5. Challenges & Resolutions

| Challenge | Resolution |
| :--- | :--- |
| `TestingConfig` uses `:memory:`, and each SQLite connection opens a different empty database | `config_overrides` lets tests use a temp file. The root cause is logged for the Week 8 audit. |
| Testing a TOTP-protected login automatically | Tests read the setup key from the enrolment page and generate live codes with `pyotp` |
| Rendering a QR code without inline JavaScript (needed for CSP) | Data attribute + external `static/js/app.js` |
| Two users in one test | A separate `test_client()` per user, each with its own cookie jar |

---

## 6. Cumulative Progress (Weeks 1 — 7)

| Week | Component | Status |
| :---: | :--- | :---: |
| 1 | Initiation, SRS, architecture | ✅ Complete |
| 2 | Persistence layer | ✅ Complete |
| 3 | Cryptography subsystem | ✅ Complete |
| 4 | Authentication & TOTP 2FA | ✅ Complete |
| 5 | Wallet core & deposits | ✅ Complete |
| 6 | P2P transfer engine | ✅ Complete |
| 7 | Presentation layer, CSRF, session security, UI | ✅ Complete |

The system is now **functionally complete** and usable end to end in a browser: `python app.py` → http://127.0.0.1:5000.

---

## 7. Plan for Week 8

Week 8 is the final phase: **System Testing, Security Audit & Final Documentation**.
- STRIDE threat model and OWASP Top 10 (2021) audit of the finished system.
- Fix the findings: brute-force lockout, TOTP replay protection, HTTP security headers / CSP, the `:memory:` test configuration defect.
- Dedicated security test suite (SQLi, XSS, CSRF, enumeration, replay, headers) and an end-to-end integration scenario.
- Final documents: test report, security audit report, user manual, final project report and a consolidated Weeks 1–8 report.

---

**Supervisor Review Notes:**
- *Supervisor Signature:* ___________________________
- *Date:* ___________________________
- *Feedback / Recommendations:*
