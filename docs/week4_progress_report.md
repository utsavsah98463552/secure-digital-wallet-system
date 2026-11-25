# ACADEMIC PROJECT PROGRESS REPORT — WEEK 4

**Project Title:** E-Wallets and Digital Payments: Analysis and Development of a Secure Digital Wallet System  
**Course / Degree:** Bachelor of Science in Computer Science / Information Technology / Software Engineering  
**Academic Term:** Capstone Project / Final Year Project (8-Week Lifecycle)  
**Reporting Period:** Week 4 — User Authentication, Credential Verification & TOTP Two-Factor Authentication  
**Submission Date:** October 12, 2026  
**Student Name:** Utsav Sah  
**Project Supervisor:** [Supervisor / Professor Name]  
**Repository Link:** [https://github.com/utsavsah98463552/secure-digital-wallet-system](https://github.com/utsavsah98463552/secure-digital-wallet-system)

---

## 1. Executive Summary

Week 4 delivered the **Authentication and Multi-Factor Authentication (MFA) subsystem**, which addresses requirements FR1 (User Registration) and FR2 (Two-Factor Login). Credential compromise is the most common way into financial accounts; phishing and credential stuffing account for most account takeovers in digital payment platforms. A wallet protected only by a password stops being secure once that password is reused or leaked.

This week we implemented a `User` domain entity and an `AuthService` that:
- validates and normalises registration input,
- hashes passwords using adaptive `bcrypt` (cost factor 12),
- generates a 160-bit TOTP seed per user and **encrypts it at rest** with the Week 3 `EncryptionService`,
- verifies passwords with generic error messages and timing equalisation against username enumeration,
- verifies RFC 6238 six-digit codes with a ±1 step clock-drift window.

---

## 2. Objectives for Week 4

| # | Objective | Outcome |
| :---: | :--- | :---: |
| 1 | Implement `models/user.py` domain entity | ✅ Achieved |
| 2 | Implement `services/auth_service.py` (registration + login) | ✅ Achieved |
| 3 | Integrate TOTP generation and verification via `pyotp` | ✅ Achieved |
| 4 | Configure session lifecycle parameters for the 2-step login | ✅ Achieved |
| 5 | Unit-test all authentication paths | ✅ Achieved (19 new tests) |

---

## 3. Design & Implementation

### 3.1 `User` Domain Entity (`models/user.py`)
- Implemented as an immutable (`frozen=True`) Python `dataclass`, so a loaded user record cannot be modified by accident inside a request.
- `password_hash` and `otp_secret` are declared with `field(repr=False)`, so credential material never appears in logs, debug pages or tracebacks.
- `from_row()` converts `sqlite3.Row` results into entities, keeping SQL out of the domain layer.
- `to_public_dict()` gives a credential-free view for templates and JSON.

### 3.2 Registration (`AuthService.register`)

| Step | Action | Security Rationale |
| :---: | :--- | :--- |
| 1 | Trim and normalise (`email.lower()`) | Prevents duplicate accounts that differ only by case |
| 2 | Validate username (`^[A-Za-z0-9_]{3,30}$`) | Strict allow-list; rejects SQL/HTML metacharacters |
| 3 | Validate password (≥ 8 chars, letter + digit, ≤ 72 bytes) | bcrypt truncates input above 72 bytes; we reject it instead |
| 4 | Case-insensitive uniqueness check (`COLLATE NOCASE`) | Stops look-alike impersonation (`Alice` vs `alice`) |
| 5 | `bcrypt.hashpw(pw, gensalt(12))` | Adaptive and salted; resists GPU brute force |
| 6 | `pyotp.random_base32()` → `Fernet.encrypt()` | MFA seed is unreadable even if the DB file leaks |
| 7 | Parameterised `INSERT` inside a transaction context | SQLi immunity + atomicity; `IntegrityError` mapped to a friendly error |

The plaintext TOTP secret is returned **once** so the presentation layer (Week 7) can show it for authenticator enrolment. It is never stored in plaintext.

### 3.3 Two-Step Login

```
[Username + Password] --bcrypt.checkpw--> [pending_user_id in session (300 s)]
                                                   |
                                          [6-digit TOTP code]
                                                   |
                                       pyotp.verify(valid_window=1)
                                                   |
                      session.clear() --> session['user_id'] (30-min idle lifetime)
```

**Username enumeration defences:**
1. Unknown usernames and wrong passwords both raise `AuthenticationError("Invalid username or password.")`.
2. When a username does not exist, `bcrypt.checkpw` still runs against a pre-computed dummy hash. Without this, a request for an unknown user would return about 250 ms faster than a request for a real one, and an attacker could time responses to find valid usernames.

### 3.4 TOTP Specification
- **Seed entropy:** 160 bits (32 base32 characters), as recommended by RFC 4226 §4.
- **Time step:** 30 seconds; **digits:** 6; **HMAC:** SHA-1 (authenticator-app compatible).
- **Tolerance:** `valid_window=1` accepts T-1, T and T+1 (90-second total acceptance) to allow for phone clock drift.
- **Input sanitisation:** Only strings matching `^\d{6}$` reach the cryptographic check.
- **Provisioning URI:** `otpauth://totp/SecureDigitalWallet:<user>?secret=<seed>&issuer=SecureDigitalWallet`.

### 3.5 Configuration Changes (`config.py`)

| Setting | Value | Purpose |
| :--- | :--- | :--- |
| `BCRYPT_LOG_ROUNDS` | 12 (testing: 4) | Hashing cost; reduced in tests for speed |
| `TOTP_ISSUER` | `SecureDigitalWallet` | Label displayed in authenticator apps |
| `TOTP_VALID_WINDOW` | 1 | Clock-drift tolerance |
| `PENDING_2FA_TIMEOUT` | 300 s | Max time between password step and OTP step |

**Issue found and resolved:** encrypted OTP seeds exposed a latent defect from Week 1. `ENCRYPTION_KEY` was regenerated on every development restart, so after a restart every stored seed would fail to decrypt and nobody could log in. `DevelopmentConfig.init_app()` now saves the Fernet key and Flask secret key to the git-ignored `instance/` directory. Production still requires environment variables.

---

## 4. Testing & Verification

New suite: `tests/test_auth.py` (19 test cases).

| Category | Test Cases | Result |
| :--- | :--- | :---: |
| Registration | valid registration, bcrypt `$2b$` format, encrypted OTP seed at rest, duplicate username (case-insensitive), duplicate email, 5 invalid usernames (incl. `x'; DROP TABLE users;--`), 4 invalid emails, 4 weak passwords, credential-free `repr()` | ✅ Pass |
| Password Login | correct credentials, case-insensitive lookup, wrong password, unknown user, bcrypt invoked for unknown user (mocked) | ✅ Pass |
| TOTP | current code, previous step (−30 s), expired code (−120 s), 6 malformed inputs, provisioning URI format | ✅ Pass |

**Full regression run:**
```text
$ python -m unittest discover tests
..................................
----------------------------------------------------------------------
Ran 34 tests in 3.095s

OK
```

**Health endpoint (`GET /health`) now reports the authentication subsystem:**
```json
"authentication": {
  "password_hashing": "bcrypt (cost 12)",
  "second_factor": "TOTP (RFC 6238, 30s step)"
}
```

---

## 5. Challenges & Resolutions

| Challenge | Resolution |
| :--- | :--- |
| bcrypt's 72-byte input limit truncates long passphrases silently | Reject passwords above 72 bytes with an explicit validation message |
| Username enumeration via response timing | Dummy-hash comparison for unknown usernames |
| Volatile dev encryption key would make OTP seeds undecryptable | Key persistence in `instance/` (development only) |
| Slow test suite with cost-12 bcrypt | `TestingConfig.BCRYPT_LOG_ROUNDS = 4` |

---

## 6. Cumulative Progress (Weeks 1 — 4)

| Week | Component | Status |
| :---: | :--- | :---: |
| 1 | Initiation, SRS, architecture, config, Flask factory | ✅ Complete |
| 2 | SQLite schema, ACID context manager, indexes | ✅ Complete |
| 3 | Fernet encryption service, bcrypt analysis | ✅ Complete |
| 4 | `User` model, `AuthService`, TOTP 2FA, session parameters | ✅ Complete |

---

## 7. Plan for Week 5

Week 5 will implement the **Wallet Core & Balance Management** subsystem:
- `models/wallet.py` domain entity.
- `services/wallet_service.py`: automatic wallet provisioning during registration (in the same database transaction as the user row), balance inquiry and simulated fund loading.
- Exact decimal money handling (`decimal.Decimal`) with strict amount validation.
- Schema hardening: `CHECK (balance >= 0)` and a ledger `transaction_type` for deposits.

---

**Supervisor Review Notes:**
- *Supervisor Signature:* ___________________________
- *Date:* ___________________________
- *Feedback / Recommendations:*
