import os
import tempfile
import threading
import unittest
from contextlib import contextmanager
from decimal import Decimal

from cryptography.fernet import Fernet

from database import Database
from services.auth_service import AuthService
from services.encryption_service import EncryptionService
from services.transaction_service import (
    TransactionService, TransferError, InsufficientFundsError, UNREADABLE_NOTE)
from services.wallet_service import WalletService


class TransferTestBase(unittest.TestCase):
    def setUp(self):
        self.fd, self.db_path = tempfile.mkstemp(suffix='.db')
        self.db = Database(self.db_path)
        self.encryption = EncryptionService(Fernet.generate_key())
        self.wallets = WalletService(self.db)
        self.auth = AuthService(self.db, self.encryption, bcrypt_rounds=4,
                                wallet_service=self.wallets)
        self.tx = TransactionService(self.db, self.encryption,
                                     max_transfer='5000.00', max_note_length=255)
        self.alice, _ = self.auth.register('alice', 'alice@example.com', 'Passw0rd!')
        self.bob, _ = self.auth.register('bob', 'bob@example.com', 'Passw0rd!')
        self.wallets.deposit(self.alice.id, '100.00')

    def tearDown(self):
        os.close(self.fd)
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def balances(self):
        return (self.wallets.get_balance(self.alice.id), self.wallets.get_balance(self.bob.id))

    def transfer_count(self):
        return len(self.db.execute_query(
            "SELECT id FROM transactions WHERE transaction_type = 'transfer'"))


class TestTransferSuccess(TransferTestBase):
    """FR5: successful P2P transfers."""

    def test_transfer_moves_funds(self):
        tx = self.tx.transfer(self.alice.id, 'bob', '30.50', 'Lunch')
        self.assertEqual(self.balances(), (Decimal('69.50'), Decimal('30.50')))
        self.assertEqual(tx.amount, Decimal('30.50'))
        self.assertEqual(tx.transaction_type, 'transfer')
        self.assertEqual(tx.receiver_username, 'bob')

    def test_recipient_lookup_case_insensitive(self):
        self.tx.transfer(self.alice.id, '  BOB ', '1')
        self.assertEqual(self.balances()[1], Decimal('1.00'))

    def test_transfer_entire_balance(self):
        self.tx.transfer(self.alice.id, 'bob', '100')
        self.assertEqual(self.balances(), (Decimal('0.00'), Decimal('100.00')))

    def test_money_is_conserved(self):
        for amount in ['10.10', '0.01', '33.33', '20']:
            self.tx.transfer(self.alice.id, 'bob', amount)
        self.tx.transfer(self.bob.id, 'alice', '5.55')
        self.assertEqual(sum(self.balances()), Decimal('100.00'))


class TestTransferRejections(TransferTestBase):
    """FR5 failure paths: every rejected transfer leaves balances and ledger untouched."""

    def assertNothingChanged(self):
        self.assertEqual(self.balances(), (Decimal('100.00'), Decimal('0.00')))
        self.assertEqual(self.transfer_count(), 0)

    def test_insufficient_funds(self):
        with self.assertRaises(InsufficientFundsError):
            self.tx.transfer(self.alice.id, 'bob', '100.01')
        self.assertNothingChanged()

    def test_self_transfer(self):
        with self.assertRaises(TransferError):
            self.tx.transfer(self.alice.id, 'ALICE', '10')
        self.assertNothingChanged()

    def test_unknown_recipient(self):
        with self.assertRaises(TransferError):
            self.tx.transfer(self.alice.id, 'mallory', '10')
        self.assertNothingChanged()

    def test_blank_recipient(self):
        with self.assertRaises(TransferError):
            self.tx.transfer(self.alice.id, '   ', '10')

    def test_invalid_amounts(self):
        for bad in ['-10', '0', 'abc', '1.001', '5000.01', 'NaN']:
            with self.assertRaises(TransferError, msg=bad):
                self.tx.transfer(self.alice.id, 'bob', bad)
        self.assertNothingChanged()

    def test_note_too_long(self):
        with self.assertRaises(TransferError):
            self.tx.transfer(self.alice.id, 'bob', '1', 'x' * 256)
        self.assertNothingChanged()


class _FailingConnection:
    """Proxy connection that fails on the ledger INSERT, after debit and credit ran."""

    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, params=()):
        if sql.strip().upper().startswith('INSERT INTO TRANSACTIONS'):
            raise RuntimeError('Simulated crash while writing ledger entry')
        return self._conn.execute(sql, params)


