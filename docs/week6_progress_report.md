# ACADEMIC PROJECT PROGRESS REPORT — WEEK 6

**Project Title:** E-Wallets and Digital Payments: Analysis and Development of a Secure Digital Wallet System  
**Course / Degree:** Bachelor of Science in Computer Science / Information Technology / Software Engineering  
**Academic Term:** Capstone Project / Final Year Project (8-Week Lifecycle)  
**Reporting Period:** Week 6 — Peer-to-Peer Transfer Engine, ACID Ledger, Concurrency Control & Encrypted Memos  
**Submission Date:** October 26, 2026  
**Student Name:** Utsav Sah  
**Project Supervisor:** [Supervisor / Professor Name]  
**Repository Link:** [https://github.com/utsavsah98463552/secure-digital-wallet-system](https://github.com/utsavsah98463552/secure-digital-wallet-system)

---

## 1. Executive Summary

Week 6 delivered the core financial capability of the system: the **Peer-to-Peer (P2P) Transfer Engine**. It covers FR5 (P2P Transfers), FR6 (Encrypted Transaction Notes) and FR7 (Transaction Audit Log), and is the main verification point for NFR2 (Transactional Atomicity).

The transfer engine is where an error turns directly into lost or created money. This week therefore concentrated on correctness under **failure** (crash halfway through a transfer) and under **concurrency** (two transfers spending the same balance at once). Both were demonstrated with automated tests, including multi-threaded stress tests.

---

## 2. Objectives for Week 6

| # | Objective | Outcome |
| :---: | :--- | :---: |
| 1 | `models/transaction.py` ledger entity | ✅ Achieved |
| 2 | `services/transaction_service.py` with atomic transfer | ✅ Achieved |
| 3 | Rollback verification under simulated failure | ✅ Achieved |
| 4 | Race-condition prevention under concurrent load | ✅ Achieved |
| 5 | Fernet-encrypted memos with authorised decryption | ✅ Achieved |
| 6 | Chronological per-user history and dashboard summary | ✅ Achieved |
| 7 | Automated test suite | ✅ Achieved (21 new tests) |

---

## 3. Design & Implementation

### 3.1 Transfer Pipeline

| Stage | Operation | Failure Response |
| :---: | :--- | :--- |
| Pre-validation | `parse_amount()` (Week 5 rules, max 5,000.00), note ≤ 255 chars, Fernet encryption | `TransferError`, no DB access |
| Lock | `BEGIN IMMEDIATE` (SQLite RESERVED lock) | Waits up to 10 s for competing writers |
| Resolve | Recipient lookup (case-insensitive); self-transfer check | `TransferError` → ROLLBACK |
| Debit | `UPDATE … SET balance = ROUND(balance - ?,2) WHERE user_id=? AND balance >= ?` | `rowcount = 0` → `InsufficientFundsError` → ROLLBACK |
| Credit | `UPDATE … SET balance = ROUND(balance + ?,2) WHERE user_id=?` | `rowcount = 0` → ROLLBACK |
| Record | `INSERT INTO transactions (…,'transfer')` | Any exception → ROLLBACK |
| Commit | `COMMIT` | All three writes become durable together |

### 3.2 Concurrency Analysis: the Double-Spend Race

The classic flaw in wallet prototypes is **check-then-act**:

```
Time   Thread A                     Thread B
t1     SELECT balance → 100
t2                                  SELECT balance → 100
t3     100 ≥ 80 ✓ → debit 80
t4                                  100 ≥ 80 ✓ → debit 80
       Final balance: −60  (money created from nothing)
```

**Our solution uses two independent controls:**
1. **Atomic conditional update.** The balance check is inside the `UPDATE`'s `WHERE` clause, so SQLite evaluates and applies it as a single step.
2. **Pessimistic write locking.** `BEGIN IMMEDIATE` serialises writers at the start of the transaction. The default `BEGIN DEFERRED` only takes the lock at the first write, which leaves room for lock-upgrade deadlocks.

A third, passive control is the Week 5 `CHECK (balance >= 0)` constraint.

### 3.3 New Persistence Primitive: `Database.transaction()`

```python
@contextmanager
def transaction(self):
    conn = sqlite3.connect(self.db_path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
```

### 3.4 Encrypted Memos & Authorised Disclosure (FR6)
- Memos are encrypted **before** the lock is taken, which keeps the critical section short.
- Access control is enforced **in the SQL query** (`WHERE t.id = ? AND (sender_id = ? OR receiver_id = ?)`). A third party gets no row back, not merely a redacted one.
- A tampered or undecryptable token shows `[note unavailable]`. One corrupt row cannot crash the history page.

### 3.5 Ledger Entity (`Transaction`)
Presentation logic that depends on who is viewing lives in the model, not the templates:
- `direction_for(user_id)` → `deposit` / `sent` / `received`
- `counterparty_for(user_id)` → the other party's username
- `signed_amount_for(user_id)` → negative for outgoing transfers

---

## 4. Testing & Verification

New suite: `tests/test_transactions.py` (21 test cases).

| Test Class | Cases | Result |
| :--- | :--- | :---: |
| `TestTransferSuccess` | funds moved, case-insensitive recipient, full-balance transfer, conservation over 5 mixed transfers | ✅ Pass |
| `TestTransferRejections` | insufficient funds, self-transfer, unknown recipient, blank recipient, 6 invalid amounts, oversized note. **Each asserts balances and ledger are unchanged.** | ✅ Pass |
| `TestAtomicity` | **rollback when ledger INSERT crashes** after debit and credit ran; **20-thread overdraft attack**; **bidirectional concurrent transfers** | ✅ Pass |
| `TestEncryptedNotes` | ciphertext at rest (`gAAAAA…` Fernet header), decryption for both parties incl. emoji, **third party denied**, blank note stored as NULL, tampered token handled | ✅ Pass |
| `TestHistory` | direction/order/counterparty/sign, limit, summary totals | ✅ Pass |

### 4.1 Concurrency Stress Result

| Scenario | Expected | Observed (5 repeated runs) |
| :--- | :--- | :--- |
| 20 threads each sending 10.00 from a 100.00 wallet | 10 succeed, 10 `InsufficientFundsError`, final 0.00 / 100.00 | ✅ Identical in all runs |
| Alice→Bob 10 × 1.25 concurrently with Bob→Alice 10 × 2.50 | 112.50 / 87.50 | ✅ Identical in all runs |

### 4.2 Full Regression Run
```text
$ python -m unittest discover tests
......................................................................
----------------------------------------------------------------------
Ran 70 tests in 8.409s

OK
```

---

## 5. Challenges & Resolutions

| Challenge | Resolution |
| :--- | :--- |
| Simulating a crash *between* SQL statements in a test | A proxy connection that passes the debit and credit through and raises on the ledger `INSERT` |
| `database is locked` errors under threaded load | `timeout=10` on connect + `BEGIN IMMEDIATE` to queue writers instead of failing |
| Same-second timestamps produced unstable history order | Secondary sort on `id DESC` |
| Keeping access control out of the presentation layer | Authorisation predicate embedded in every history query |

---

## 6. Cumulative Progress (Weeks 1 — 6)

| Week | Component | Status |
| :---: | :--- | :---: |
| 1 | Initiation, SRS, architecture | ✅ Complete |
| 2 | Persistence layer | ✅ Complete |
| 3 | Cryptography subsystem | ✅ Complete |
| 4 | Authentication & TOTP 2FA | ✅ Complete |
| 5 | Wallet core & deposits | ✅ Complete |
| 6 | P2P transfer engine, concurrency control, encrypted memos, history | ✅ Complete |

All **business logic** for FR1–FR7 is now implemented and tested at the service level.

---

## 7. Plan for Week 7

Week 7 will build the **Presentation Layer**:
- Flask blueprints: `auth_routes.py`, `wallet_routes.py`, `transaction_routes.py`.
- Jinja2 + Bootstrap 5 templates: register, 2FA enrolment (QR code), login, OTP verification, dashboard, deposit, send money, history.
- `login_required` guard, session-fixation-safe login, synchroniser-token CSRF protection.
- Integration tests using the Flask test client.

---

**Supervisor Review Notes:**
- *Supervisor Signature:* ___________________________
- *Date:* ___________________________
- *Feedback / Recommendations:*
