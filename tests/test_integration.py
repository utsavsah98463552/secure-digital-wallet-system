"""Week 8 end-to-end system test: a full multi-user session through the web layer."""
import unittest
from decimal import Decimal

from tests.helpers import PASSWORD, WebTestCase


class TestEndToEndScenario(WebTestCase):

    def test_multi_user_payment_scenario(self):
        alice, bob, carol = self.client, self.app.test_client(), self.app.test_client()
        secrets_ = {
            'alice': self.register('alice', client=alice),
            'bob': self.register('bob', client=bob),
            'carol': self.register('carol', client=carol),
        }
        for name, client in (('alice', alice), ('bob', bob), ('carol', carol)):
            html = self.login(name, secrets_[name], client=client).get_data(as_text=True)
            self.assertIn(f'Welcome back, {name}', html)

        # 1. Fund loading
        self.post('/wallet/deposit', {'amount': '500.00'}, client=alice)
        self.post('/wallet/deposit', {'amount': '75.50'}, client=bob)

        # 2. Transfers in several directions, with and without notes
        self.post('/transactions/send', {'recipient': 'bob', 'amount': '120.25',
                                         'note': 'Rent share - November'}, client=alice)
        self.post('/transactions/send', {'recipient': 'carol', 'amount': '30'}, client=alice)
        self.post('/transactions/send', {'recipient': 'carol', 'amount': '45.75',
                                         'note': 'Concert tickets'}, client=bob)
        self.post('/transactions/send', {'recipient': 'alice', 'amount': '10.00',
                                         'note': 'Coffee'}, client=carol)

        # 3. A rejected transfer must leave no trace
        html = self.post('/transactions/send', {'recipient': 'alice', 'amount': '999'},
                         client=carol).get_data(as_text=True)
        self.assertIn('Insufficient balance', html)

        # 4. Expected balances
        balance = self.app.wallet_service.get_balance
        expected = {'alice': Decimal('359.75'), 'bob': Decimal('150.00'),
                    'carol': Decimal('65.75')}
        for name, amount in expected.items():
            self.assertEqual(balance(self.user_id(name)), amount, name)

        # 5. Ledger reconciliation: total balances == total deposits (money is conserved)
        deposits = sum(Decimal(str(r['amount'])) for r in self.app.db.execute_query(
            "SELECT amount FROM transactions WHERE transaction_type = 'deposit'"))
        self.assertEqual(sum(expected.values()), deposits)
        self.assertEqual(len(self.app.db.execute_query(
            "SELECT id FROM transactions WHERE transaction_type = 'transfer'")), 4)

        # 6. Each user's history shows only their own, decrypted, notes
        bob_history = bob.get('/transactions/history').get_data(as_text=True)
        self.assertIn('Rent share - November', bob_history)
        self.assertIn('Concert tickets', bob_history)
        self.assertNotIn('Coffee', bob_history)

        carol_dashboard = carol.get('/wallet/').get_data(as_text=True)
        self.assertIn('65.75', carol_dashboard)
        self.assertNotIn('Rent share', carol_dashboard)

        # 7. Logout ends access
        self.post('/auth/logout', client=alice)
        self.assertEqual(alice.get('/wallet/').status_code, 302)

    def test_sensitive_data_never_stored_in_plaintext(self):
        """Inspect the raw SQLite file: no passwords, OTP seeds or notes in clear text."""
        bob = self.app.test_client()
        self.register_and_login('bob', client=bob)
        alice_secret = self.register_and_login('alice')
        self.post('/wallet/deposit', {'amount': '50'})
        self.post('/transactions/send', {'recipient': 'bob', 'amount': '5',
                                         'note': 'TopSecretMemo42'})

        with open(self.db_path, 'rb') as fh:
            raw = fh.read()
        self.assertNotIn(PASSWORD.encode(), raw)
        self.assertNotIn(alice_secret.encode(), raw)
        self.assertNotIn(b'TopSecretMemo42', raw)
        self.assertIn(b'$2b$', raw)          # bcrypt hashes present
        self.assertIn(b'gAAAAA', raw)        # Fernet tokens present


if __name__ == '__main__':
    unittest.main()
