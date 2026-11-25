from decimal import Decimal, InvalidOperation

from models.wallet import Wallet, to_money


class WalletError(Exception):
    """Raised for invalid wallet operations (bad amount, missing wallet, limits)."""


MIN_AMOUNT = Decimal('0.01')


def parse_amount(value, maximum):
    """Validate a user-supplied monetary amount and return it as an exact Decimal.

    Rejects: non-numeric input, NaN/Infinity, zero or negative values, more than
    two decimal places, and values above `maximum`.
    """
    if isinstance(value, float):
        value = repr(value)
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        raise WalletError('Amount must be a valid number.')
    if not amount.is_finite():
        raise WalletError('Amount must be a valid number.')
    if amount.as_tuple().exponent < -2:
        raise WalletError('Amount cannot have more than two decimal places.')
    if amount < MIN_AMOUNT:
        raise WalletError('Amount must be greater than zero.')
    maximum = Decimal(str(maximum))
    if amount > maximum:
        raise WalletError(f'Amount cannot exceed {maximum:,.2f}.')
    return amount.quantize(Decimal('0.01'))


class WalletService:
    """Wallet provisioning, balance inquiry and simulated fund loading (FR3, FR4)."""

    def __init__(self, db, max_deposit='10000.00'):
        self.db = db
        self.max_deposit = Decimal(str(max_deposit))

    def create_wallet(self, user_id, conn=None):
        """Provision a zero-balance wallet.

        Pass `conn` to join a caller's transaction (used by registration so the
        user row and wallet row are committed or rolled back together).
        """
        sql = 'INSERT INTO wallets (user_id, balance) VALUES (?, 0.0)'
        if conn is not None:
            return conn.execute(sql, (user_id,)).lastrowid
        return self.db.execute_insert(sql, (user_id,))

    def get_wallet(self, user_id):
        rows = self.db.execute_query('SELECT * FROM wallets WHERE user_id = ?', (user_id,))
        if not rows:
            raise WalletError('Wallet not found.')
        return Wallet.from_row(rows[0])

    def get_balance(self, user_id):
        return self.get_wallet(user_id).balance

    def deposit(self, user_id, amount):
        """Load simulated funds into a wallet. Returns the new balance.

        The balance update and the ledger entry are written in a single atomic
        transaction, so every credit is auditable.
        """
        amount = parse_amount(amount, self.max_deposit)
        with self.db.get_connection() as conn:
            cursor = conn.execute(
                'UPDATE wallets SET balance = ROUND(balance + ?, 2) WHERE user_id = ?',
                (float(amount), user_id))
            if cursor.rowcount != 1:
                raise WalletError('Wallet not found.')
            conn.execute(
                'INSERT INTO transactions (sender_id, receiver_id, amount, encrypted_note, '
                "transaction_type) VALUES (?, ?, ?, NULL, 'deposit')",
                (user_id, user_id, float(amount)))
            row = conn.execute(
                'SELECT balance FROM wallets WHERE user_id = ?', (user_id,)).fetchone()
        return to_money(row['balance'])
