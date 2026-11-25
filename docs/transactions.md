# Transfer Engine & Ledger Specification

## 1. Components

| File | Responsibility |
| :--- | :--- |
| `models/transaction.py` | Immutable `Transaction` entity; computes direction, counterparty and signed amount from a viewer's perspective |
| `services/transaction_service.py` | `transfer()`, `get_transaction()`, `get_history()`, `get_summary()` |
| `database.py` → `Database.transaction()` | `BEGIN IMMEDIATE` write-locked transaction context |

## 2. Transfer Algorithm

```
transfer(sender_id, receiver_username, amount, note)
│
├─ 1. parse_amount(amount, MAX_TRANSFER_AMOUNT)     ── reject before any I/O
├─ 2. validate note length (≤ 255), Fernet-encrypt   ── outside the lock
│
└─ BEGIN IMMEDIATE ─────────────────────────────────── write lock acquired
   ├─ 3. SELECT receiver (COLLATE NOCASE)            → "Recipient not found"
   ├─ 4. receiver_id == sender_id?                   → "cannot transfer to yourself"
   ├─ 5. UPDATE wallets SET balance = ROUND(balance - a, 2)
   │        WHERE user_id = sender AND balance >= a  → rowcount 0 ⇒ InsufficientFunds
   ├─ 6. UPDATE wallets SET balance = ROUND(balance + a, 2)
   │        WHERE user_id = receiver                 → rowcount 0 ⇒ abort
   ├─ 7. INSERT INTO transactions (..., 'transfer')
   └─ COMMIT  (any exception at 3-7 ⇒ ROLLBACK)
```

## 3. Concurrency Model

### 3.1 The check-then-act race

A naive implementation reads the balance, checks it in Python, and then writes:

```python
balance = SELECT balance ...      # Thread A reads 100, Thread B reads 100
if balance >= 80:                 # both pass
    UPDATE ... balance - 80       # both debit → balance = -60
```

### 3.2 Mitigations (two independent layers)

1. **Conditional debit.** `WHERE balance >= ?` puts the check and the deduction in one atomic SQL statement. A concurrent writer cannot get in between them.
2. **`BEGIN IMMEDIATE`.** Takes SQLite's RESERVED lock when the transaction starts. Other writers queue, waiting up to `timeout=10` seconds, rather than interleaving.
3. **Backstop:** `CHECK (balance >= 0)` in the schema (Week 5) makes the database itself reject an overdraft.

### 3.3 Verified properties

| Property | Test |
| :--- | :--- |
| No overdraft under contention | 20 threads × 10.00 against a 100.00 balance → exactly 10 succeed, final balance 0.00 |
| Conservation of money | Concurrent A→B and B→A streams: total of both wallets is unchanged |
| Atomic rollback | Ledger `INSERT` made to fail after debit and credit: both balances restored, no ledger row |

## 4. Encrypted Notes (FR6)

- Notes are trimmed, limited to 255 characters, and encrypted with Fernet **before** the write lock is taken.
- Empty notes are stored as `NULL`.
- Notes are decrypted only in `get_transaction()` / `get_history()`. Both queries filter on `sender_id = viewer OR receiver_id = viewer`, so a third party never receives a row at all.
- If a token fails HMAC verification (tampering, or a key change), the history shows `[note unavailable]` and does not raise an error.

## 5. History & Summary (FR7)

```sql
SELECT t.*, s.username AS sender_username, r.username AS receiver_username
FROM transactions t
JOIN users s ON s.id = t.sender_id
JOIN users r ON r.id = t.receiver_id
WHERE t.sender_id = ? OR t.receiver_id = ?
ORDER BY t.timestamp DESC, t.id DESC
LIMIT ?            -- clamped to 1..500
```

`id DESC` breaks ties between rows written in the same second. The indexes `idx_transactions_sender` and `idx_transactions_receiver` (Week 2) serve both branches of the `OR`.

`get_summary()` returns total deposited, sent and received, and the transaction count, for the dashboard.

## 6. Limits

| Setting | Default |
| :--- | :--- |
| `MAX_TRANSFER_AMOUNT` | 5,000.00 per transfer |
| `MAX_NOTE_LENGTH` | 255 characters |
| Minimum amount | 0.01 |
