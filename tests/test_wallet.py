import os
import sqlite3
import tempfile
import unittest
from decimal import Decimal
from unittest import mock

from cryptography.fernet import Fernet

from database import Database
from models.wallet import Wallet, to_money
from services.auth_service import AuthService
from services.encryption_service import EncryptionService
from services.wallet_service import WalletService, WalletError, parse_amount


class WalletTestBase(unittest.TestCase):
    def setUp(self):
        self.fd, self.db_path = tempfile.mkstemp(suffix='.db')
        self.db = Database(self.db_path)
        self.wallets = WalletService(self.db, max_deposit='10000.00')
        self.auth = AuthService(self.db, EncryptionService(Fernet.generate_key()),
                                bcrypt_rounds=4, wallet_service=self.wallets)
        self.user, _ = self.auth.register('alice', 'alice@example.com', 'Passw0rd!')

    def tearDown(self):
        os.close(self.fd)
        if os.path.exists(self.db_path):
            os.remove(self.db_path)


class TestAmountParsing(unittest.TestCase):
    """Strict monetary input validation shared by deposits and transfers."""

    def test_valid_amounts(self):
        self.assertEqual(parse_amount('10', 100), Decimal('10.00'))
        self.assertEqual(parse_amount('0.01', 100), Decimal('0.01'))
        self.assertEqual(parse_amount(' 99.5 ', 100), Decimal('99.50'))
        self.assertEqual(parse_amount(12.25, 100), Decimal('12.25'))

    def test_rejects_invalid_amounts(self):
        for bad in ['', 'abc', '-5', '0', '0.00', '0.001', '1.234', 'NaN', 'Infinity',
                    '1e400', None, '101']:
            with self.assertRaises(WalletError, msg=repr(bad)):
                parse_amount(bad, 100)


class TestWalletProvisioning(WalletTestBase):
    """FR3: every registered user automatically receives a zero-balance wallet."""

    def test_wallet_created_on_registration(self):
        wallet = self.wallets.get_wallet(self.user.id)
        self.assertIsInstance(wallet, Wallet)
        self.assertEqual(wallet.balance, Decimal('0.00'))

    def test_one_wallet_per_user_enforced(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.wallets.create_wallet(self.user.id)

    def test_registration_rolls_back_if_wallet_creation_fails(self):
        """User row must not survive if the wallet insert fails (atomic signup)."""
        with mock.patch.object(self.wallets, 'create_wallet',
                               side_effect=sqlite3.OperationalError('disk I/O error')):
            with self.assertRaises(sqlite3.OperationalError):
                self.auth.register('bob', 'bob@example.com', 'Passw0rd!')
        self.assertIsNone(self.auth.get_user_by_username('bob'))

    def test_missing_wallet_raises(self):
        with self.assertRaises(WalletError):
            self.wallets.get_wallet(9999)


class TestDeposits(WalletTestBase):
    """FR4: simulated fund loading with validation and ledger recording."""

    def test_deposit_increases_balance(self):
        new_balance = self.wallets.deposit(self.user.id, '250.75')
        self.assertEqual(new_balance, Decimal('250.75'))
        self.assertEqual(self.wallets.get_balance(self.user.id), Decimal('250.75'))

    def test_repeated_small_deposits_have_no_float_drift(self):
        for _ in range(10):
            self.wallets.deposit(self.user.id, '0.10')
        self.assertEqual(self.wallets.get_balance(self.user.id), Decimal('1.00'))

    def test_deposit_recorded_in_ledger(self):
        self.wallets.deposit(self.user.id, '40')
        rows = self.db.execute_query(
            'SELECT * FROM transactions WHERE receiver_id = ?', (self.user.id,))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['transaction_type'], 'deposit')
        self.assertEqual(rows[0]['amount'], 40.0)

    def test_invalid_deposit_does_not_change_balance(self):
        for bad in ['-10', '0', 'abc', '10000.01']:
            with self.assertRaises(WalletError):
                self.wallets.deposit(self.user.id, bad)
        self.assertEqual(self.wallets.get_balance(self.user.id), Decimal('0.00'))
        self.assertEqual(len(self.db.execute_query('SELECT * FROM transactions')), 0)

    def test_deposit_to_unknown_wallet(self):
        with self.assertRaises(WalletError):
            self.wallets.deposit(9999, '10')


class TestSchemaConstraints(WalletTestBase):
    """Database-level CHECK constraints act as a last line of defence."""

    def test_negative_balance_blocked_by_database(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute_update('UPDATE wallets SET balance = -1 WHERE user_id = ?',
                                   (self.user.id,))

    def test_non_positive_transaction_amount_blocked(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute_insert(
                'INSERT INTO transactions (sender_id, receiver_id, amount) VALUES (?, ?, 0)',
                (self.user.id, self.user.id))

    def test_money_helper_rounds_to_cents(self):
        self.assertEqual(to_money(0.1 + 0.2), Decimal('0.30'))
        self.assertEqual(Wallet(1, 1, Decimal('1234.5')).formatted_balance, '1,234.50')


class TestSchemaMigration(unittest.TestCase):
    """A Week 2/3 database file is upgraded in place with the transaction_type column."""

    def test_legacy_transactions_table_gains_type_column(self):
        fd, path = tempfile.mkstemp(suffix='.db')
        os.close(fd)
        try:
            conn = sqlite3.connect(path)
            conn.execute('CREATE TABLE transactions (id INTEGER PRIMARY KEY, sender_id INTEGER, '
                         'receiver_id INTEGER, amount REAL, encrypted_note TEXT, timestamp TEXT)')
            conn.execute('INSERT INTO transactions (sender_id, receiver_id, amount) VALUES (1, 2, 5)')
            conn.commit()
            conn.close()

            db = Database(path)
            row = db.execute_query('SELECT transaction_type FROM transactions')[0]
            self.assertEqual(row['transaction_type'], 'transfer')
        finally:
            os.remove(path)


if __name__ == '__main__':
    unittest.main()
