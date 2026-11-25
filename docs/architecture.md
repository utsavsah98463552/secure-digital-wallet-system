# System Architecture Blueprint

## 1. Overview

The Secure Digital Wallet System follows a **Service Layer Architecture** to ensure clean separation of concerns, testability, and adherence to SOLID design principles.

```
                      +-----------------------------+
                      |   Client / Browser / API    |
                      +--------------+--------------+
                                     |
                                     v
                      +-----------------------------+
                      | Presentation Layer (Routes) |
                      | auth / wallet / transaction |
                      +--------------+--------------+
                                     |
                                     v
                      +-----------------------------+
                      |   Business Services Layer   |
                      | auth / wallet / tx / crypto |
                      +-------+-------------+-------+
                              |             |
             +----------------+             +----------------+
             v                                               v
+------------------------+                      +------------------------+
| Domain Models Layer    |                      |   Persistence Layer    |
| User / Wallet / Tx     |                      | SQLite / ACID Context  |
+------------------------+                      +------------------------+
```

## 2. Layer Responsibilities

### Presentation Layer (`routes/`)
- Parses incoming HTTP requests and validates parameters.
- Invokes appropriate service methods.
- Renders Jinja2 HTML templates or returns JSON responses.
- **Strict Rule:** No direct database queries or raw cryptographic hashing inside routes.

### Service Layer (`services/`)
- Encapsulates domain logic and business validation.
- Orchestrates multi-step operations (e.g., deducting from sender, adding to receiver, encrypting note).
- Guarantees financial invariants (e.g., non-negative balances).

### Domain Models (`models/`)
- Pure data representations:
  - `User`: user identity and authentication credentials.
  - `Wallet`: account balances associated with users.
  - `Transaction`: double-entry records linking sender, receiver, amount, and encrypted memo.

### Persistence Layer (`database.py`)
- Manages connection lifecycle and SQLite transaction contexts.
- Executes parameterized queries to defend against SQL Injection.

## 3. Cryptographic & Security Architecture

1. **Password Hashing**: `bcrypt` with dynamic salting.
2. **At-Rest Field Encryption**: `Fernet` (AES-128-CBC + HMAC-SHA256) for sensitive transaction notes.
3. **Multi-Factor Authentication**: RFC 6238 Time-based One-Time Passwords (`pyotp`).
4. **Session Security**: Enforced `HTTPOnly`, `SameSite=Lax`, and 30-minute idle expiration.

## 4. Implemented Module Map (v1.0.0)

| Layer | Module | Key Classes / Functions | Week |
| :--- | :--- | :--- | :---: |
| Configuration | `config.py` | `DevelopmentConfig`, `TestingConfig`, `ProductionConfig` | 1, 4 |
| Persistence | `database.py` | `Database.get_connection()`, `Database.transaction()` (`BEGIN IMMEDIATE`) | 2, 6 |
| Service | `services/encryption_service.py` | `EncryptionService` (Fernet) | 3 |
| Service | `services/auth_service.py` | `AuthService.register / authenticate / verify_totp` | 4 |
| Service | `services/wallet_service.py` | `WalletService`, `parse_amount()` | 5 |
| Service | `services/transaction_service.py` | `TransactionService.transfer / get_history / get_summary` | 6 |
| Service | `services/login_throttle.py` | `LoginThrottle` (account lockout) | 8 |
| Domain | `models/user.py`, `models/wallet.py`, `models/transaction.py` | `User`, `Wallet`, `Transaction` (frozen dataclasses) | 4–6 |
| Presentation | `routes/guards.py` | CSRF synchroniser token, `login_required`, `g.user` loader | 7 |
| Presentation | `routes/auth_routes.py` | `/auth/register`, `/auth/login`, `/auth/verify-otp`, `/auth/logout` | 7 |
| Presentation | `routes/wallet_routes.py` | `/wallet/`, `/wallet/deposit` | 7 |
| Presentation | `routes/transaction_routes.py` | `/transactions/send`, `/transactions/history` | 7 |
| Presentation | `routes/security_headers.py` | CSP, X-Frame-Options, nosniff, HSTS, `no-store` | 8 |
| Views | `templates/`, `static/` | Jinja2 + Bootstrap 5.3.3 (SRI-pinned) | 7 |

## 5. HTTP Route Map

| Method | Path | Auth | Purpose |
| :--- | :--- | :---: | :--- |
| GET | `/` | – | Redirect to dashboard or login |
| GET | `/api/status`, `/health` | – | Version and subsystem health (JSON) |
| GET/POST | `/auth/register` | – | Create account; renders 2FA enrolment (QR + setup key) once |
| GET/POST | `/auth/login` | – | Factor 1: username + password |
| GET/POST | `/auth/verify-otp` | pending | Factor 2: 6-digit TOTP (5 attempts, 300 s window) |
| POST | `/auth/logout` | ✓ | Clear session (POST + CSRF, so it cannot be triggered by a link) |
| GET | `/wallet/` | ✓ | Dashboard: balance, totals, last 5 transactions |
| GET/POST | `/wallet/deposit` | ✓ | Simulated fund loading |
| GET/POST | `/transactions/send` | ✓ | P2P transfer with optional encrypted note |
| GET | `/transactions/history` | ✓ | Last 100 ledger entries with decrypted notes |

## 6. Request Lifecycle

```
Request
  │
  ├─ before_request: _csrf_protect()      POST/PUT/PATCH/DELETE need a valid token → else 400
  ├─ before_request: _load_current_user() session['user_id'] → g.user
  │
  ├─ @login_required                      g.user is None → redirect /auth/login
  ├─ view function                        parses form → calls ONE service method
  │     └─ service                        validation, business rules, DB transaction
  ├─ render_template                      Jinja2 autoescaping of all {{ }} output
  │
  └─ after_request (Week 8)               security headers (CSP, X-Frame-Options, …)
```
