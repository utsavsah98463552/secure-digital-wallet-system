# Authentication & Two-Factor Authentication Specification

## 1. Overview

Authentication in the Secure Digital Wallet System is a **two-factor** process:

| Factor | Category | Mechanism | Implementation |
| :--- | :--- | :--- | :--- |
| Factor 1 | Something you know | Username + password | `bcrypt` (adaptive, salted) |
| Factor 2 | Something you have | 6-digit time-based code | `pyotp` TOTP (RFC 6238) |

Both factors are implemented in `services/auth_service.py` (`AuthService`). The domain entity is `models/user.py` (`User`).

## 2. Registration Flow (FR1)

```
 Client                       AuthService                         Database
   |  username/email/password     |                                   |
   |----------------------------->| 1. validate_username/email/pw     |
   |                              | 2. duplicate check (NOCASE) ----->|
   |                              | 3. bcrypt.hashpw(pw, gensalt(12)) |
   |                              | 4. pyotp.random_base32()  (160b)  |
   |                              | 5. Fernet.encrypt(otp_secret)     |
   |                              | 6. INSERT users (one transaction)->|
   |<---- User + otp_secret ------|   (wallet row added from Week 5)  |
   |  (secret shown ONCE for      |                                   |
   |   authenticator enrolment)   |                                   |
```

### 2.1 Input Validation Rules

| Field | Rule | Reason |
| :--- | :--- | :--- |
| `username` | `^[A-Za-z0-9_]{3,30}$`, unique (case-insensitive) | Blocks injection characters and look-alike accounts (`Alice` vs `alice`) |
| `email` | Basic RFC-style pattern, max 254 chars, stored lower-case, unique | Prevents duplicate accounts with different casing |
| `password` | Min 8 chars, at least one letter and one digit, max 72 bytes | bcrypt silently truncates input beyond 72 bytes; we reject it instead of truncating |

## 3. Password Verification (Factor 1)

```python
user = get_user_by_username(username)
if user is None:
    bcrypt.checkpw(password, DUMMY_HASH)   # equalise response time
    raise AuthenticationError("Invalid username or password.")
if not bcrypt.checkpw(password, user.password_hash):
    raise AuthenticationError("Invalid username or password.")
```

Security properties:
- **Generic error message.** Unknown usernames and wrong passwords give the same message, so attackers cannot enumerate accounts.
- **Timing equalisation.** A bcrypt comparison runs even when the user does not exist, so an unknown username does not return measurably faster.
- **Cost factor.** `BCRYPT_LOG_ROUNDS = 12` in development and production (about 250 ms per hash on commodity hardware). The test configuration uses 4 rounds to keep the suite fast.

## 4. TOTP Verification (Factor 2)

- **Algorithm:** HMAC-SHA1 over the 30-second time-step counter (RFC 6238 / RFC 4226).
- **Seed:** 160-bit random base32 secret produced by `pyotp.random_base32()`.
- **Storage:** The seed is **encrypted with Fernet** before it is written to `users.otp_secret`. A database dump alone does not give an attacker the second factor.
- **Window:** `valid_window = 1` accepts the previous, current and next step (±30 s) to tolerate clock drift.
- **Format check:** Codes must be exactly six digits; anything else is rejected before any cryptographic work.
- **Enrolment:** `get_provisioning_uri()` returns an `otpauth://totp/SecureDigitalWallet:<username>?secret=...&issuer=SecureDigitalWallet` URI. Google Authenticator, Microsoft Authenticator and Authy can all import it.

## 5. Session Lifecycle (configured Week 4, enforced by routes in Week 7)

| Stage | Session keys | Notes |
| :--- | :--- | :--- |
| Anonymous | none | |
| Password verified | `pending_user_id`, `pending_since` | Valid for `PENDING_2FA_TIMEOUT` = 300 s. No access to wallet routes. |
| OTP verified | session cleared, then `user_id` set, `permanent = True` | Clearing first prevents session fixation |
| Idle > 30 min | expired | `PERMANENT_SESSION_LIFETIME = 1800` |
| Logout | `session.clear()` | |

Cookie flags: `HttpOnly`, `SameSite=Lax`, and `Secure` in production.

## 6. Development Key Persistence

Before Week 4 the Fernet key was regenerated on every start. That was harmless until encrypted OTP seeds started being stored: after a restart, no user could log in. `DevelopmentConfig.init_app()` now saves the encryption key and the Flask secret key to the git-ignored `instance/` folder. Production must set `ENCRYPTION_KEY` and `SECRET_KEY` as environment variables.

## 7. Test Coverage (`tests/test_auth.py`)

| Test class | Cases |
| :--- | :--- |
| `TestRegistration` | success path, bcrypt format, encrypted OTP seed, duplicate username (case-insensitive), duplicate email, invalid usernames (incl. SQL payload), invalid emails, weak passwords, credential-free `repr` |
| `TestPasswordAuthentication` | correct login, case-insensitive username, wrong password, unknown user, bcrypt still invoked for unknown user |
| `TestTOTP` | current code, previous step within window, expired code, malformed codes, provisioning URI |
