import time
import unittest
from decimal import Decimal

import pyotp

from tests.helpers import PASSWORD, WebTestCase


class TestPublicPages(WebTestCase):

    def test_root_redirects_anonymous_user_to_login(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/auth/login', response.headers['Location'])

    def test_login_and_register_pages_render(self):
        for url in ('/auth/login', '/auth/register'):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertIn('name="csrf_token"', response.get_data(as_text=True))

    def test_status_and_health_endpoints(self):
        self.assertEqual(self.client.get('/api/status').json['version'], '1.0.0')
        self.assertEqual(self.client.get('/health').json['database'], 'connected')

    def test_custom_404_page(self):
        response = self.client.get('/does-not-exist')
        self.assertEqual(response.status_code, 404)
        self.assertIn('Page Not Found', response.get_data(as_text=True))


class TestAccessControl(WebTestCase):

    def test_protected_pages_require_login(self):
        for url in ('/wallet/', '/wallet/deposit', '/transactions/send', '/transactions/history'):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn('/auth/login', response.headers['Location'])

    def test_password_alone_does_not_grant_access(self):
        self.register('alice')
        self.post('/auth/login', {'username': 'alice', 'password': PASSWORD})
        response = self.client.get('/wallet/')
        self.assertEqual(response.status_code, 302)

    def test_verify_otp_without_password_step_redirects(self):
        response = self.client.get('/auth/verify-otp')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/auth/login', response.headers['Location'])


class TestRegistrationAndLogin(WebTestCase):

    def test_registration_shows_2fa_enrolment_once(self):
        response = self.post('/auth/register', {
            'username': 'alice', 'email': 'alice@example.com',
            'password': PASSWORD, 'confirm_password': PASSWORD})
        html = response.get_data(as_text=True)
        self.assertIn('otpauth://totp/', html)
        self.assertIn('shown only once', html)
        with self.client.session_transaction() as sess:
            self.assertNotIn('otp_secret', sess)

    def test_registration_password_mismatch(self):
        response = self.post('/auth/register', {
            'username': 'alice', 'email': 'alice@example.com',
            'password': PASSWORD, 'confirm_password': 'Different1'})
        self.assertIn('Passwords do not match', response.get_data(as_text=True))
        self.assertIsNone(self.app.auth_service.get_user_by_username('alice'))

    def test_registration_validation_error_preserves_input(self):
        response = self.post('/auth/register', {
            'username': 'alice', 'email': 'not-an-email',
            'password': PASSWORD, 'confirm_password': PASSWORD})
        html = response.get_data(as_text=True)
        self.assertIn('valid email', html)
        self.assertIn('value="alice"', html)

    def test_full_two_factor_login(self):
        secret = self.register('alice')
        response = self.login('alice', secret)
        html = response.get_data(as_text=True)
        self.assertIn('Welcome back, alice', html)
        self.assertIn('Available balance', html)

    def test_wrong_password_generic_message(self):
        self.register('alice')
        response = self.post('/auth/login', {'username': 'alice', 'password': 'Wrong1234'})
        self.assertIn('Invalid username or password', response.get_data(as_text=True))

    def test_wrong_otp_rejected(self):
        secret = self.register('alice')
        self.post('/auth/login', {'username': 'alice', 'password': PASSWORD})
        wrong = '000000' if pyotp.TOTP(secret).now() != '000000' else '111111'
        response = self.post('/auth/verify-otp', {'otp_code': wrong})
        self.assertIn('Invalid or expired verification code', response.get_data(as_text=True))
        self.assertEqual(self.client.get('/wallet/').status_code, 302)

    def test_otp_attempts_limited(self):
        self.register('alice')
        self.post('/auth/login', {'username': 'alice', 'password': PASSWORD})
        for _ in range(3):
            response = self.post('/auth/verify-otp', {'otp_code': 'abcdef'})
        self.assertIn('Too many incorrect codes', response.get_data(as_text=True))
        with self.client.session_transaction() as sess:
            self.assertNotIn('pending_user_id', sess)

    def test_pending_2fa_expires(self):
        secret = self.register('alice')
        self.post('/auth/login', {'username': 'alice', 'password': PASSWORD})
        with self.client.session_transaction() as sess:
            sess['pending_since'] = time.time() - 301
        response = self.post('/auth/verify-otp', {'otp_code': pyotp.TOTP(secret).now()})
        self.assertIn('verification window expired', response.get_data(as_text=True))

    def test_session_cleared_on_login_prevents_fixation(self):
        secret = self.register('alice')
        with self.client.session_transaction() as sess:
            sess['attacker_planted'] = 'value'
        self.login('alice', secret)
        with self.client.session_transaction() as sess:
            self.assertNotIn('attacker_planted', sess)
            self.assertIn('user_id', sess)

    def test_logout_requires_post_and_clears_session(self):
        self.register_and_login('alice')
        self.assertEqual(self.client.get('/auth/logout').status_code, 405)
        self.post('/auth/logout')
        self.assertEqual(self.client.get('/wallet/').status_code, 302)


class TestWalletPages(WebTestCase):

    def setUp(self):
        super().setUp()
        self.register_and_login('alice')
        self.alice_id = self.user_id('alice')

    def test_deposit_via_form(self):
        response = self.post('/wallet/deposit', {'amount': '150.25'})
        self.assertIn('Deposit successful', response.get_data(as_text=True))
        self.assertEqual(self.app.wallet_service.get_balance(self.alice_id), Decimal('150.25'))

    def test_invalid_deposit_shows_error(self):
        response = self.post('/wallet/deposit', {'amount': '-5'})
        self.assertIn('greater than zero', response.get_data(as_text=True))
        self.assertEqual(self.app.wallet_service.get_balance(self.alice_id), Decimal('0.00'))

    def test_dashboard_shows_balance(self):
        self.post('/wallet/deposit', {'amount': '1234.5'})
        html = self.client.get('/wallet/').get_data(as_text=True)
        self.assertIn('1,234.50', html)


class TestTransferPages(WebTestCase):

    def setUp(self):
        super().setUp()
        self.bob_client = self.app.test_client()
        self.register_and_login('bob', client=self.bob_client)
        self.register_and_login('alice')
        self.post('/wallet/deposit', {'amount': '100'})

    def test_send_money_and_both_parties_see_history(self):
        response = self.post('/transactions/send',
                             {'recipient': 'bob', 'amount': '40', 'note': 'Concert tickets'})
        html = response.get_data(as_text=True)
        self.assertIn('Sent 40.00 to bob', html)
        self.assertIn('Concert tickets', html)

        bob_html = self.bob_client.get('/transactions/history').get_data(as_text=True)
        self.assertIn('Concert tickets', bob_html)
        self.assertIn('alice', bob_html)
        self.assertIn('Received', bob_html)

    def test_insufficient_funds_message(self):
        response = self.post('/transactions/send', {'recipient': 'bob', 'amount': '500'})
        self.assertIn('Insufficient balance', response.get_data(as_text=True))

    def test_unknown_recipient_message(self):
        response = self.post('/transactions/send', {'recipient': 'ghost', 'amount': '5'})
        self.assertIn('Recipient not found', response.get_data(as_text=True))

    def test_form_values_preserved_after_error(self):
        response = self.post('/transactions/send',
                             {'recipient': 'ghost', 'amount': '5', 'note': 'keep me'})
        html = response.get_data(as_text=True)
        self.assertIn('value="ghost"', html)
        self.assertIn('keep me', html)


class TestCSRF(WebTestCase):

    def test_post_without_token_rejected(self):
        response = self.client.post('/auth/login',
                                    data={'username': 'a', 'password': 'b'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('CSRF', response.get_data(as_text=True))

    def test_post_with_wrong_token_rejected(self):
        self.client.get('/auth/login')
        response = self.client.post('/auth/login', data={
            'username': 'a', 'password': 'b', 'csrf_token': 'forged-token'})
        self.assertEqual(response.status_code, 400)

    def test_cross_site_transfer_blocked(self):
        """A forged form from another site cannot move money, even with a valid session."""
        self.register_and_login('bob', client=self.app.test_client())
        self.register_and_login('alice')
        self.post('/wallet/deposit', {'amount': '50'})
        response = self.client.post('/transactions/send',
                                    data={'recipient': 'bob', 'amount': '50'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.app.wallet_service.get_balance(self.user_id('alice')),
                         Decimal('50.00'))

    def test_token_rotated_after_login(self):
        secret = self.register('alice')
        before = self.csrf()
        self.login('alice', secret)
        self.assertNotEqual(before, self.csrf())


if __name__ == '__main__':
    unittest.main()
