# Test Plan & Test Report

**System:** Secure Digital Wallet System v1.0.0  
**Framework:** Python `unittest` (standard library); Flask test client for HTTP tests  
**Final Result:** **127 tests, 0 failures, 0 errors** (17.3 s on a Windows 11 laptop, Python 3.11.9)

---

## 1. Test Strategy

```
                 ▲  fewer, slower, broader
                 │   ┌───────────────────────────┐
     System      │   │ test_integration    (2)   │  multi-user scenario, raw DB inspection
                 │   ├───────────────────────────┤
     Security    │   │ test_security      (27)   │  SQLi, XSS, CSRF, headers, lockout, replay
                 │   ├───────────────────────────┤
     HTTP        │   │ test_routes        (28)   │  Flask test client, real TOTP codes
                 │   ├───────────────────────────┤
     Service /   │   │ auth 19 · wallet 15 ·     │  business rules, rollback, concurrency
     Unit        │   │ transactions 21 · crypto 7│
                 │   │ database 4 · config 4     │
                 │   └───────────────────────────┘
                 ▼  more, faster, narrower
```

**Principles**
- **Isolation:** every test case uses a fresh temporary SQLite file (`tempfile.mkstemp`) or a uniquely named in-memory DB, so tests never share state.
- **Real cryptography:** tests use real bcrypt (cost 4 for speed), real Fernet keys and real TOTP codes generated with `pyotp`. Mocks are used only to inject failures.
- **Every negative test checks state, not just the error:** every rejected deposit or transfer asserts that balances and ledger row counts are unchanged.
- **Determinism:** time-dependent logic (TOTP, lockout) is tested through injectable clocks (`for_time`, `clock=`). Concurrency tests were run repeatedly and passed every time.

## 2. How to Run

```bash
python -m unittest discover tests            # whole suite
python -m unittest discover tests -v         # verbose, one line per test
python -m unittest tests.test_security       # a single module
```

## 3. Results by Module

| Module | Week | Tests | Focus | Result |
| :--- | :---: | :---: | :--- | :---: |
| `test_config.py` | 1 | 4 | Environment configs, cookie flags, keys present | ✅ |
| `test_database.py` | 2 | 4 | Schema creation, parameterised insert/query, UNIQUE, rollback | ✅ |
| `test_encryption.py` | 3 | 7 | Fernet round-trip, None/empty, Unicode/emoji, tamper detection, bcrypt | ✅ |
| `test_auth.py` | 4 | 19 | Registration validation, hashing, encrypted seeds, login, timing, TOTP | ✅ |
| `test_wallet.py` | 5 | 15 | Amount parsing, atomic provisioning, deposits, float drift, CHECK constraints, migration | ✅ |
| `test_transactions.py` | 6 | 21 | Transfers, rejections, crash rollback, 20-thread race, encrypted notes, history | ✅ |
| `test_routes.py` | 7 | 28 | Pages, access control, 2-step login, OTP limits, fixation, wallet/transfer UI, CSRF | ✅ |
| `test_security.py` | 8 | 27 | SQLi, XSS, headers, cookies, lockout, OTP replay, error disclosure, audit log, config | ✅ |
| `test_integration.py` | 8 | 2 | 3-user end-to-end scenario with ledger reconciliation; plaintext scan of DB file | ✅ |
| **Total** | | **127** | | **✅ 100 %** |

### Growth over the project

| Week | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
| :--- | :-: | :-: | :-: | :-: | :-: | :-: | :-: | :-: |
| Cumulative tests | 4 | 8 | 15 | 34 | 49 | 70 | 98 | **127** |

## 4. Requirements Traceability Matrix

| Requirement | Description | Verified by (examples) |
| :--- | :--- | :--- |
| **FR1** | Registration, unique username/email, ≥ 8-char password, 160-bit TOTP seed | `TestRegistration.*`, `test_registration_shows_2fa_enrolment_once` |
| **FR2** | Password + 6-digit TOTP login | `TestPasswordAuthentication.*`, `TestTOTP.*`, `test_full_two_factor_login`, `test_password_alone_does_not_grant_access` |
| **FR3** | Automatic wallet with 0.00 balance | `test_wallet_created_on_registration`, `test_registration_rolls_back_if_wallet_creation_fails` |
| **FR4** | Add funds with positive-amount validation | `TestDeposits.*`, `TestAmountParsing.*`, `test_deposit_via_form` |
| **FR5** | P2P transfer by username; reject insufficient funds / self | `TestTransferSuccess.*`, `TestTransferRejections.*`, `TestTransferPages.*` |
| **FR6** | Fernet-encrypted notes, decrypted only for parties | `TestEncryptedNotes.*`, `test_sensitive_data_never_stored_in_plaintext` |
| **FR7** | Chronological history for sender and receiver | `TestHistory.*`, `test_send_money_and_both_parties_see_history` |
| **NFR1** | No plaintext passwords; keys from environment | `test_password_is_bcrypt_hashed_never_plaintext`, `test_production_refuses_missing_keys` |
| **NFR2** | Atomic transfers with rollback | `test_rollback_when_ledger_write_fails`, `test_concurrent_transfers_never_overdraw`, `test_transaction_rollback_on_error` |
| **NFR3** | 100 % parameterised SQL | `TestSQLInjection.*` + manual grep (security_audit.md §6) |
| **NFR4** | HttpOnly, SameSite=Lax, 30-min sessions | `test_session_cookie_flags`, `test_development_config` |
| **NFR5** | Layered, modular design | Each service unit-tested without Flask; routes tested via the HTTP client only |

## 5. Notable Test Techniques

| Technique | Where | Purpose |
| :--- | :--- | :--- |
| Failure injection with a proxy connection | `test_rollback_when_ledger_write_fails` | Crash **between** the debit/credit and the ledger insert |
| `mock.patch.object(... side_effect=OperationalError)` | `test_registration_rolls_back_if_wallet_creation_fails` | Prove signup is all-or-nothing |
| Multi-threaded stress | `test_concurrent_transfers_never_overdraw` | 20 threads race for one balance; exactly 10 succeed |
| Raw file inspection | `test_sensitive_data_never_stored_in_plaintext` | Read the `.db` bytes and look for secrets |
| Separate test clients per user | `TestTransferPages`, integration test | Independent cookie jars = independent browser sessions |
| Injected clocks | `TestLoginThrottleUnit`, `test_older_step_rejected_after_newer_used` | Deterministic time-based security logic |
| `assertLogs` | `TestAuditLogging` | Events are logged **and** secrets are not |

## 6. Defects Found During Testing

| Week | Defect | Found by | Fix |
| :---: | :--- | :--- | :--- |
| 4 | Dev Fernet key regenerated on restart, making stored OTP seeds unreadable | Design review while writing auth tests | Keys persisted in `instance/` (dev only) |
| 5 | Float drift (`0.1 + 0.2`) in balances | `test_repeated_small_deposits_have_no_float_drift` | Decimal parsing + `ROUND(…,2)` |
| 6 | `database is locked` under threaded load | `test_concurrent_transfers_never_overdraw` | `timeout=10` + `BEGIN IMMEDIATE` |
| 6 | Unstable history order for same-second rows | `test_history_directions_and_order` | Secondary sort on `id DESC` |
| 7 | `:memory:` test DB lost its schema | Writing `test_routes.py` | Week 7 workaround (`config_overrides`); Week 8 root-cause fix |
| 8 | Account lockout and per-session OTP limit overlapped (both 5) | `test_otp_attempts_limited` failed after F-01 | Session limit reduced to 3; both controls now distinct |
