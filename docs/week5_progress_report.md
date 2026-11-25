# ACADEMIC PROJECT PROGRESS REPORT — WEEK 5

**Project Title:** E-Wallets and Digital Payments: Analysis and Development of a Secure Digital Wallet System  
**Course / Degree:** Bachelor of Science in Computer Science / Information Technology / Software Engineering  
**Academic Term:** Capstone Project / Final Year Project (8-Week Lifecycle)  
**Reporting Period:** Week 5 — Wallet Core, Automatic Provisioning, Balance Inquiry & Fund Loading  
**Submission Date:** October 19, 2026  
**Student Name:** Utsav Sah  
**Project Supervisor:** [Supervisor / Professor Name]  
**Repository Link:** [https://github.com/utsavsah98463552/secure-digital-wallet-system](https://github.com/utsavsah98463552/secure-digital-wallet-system)

---

## 1. Executive Summary

Week 5 delivered the **Wallet Core and Balance Management subsystem**, covering FR3 (Wallet Lifecycle) and FR4 (Balance Addition via a mock gateway). A wallet is the financial state of a user, so the work this week concentrated on three properties: **every account has exactly one wallet**, **balances can never go negative**, and **money arithmetic is exact to the cent**.

Main outcomes:
- `Wallet` domain entity with exact `Decimal` balances.
- `WalletService` providing provisioning, balance inquiry and deposits.
- Wallet creation joined to user registration in a **single atomic transaction**.
- A strict, reusable monetary input parser (`parse_amount`).
- Schema hardening: database `CHECK` constraints and a ledger `transaction_type` column, with an in-place migration for older database files.

---

## 2. Objectives for Week 5

| # | Objective | Outcome |
| :---: | :--- | :---: |
| 1 | Implement `models/wallet.py` | ✅ Achieved |
| 2 | Implement `services/wallet_service.py` | ✅ Achieved |
| 3 | Auto-provision a wallet when a user registers | ✅ Achieved (atomic with signup) |
| 4 | Balance inquiry and simulated fund loading | ✅ Achieved |
| 5 | Unit-test wallet logic, validation and constraints | ✅ Achieved (15 new tests) |

---

## 3. Design & Implementation

### 3.1 The Floating-Point Problem in Financial Software

SQLite `REAL` (IEEE-754 binary double) cannot represent most decimal fractions exactly:

$$0.1 + 0.2 = 0.30000000000000004$$

Over thousands of transactions this error builds up into visible ledger discrepancies. Moving the schema to integer cents was considered, but Week 2's schema was already documented and tested, so we chose a **layered precision strategy** instead:

| Layer | Technique |
| :--- | :--- |
| Input | `decimal.Decimal` parsing; more than 2 decimal places is **rejected**, not rounded |
| Storage | All writes use `ROUND(balance ± ?, 2)` inside SQL |
| Output | `to_money()` converts stored values back to `Decimal` and quantises to `0.01` |

Verification: ten deposits of `0.10` produce a balance of exactly `Decimal('1.00')`.

### 3.2 Monetary Input Validation (`parse_amount`)

| Input | Result | Reason |
| :--- | :--- | :--- |
| `"250.75"` | `Decimal('250.75')` | Valid |
| `"-5"`, `"0"`, `"0.00"` | ❌ Rejected | Must be ≥ 0.01 |
| `"1.234"`, `"0.001"` | ❌ Rejected | Sub-cent precision not allowed |
| `"NaN"`, `"Infinity"`, `"1e400"` | ❌ Rejected | Non-finite / out-of-range values |
| `"abc"`, `""`, `None` | ❌ Rejected | Not numeric |
| `"10000.01"` | ❌ Rejected | Above `MAX_DEPOSIT_AMOUNT` |

The parser is shared with the Week 6 transfer engine, so deposits and transfers apply identical rules.

### 3.3 Atomic Wallet Provisioning (FR3)

Before this week, `AuthService.register()` inserted only the user. If wallet creation were a separate later step, a crash between the two writes would leave an **orphan account with no wallet**. Registration now runs both inserts on the same connection:

```python
with self.db.get_connection() as conn:
    cursor = conn.execute("INSERT INTO users ...", (...))
    self.wallet_service.create_wallet(cursor.lastrowid, conn=conn)
# commit both, or roll back both
```

`create_wallet(conn=...)` accepts an existing connection, so services can join a caller's transaction without breaking layer boundaries. A unit test injects a simulated `disk I/O error` into wallet creation and confirms the user row is rolled back.

### 3.4 Fund Loading (FR4)

`WalletService.deposit()` does three things in **one transaction**:
1. `UPDATE wallets SET balance = ROUND(balance + ?, 2) WHERE user_id = ?`, checking `rowcount == 1`.
2. `INSERT INTO transactions (..., transaction_type) VALUES (..., 'deposit')`, so every credit appears in the audit log.
3. Re-reads the committed balance and returns it as `Decimal`.

### 3.5 Schema Hardening (Defence in Depth)

| Constraint | Protects Against |
| :--- | :--- |
| `wallets.balance REAL NOT NULL DEFAULT 0.0 CHECK (balance >= 0)` | Overdraft caused by an application bug or a manual SQL edit |
| `transactions.amount CHECK (amount > 0)` | Zero/negative ledger entries ("reverse transfer" attacks) |
| `transactions.transaction_type CHECK (IN ('deposit','transfer'))` | Unclassified ledger rows |
| `wallets.user_id UNIQUE` (Week 2) | Multiple wallets per user |

**Migration:** `Database._ensure_column()` inspects `PRAGMA table_info` and runs `ALTER TABLE ... ADD COLUMN` when an older database lacks `transaction_type`. Existing rows default to `'transfer'`.

### 3.6 Configuration

| Setting | Value |
| :--- | :--- |
| `MAX_DEPOSIT_AMOUNT` | `10000.00` per operation |

---

## 4. Testing & Verification

New suite: `tests/test_wallet.py` (15 test cases).

| Test Class | Coverage | Result |
| :--- | :--- | :---: |
| `TestAmountParsing` | 4 valid formats; 12 invalid inputs (negative, zero, sub-cent, NaN, Infinity, overflow, text, None, over limit) | ✅ Pass |
| `TestWalletProvisioning` | wallet auto-created at 0.00, `UNIQUE` one-wallet rule, **signup rollback when wallet insert fails**, missing wallet error | ✅ Pass |
| `TestDeposits` | balance increase, no float drift over 10 × 0.10, ledger entry recorded as `deposit`, invalid deposits leave balance and ledger untouched, unknown wallet | ✅ Pass |
| `TestSchemaConstraints` | DB rejects negative balance, DB rejects zero amount, `to_money` rounding and formatting | ✅ Pass |
| `TestSchemaMigration` | legacy `transactions` table upgraded in place | ✅ Pass |

**Full regression run:**
```text
$ python -m unittest discover tests
.................................................
----------------------------------------------------------------------
Ran 49 tests in 4.705s

OK
```

---

## 5. Challenges & Resolutions

| Challenge | Resolution |
| :--- | :--- |
| IEEE-754 rounding drift in `REAL` balances | Decimal input, `ROUND(…, 2)` on write, Decimal quantisation on read |
| Orphan users if wallet creation failed | Single-transaction signup via shared connection |
| Existing dev databases lacked new column | Idempotent `_ensure_column` migration |
| `CHECK` constraints cannot be added to existing SQLite tables with `ALTER` | Applied to newly created DBs. Documented: delete dev `ewallet.db` to adopt them. |

---

## 6. Cumulative Progress (Weeks 1 — 5)

| Week | Component | Status |
| :---: | :--- | :---: |
| 1 | Initiation, SRS, architecture, config | ✅ Complete |
| 2 | SQLite schema, ACID context manager | ✅ Complete |
| 3 | Fernet encryption, bcrypt | ✅ Complete |
| 4 | Authentication & TOTP 2FA | ✅ Complete |
| 5 | Wallet core, provisioning, deposits, schema hardening | ✅ Complete |

---

## 7. Plan for Week 6

Week 6 will implement the **Peer-to-Peer Transfer Engine** (FR5, FR6, FR7):
- `models/transaction.py` and `services/transaction_service.py`.
- Atomic debit/credit/ledger write under a `BEGIN IMMEDIATE` write lock.
- Conditional debit (`WHERE balance >= ?`) to close the check-then-act race condition.
- Fernet-encrypted transfer notes and an authorised, decrypted history view.
- Concurrency stress tests verifying conservation of money.

---

**Supervisor Review Notes:**
- *Supervisor Signature:* ___________________________
- *Date:* ___________________________
- *Feedback / Recommendations:*
