"""Week 8 security verification suite (maps to docs/security_audit.md findings)."""
import os
import unittest
from decimal import Decimal
from unittest import mock

import pyotp

from app import create_app
from config import ProductionConfig
from services.login_throttle import LoginThrottle
from tests.helpers import PASSWORD, WebTestCase

SQLI_PAYLOADS = ["' OR '1'='1", "admin'--", "'; DROP TABLE users;--",
                 '" OR ""="', "1; DELETE FROM wallets"]


class TestSQLInjection(WebTestCase):
    """OWASP A03: every query is parameterised, so payloads are treated as data."""

    def test_login_username_payloads(self):
        self.register('alice')
        for payload in SQLI_PAYLOADS:
            html = self.post('/auth/login', {'username': payload,
                                             'password': 'x'}).get_data(as_text=True)
            self.assertIn('Invalid username or password', html, payload)
            with self.client.session_transaction() as sess:
                self.assertNotIn('pending_user_id', sess)

    def test_login_password_payloads(self):
        self.register('alice')
        for payload in SQLI_PAYLOADS[:3]:
            html = self.post('/auth/login', {'username': 'alice',
                                             'password': payload}).get_data(as_text=True)
            self.assertIn('Invalid username or password', html, payload)

    def test_registration_payloads_rejected(self):
        for payload in SQLI_PAYLOADS:
            html = self.post('/auth/register', {
                'username': payload, 'email': 'x@example.com',
                'password': PASSWORD, 'confirm_password': PASSWORD}).get_data(as_text=True)
            self.assertIn('Username must be 3-30 characters', html)

    def test_transfer_recipient_payloads(self):
        self.register_and_login('bob', client=self.app.test_client())
        self.register_and_login('alice')
        self.post('/wallet/deposit', {'amount': '100'})
        for payload in ["bob' OR '1'='1", "bob'--", "bob'; UPDATE wallets SET balance=1e9;--"]:
            html = self.post('/transactions/send',
                             {'recipient': payload, 'amount': '10'}).get_data(as_text=True)
            self.assertIn('Recipient not found', html, payload)
        self.assertEqual(self.app.wallet_service.get_balance(self.user_id('alice')),
                         Decimal('100.00'))
        self.assertEqual(self.app.wallet_service.get_balance(self.user_id('bob')),
                         Decimal('0.00'))

    def test_schema_intact_after_attacks(self):
        self.test_login_username_payloads()
        tables = {r['name'] for r in self.app.db.execute_query(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({'users', 'wallets', 'transactions'} <= tables)


class TestXSS(WebTestCase):
    """OWASP A03: Jinja2 autoescaping neutralises script injection."""

    def test_transaction_note_is_escaped(self):
        bob = self.app.test_client()
        self.register_and_login('bob', client=bob)
        self.register_and_login('alice')
        self.post('/wallet/deposit', {'amount': '10'})
        payload = '<script>alert("pwned")</script><img src=x onerror=alert(1)>'
        self.post('/transactions/send', {'recipient': 'bob', 'amount': '1', 'note': payload})
        html = bob.get('/transactions/history').get_data(as_text=True)
        self.assertNotIn('<script>alert', html)
        self.assertNotIn('<img src=x', html)
        self.assertIn('&lt;script&gt;', html)

    def test_reflected_form_values_are_escaped(self):
        payload = '"><script>alert(1)</script>'
        html = self.post('/auth/register', {
            'username': 'alice', 'email': payload,
            'password': PASSWORD, 'confirm_password': PASSWORD}).get_data(as_text=True)
        self.assertNotIn(payload, html)
        self.assertIn('&lt;script&gt;', html)


class TestSecurityHeaders(WebTestCase):
    """OWASP A05: browser-side hardening headers on every response."""

    def test_html_response_headers(self):
        headers = self.client.get('/auth/login').headers
        csp = headers['Content-Security-Policy']
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("object-src 'none'", csp)
        self.assertNotIn('unsafe-inline', csp)
        self.assertNotIn('unsafe-eval', csp)
        self.assertEqual(headers['X-Frame-Options'], 'DENY')
        self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(headers['Referrer-Policy'], 'same-origin')
        self.assertEqual(headers['Cache-Control'], 'no-store')

    def test_json_responses_also_hardened(self):
        headers = self.client.get('/api/status').headers
        self.assertEqual(headers['X-Content-Type-Options'], 'nosniff')
        self.assertNotEqual(headers.get('Cache-Control'), 'no-store')

    def test_hsts_only_when_secure_cookies_enabled(self):
        self.assertNotIn('Strict-Transport-Security', self.client.get('/auth/login').headers)
        secure_app = create_app('testing', {'DATABASE_PATH': self.db_path,
                                            'SESSION_COOKIE_SECURE': True})
        headers = secure_app.test_client().get('/auth/login').headers
        self.assertIn('max-age=31536000', headers['Strict-Transport-Security'])

    def test_session_cookie_flags(self):
        secret = self.register('alice')
        self.post('/auth/login', {'username': 'alice', 'password': PASSWORD})
        response = self.post('/auth/verify-otp', {'otp_code': pyotp.TOTP(secret).now()},
                             follow=False)
        cookie = ' '.join(response.headers.getlist('Set-Cookie'))
        self.assertIn('HttpOnly', cookie)
        self.assertIn('SameSite=Lax', cookie)


class TestBruteForceProtection(WebTestCase):
    """OWASP A07: account lockout after repeated failures."""

    def fail_password(self, username, times):
        for _ in range(times):
            self.post('/auth/login', {'username': username, 'password': 'WrongPass9'})

    def test_lockout_after_five_failures_blocks_correct_password(self):
        self.register('alice')
        self.fail_password('alice', 5)
        response = self.post('/auth/login', {'username': 'alice', 'password': PASSWORD},
                             follow=False)
        self.assertEqual(response.status_code, 429)
        self.assertIn('Too many failed attempts', response.get_data(as_text=True))
        with self.client.session_transaction() as sess:
            self.assertNotIn('pending_user_id', sess)

    def test_lockout_is_case_insensitive(self):
        self.register('alice')
        self.fail_password('ALICE', 5)
        self.assertTrue(self.app.login_throttle.is_locked('alice'))

    def test_unknown_usernames_lock_identically(self):
        """Same behaviour for real and fake accounts, so lockout cannot enumerate users."""
        self.register('alice')
        self.fail_password('alice', 5)
        self.fail_password('ghost', 5)
        real = self.post('/auth/login', {'username': 'alice', 'password': 'x'}, follow=False)
        fake = self.post('/auth/login', {'username': 'ghost', 'password': 'x'}, follow=False)
        self.assertEqual(real.status_code, fake.status_code)
        self.assertIn('Too many failed attempts', fake.get_data(as_text=True))

    def test_successful_login_resets_counter(self):
        secret = self.register('alice')
        self.fail_password('alice', 4)
        self.login('alice', secret)
        self.post('/auth/logout')
        self.fail_password('alice', 4)
        self.assertFalse(self.app.login_throttle.is_locked('alice'))

    def test_otp_failures_count_towards_lockout(self):
        self.register('alice')
        self.post('/auth/login', {'username': 'alice', 'password': PASSWORD})
        for _ in range(3):                       # per-session OTP limit
            self.post('/auth/verify-otp', {'otp_code': '000000x'})
        self.post('/auth/login', {'username': 'alice', 'password': PASSWORD})
        for _ in range(2):                       # 5th account-wide failure
            self.post('/auth/verify-otp', {'otp_code': '000000x'})
        self.assertTrue(self.app.login_throttle.is_locked('alice'))


class TestLoginThrottleUnit(unittest.TestCase):

    def setUp(self):
        self.now = 1_000_000.0
        self.throttle = LoginThrottle(max_attempts=3, window_seconds=60,
                                      lockout_seconds=120, clock=lambda: self.now)

    def test_lockout_and_expiry(self):
        self.assertFalse(self.throttle.record_failure('u'))
        self.assertFalse(self.throttle.record_failure('u'))
        self.assertTrue(self.throttle.record_failure('u'))
        self.assertEqual(self.throttle.seconds_remaining('u'), 120)
        self.now += 119.5
        self.assertTrue(self.throttle.is_locked('u'))
        self.now += 1
        self.assertFalse(self.throttle.is_locked('u'))

    def test_failures_outside_window_are_forgotten(self):
        self.throttle.record_failure('u')
        self.throttle.record_failure('u')
        self.now += 61
        self.assertFalse(self.throttle.record_failure('u'))
        self.assertFalse(self.throttle.is_locked('u'))


class TestOTPReplay(WebTestCase):
    """A captured or shoulder-surfed TOTP code cannot be reused."""

    def test_service_rejects_reused_code(self):
        user, secret = self.app.auth_service.register('alice', 'a@example.com', PASSWORD)
        code = pyotp.TOTP(secret).now()
        self.assertTrue(self.app.auth_service.verify_totp(user, code))
        self.assertFalse(self.app.auth_service.verify_totp(user, code))

    def test_older_step_rejected_after_newer_used(self):
        user, secret = self.app.auth_service.register('alice', 'a@example.com', PASSWORD)
        totp, now = pyotp.TOTP(secret), 1_700_000_000
        self.assertTrue(self.app.auth_service.verify_totp(user, totp.at(now), for_time=now))
        self.assertFalse(self.app.auth_service.verify_totp(
            user, totp.at(now - 30), for_time=now))

    def test_reused_code_rejected_at_login(self):
        secret = self.register('alice')
        code = pyotp.TOTP(secret).now()
        self.post('/auth/login', {'username': 'alice', 'password': PASSWORD})
        self.post('/auth/verify-otp', {'otp_code': code})
        self.post('/auth/logout')
        self.post('/auth/login', {'username': 'alice', 'password': PASSWORD})
        html = self.post('/auth/verify-otp', {'otp_code': code}).get_data(as_text=True)
        self.assertIn('Invalid or expired verification code', html)


class TestErrorDisclosure(WebTestCase):
    """OWASP A05: internal errors never reach the client."""

    def test_500_page_hides_internal_details(self):
        self.register_and_login('alice')
        self.app.config['PROPAGATE_EXCEPTIONS'] = False
        with mock.patch.object(self.app.wallet_service, 'get_wallet',
                               side_effect=RuntimeError('db password is hunter2')):
            with self.assertLogs(self.app.logger, level='ERROR'):   # logged server-side
                response = self.client.get('/wallet/')
        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 500)
        self.assertNotIn('hunter2', body)
        self.assertNotIn('Traceback', body)
        self.assertIn('Something went wrong', body)


class TestAuditLogging(WebTestCase):
    """OWASP A09: security events are logged, secrets are not."""

    def test_failed_login_logged_without_password(self):
        with self.assertLogs('security', level='INFO') as logs:
            self.post('/auth/login', {'username': 'alice', 'password': 'SuperSecret123'})
        output = '\n'.join(logs.output)
        self.assertIn('login_failed', output)
        self.assertNotIn('SuperSecret123', output)

    def test_transfer_logged_without_note(self):
        self.register_and_login('bob', client=self.app.test_client())
        self.register_and_login('alice')
        self.post('/wallet/deposit', {'amount': '20'})
        with self.assertLogs('security', level='INFO') as logs:
            self.post('/transactions/send',
                      {'recipient': 'bob', 'amount': '5', 'note': 'confidential-memo'})
        output = '\n'.join(logs.output)
        self.assertIn('transfer_ok', output)
        self.assertNotIn('confidential-memo', output)


class TestConfigurationHardening(unittest.TestCase):

    def test_production_refuses_missing_keys(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                ProductionConfig.init_app(None)

    def test_production_accepts_configured_keys(self):
        env = {'SECRET_KEY': 'x' * 64, 'ENCRYPTION_KEY': 'k'}
        with mock.patch.dict(os.environ, env, clear=True):
            ProductionConfig.init_app(None)

    def test_in_memory_database_now_usable(self):
        """Regression test for the Week 7 finding: ':memory:' lost its tables per connection."""
        app = create_app('testing')
        user, _ = app.auth_service.register('alice', 'a@example.com', PASSWORD)
        app.wallet_service.deposit(user.id, '5')
        self.assertEqual(app.wallet_service.get_balance(user.id), Decimal('5.00'))


if __name__ == '__main__':
    unittest.main()
