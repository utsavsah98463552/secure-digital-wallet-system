from cryptography.fernet import InvalidToken

from models.transaction import Transaction
from models.wallet import to_money
from services.wallet_service import WalletError, parse_amount


class TransferError(Exception):
    """Raised when a transfer is rejected. Nothing is written when this is raised."""


class InsufficientFundsError(TransferError):
    """Raised when the sender's balance does not cover the transfer amount."""


UNREADABLE_NOTE = '[note unavailable]'

_HISTORY_SQL = '''
    SELECT t.*, s.username AS sender_username, r.username AS receiver_username
    FROM transactions t
    JOIN users s ON s.id = t.sender_id
    JOIN users r ON r.id = t.receiver_id
'''


class TransactionService:
    """Atomic peer-to-peer transfer engine and authorised audit history (FR5-FR7)."""

    def __init__(self, db, encryption_service, max_transfer='5000.00', max_note_length=255):
        self.db = db
        self.encryption_service = encryption_service
        self.max_transfer = max_transfer
        self.max_note_length = max_note_length

    # ------------------------------------------------------------------ transfer
    def transfer(self, sender_id, receiver_username, amount, note=None):
        """Move `amount` from `sender_id` to the user named `receiver_username`.

        All three writes (debit, credit, ledger row) happen inside one
        `BEGIN IMMEDIATE` transaction: either all of them commit or none do.
        """
        try:
            amount = parse_amount(amount, self.max_transfer)
        except WalletError as exc:
            raise TransferError(str(exc))

        note = (note or '').strip()
        if len(note) > self.max_note_length:
            raise TransferError(f'Note cannot exceed {self.max_note_length} characters.')
        # Encrypt before opening the write lock to keep the critical section short.
        encrypted_note = self.encryption_service.encrypt(note) if note else None

        receiver_username = (receiver_username or '').strip()
        if not receiver_username:
            raise TransferError('Recipient username is required.')

        with self.db.transaction() as conn:
            receiver = conn.execute(
                'SELECT id FROM users WHERE username = ? COLLATE NOCASE',
                (receiver_username,)).fetchone()
            if receiver is None:
                raise TransferError('Recipient not found.')
            receiver_id = receiver['id']
            if receiver_id == sender_id:
                raise TransferError('You cannot transfer money to yourself.')

            # Conditional debit: the balance check and the deduction are a single
            # statement, so there is no gap between "check" and "act" to race into.
            debited = conn.execute(
                'UPDATE wallets SET balance = ROUND(balance - ?, 2) '
                'WHERE user_id = ? AND balance >= ?',
                (float(amount), sender_id, float(amount))).rowcount
            if debited != 1:
                exists = conn.execute(
                    'SELECT 1 FROM wallets WHERE user_id = ?', (sender_id,)).fetchone()
                if exists is None:
                    raise TransferError('Sender wallet not found.')
                raise InsufficientFundsError('Insufficient balance for this transfer.')

            credited = conn.execute(
                'UPDATE wallets SET balance = ROUND(balance + ?, 2) WHERE user_id = ?',
                (float(amount), receiver_id)).rowcount
            if credited != 1:
                raise TransferError('Recipient wallet is unavailable.')

            tx_id = conn.execute(
                'INSERT INTO transactions (sender_id, receiver_id, amount, encrypted_note, '
                "transaction_type) VALUES (?, ?, ?, ?, 'transfer')",
                (sender_id, receiver_id, float(amount), encrypted_note)).lastrowid

        return self.get_transaction(tx_id, sender_id)

    # ------------------------------------------------------------------- history
    def _decrypt_note(self, encrypted_note):
        if not encrypted_note:
            return None
        try:
            return self.encryption_service.decrypt(encrypted_note)
        except (InvalidToken, ValueError):
            # Tampered ciphertext or a rotated key: never crash the history page.
            return UNREADABLE_NOTE

    def get_transaction(self, transaction_id, viewer_id):
        """Fetch one transaction, only if `viewer_id` is the sender or receiver."""
        rows = self.db.execute_query(
            _HISTORY_SQL + ' WHERE t.id = ? AND (t.sender_id = ? OR t.receiver_id = ?)',
            (transaction_id, viewer_id, viewer_id))
        if not rows:
            return None
        return Transaction.from_row(rows[0], note=self._decrypt_note(rows[0]['encrypted_note']))

    def get_history(self, user_id, limit=50):
        """Chronological (newest first) ledger entries involving `user_id` (FR7)."""
        limit = max(1, min(int(limit), 500))
        rows = self.db.execute_query(
            _HISTORY_SQL + ' WHERE t.sender_id = ? OR t.receiver_id = ? '
            'ORDER BY t.timestamp DESC, t.id DESC LIMIT ?',
            (user_id, user_id, limit))
        return [Transaction.from_row(r, note=self._decrypt_note(r['encrypted_note']))
                for r in rows]

    def get_summary(self, user_id):
        """Totals for the dashboard: money in, money out, number of transfers."""
        rows = self.db.execute_query(
            '''SELECT
                 COALESCE(SUM(CASE WHEN transaction_type = 'deposit' THEN amount END), 0) AS deposited,
                 COALESCE(SUM(CASE WHEN transaction_type = 'transfer' AND sender_id = ?
                                   THEN amount END), 0) AS sent,
                 COALESCE(SUM(CASE WHEN transaction_type = 'transfer' AND receiver_id = ?
                                   THEN amount END), 0) AS received,
                 COUNT(*) AS count
               FROM transactions WHERE sender_id = ? OR receiver_id = ?''',
            (user_id, user_id, user_id, user_id))
        row = rows[0]
        return {
            'deposited': to_money(row['deposited']),
            'sent': to_money(row['sent']),
            'received': to_money(row['received']),
            'count': row['count'],
        }