class TestAtomicity(TransferTestBase):
    """NFR2: a failure at any step rolls back the debit and the credit."""

    def test_rollback_when_ledger_write_fails(self):
        original = self.db.transaction

        @contextmanager
        def failing_transaction():
            with original() as conn:
                yield _FailingConnection(conn)

        self.db.transaction = failing_transaction
        with self.assertRaises(RuntimeError):
            self.tx.transfer(self.alice.id, 'bob', '40')
        self.db.transaction = original

        self.assertEqual(self.balances(), (Decimal('100.00'), Decimal('0.00')))
        self.assertEqual(self.transfer_count(), 0)

    def test_concurrent_transfers_never_overdraw(self):
        """20 threads each try to send 10.00 from a 100.00 wallet: exactly 10 succeed."""
        results = []
        lock = threading.Lock()

        def worker():
            try:
                self.tx.transfer(self.alice.id, 'bob', '10')
                outcome = 'ok'
            except InsufficientFundsError:
                outcome = 'insufficient'
            with lock:
                results.append(outcome)

        threads = [threading.Thread(target=worker) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(results.count('ok'), 10)
        self.assertEqual(results.count('insufficient'), 10)
        self.assertEqual(self.balances(), (Decimal('0.00'), Decimal('100.00')))
        self.assertEqual(self.transfer_count(), 10)

    def test_concurrent_bidirectional_transfers_conserve_money(self):
        self.wallets.deposit(self.bob.id, '100.00')

        def a_to_b():
            for _ in range(10):
                self.tx.transfer(self.alice.id, 'bob', '1.25')

        def b_to_a():
            for _ in range(10):
                self.tx.transfer(self.bob.id, 'alice', '2.50')

        threads = [threading.Thread(target=a_to_b), threading.Thread(target=b_to_a)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(self.balances(), (Decimal('112.50'), Decimal('87.50')))


class TestEncryptedNotes(TransferTestBase):
    """FR6: notes are encrypted at rest and decrypted only for authorised parties."""

    def test_note_encrypted_in_database(self):
        self.tx.transfer(self.alice.id, 'bob', '5', 'Rent share for November')
        stored = self.db.execute_query(
            "SELECT encrypted_note FROM transactions WHERE transaction_type = 'transfer'")[0]
        self.assertNotIn('Rent', stored['encrypted_note'])
        self.assertTrue(stored['encrypted_note'].startswith('gAAAAA'))  # Fernet token header

    def test_note_decrypted_for_both_parties(self):
        tx = self.tx.transfer(self.alice.id, 'bob', '5', 'Momo 🥟')
        self.assertEqual(self.tx.get_transaction(tx.id, self.alice.id).note, 'Momo 🥟')
        self.assertEqual(self.tx.get_transaction(tx.id, self.bob.id).note, 'Momo 🥟')

    def test_third_party_cannot_read_transaction(self):
        carol, _ = self.auth.register('carol', 'carol@example.com', 'Passw0rd!')
        tx = self.tx.transfer(self.alice.id, 'bob', '5', 'private')
        self.assertIsNone(self.tx.get_transaction(tx.id, carol.id))
        self.assertEqual(self.tx.get_history(carol.id), [])

    def test_empty_note_stored_as_null(self):
        tx = self.tx.transfer(self.alice.id, 'bob', '5', '   ')
        self.assertIsNone(tx.encrypted_note)
        self.assertIsNone(tx.note)

    def test_tampered_note_does_not_crash_history(self):
        tx = self.tx.transfer(self.alice.id, 'bob', '5', 'original')
        self.db.execute_update('UPDATE transactions SET encrypted_note = ? WHERE id = ?',
                               ('gAAAAABtampered', tx.id))
        self.assertEqual(self.tx.get_history(self.bob.id)[0].note, UNREADABLE_NOTE)


class TestHistory(TransferTestBase):
    """FR7: chronological audit log from each user's perspective."""

    def test_history_directions_and_order(self):
        self.tx.transfer(self.alice.id, 'bob', '10', 'first')
        self.tx.transfer(self.bob.id, 'alice', '3', 'second')

        alice_history = self.tx.get_history(self.alice.id)
        self.assertEqual([t.direction_for(self.alice.id) for t in alice_history],
                         ['received', 'sent', 'deposit'])
        self.assertEqual(alice_history[0].counterparty_for(self.alice.id), 'bob')
        self.assertEqual(alice_history[1].signed_amount_for(self.alice.id), Decimal('-10.00'))

        bob_history = self.tx.get_history(self.bob.id)
        self.assertEqual([t.direction_for(self.bob.id) for t in bob_history],
                         ['sent', 'received'])

    def test_history_limit(self):
        for _ in range(5):
            self.tx.transfer(self.alice.id, 'bob', '1')
        self.assertEqual(len(self.tx.get_history(self.alice.id, limit=3)), 3)

    def test_summary(self):
        self.tx.transfer(self.alice.id, 'bob', '25')
        self.tx.transfer(self.bob.id, 'alice', '5')
        summary = self.tx.get_summary(self.alice.id)
        self.assertEqual(summary['deposited'], Decimal('100.00'))
        self.assertEqual(summary['sent'], Decimal('25.00'))
        self.assertEqual(summary['received'], Decimal('5.00'))
        self.assertEqual(summary['count'], 3)


if __name__ == '__main__':
    unittest.main()
