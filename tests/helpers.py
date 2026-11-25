"""Shared fixtures for HTTP-level tests using the Flask test client."""
import os
import re
import tempfile
import unittest

import pyotp

from app import create_app

PASSWORD = 'Passw0rd!'


class WebTestCase(unittest.TestCase):
    """Spins up a fresh app + temporary SQLite file for every test."""

    def setUp(self):
        self.fd, self.db_path = tempfile.mkstemp(suffix='.db')
        self.app = create_app('testing', {'DATABASE_PATH': self.db_path})
        self.client = self.app.test_client()

    def tearDown(self):
        os.close(self.fd)
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    # ------------------------------------------------------------------ helpers
    def csrf(self, client=None):
        """Return the session's CSRF token (rendering a page creates it if needed)."""
        client = client or self.client
        with client.session_transaction() as sess:
            token = sess.get('_csrf_token')
        if token is None:
            page = client.get('/auth/login').get_data(as_text=True)
            token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        return token

    def post(self, url, data=None, client=None, follow=True, with_csrf=True):
        client = client or self.client
        data = dict(data or {})
        if with_csrf:
            data['csrf_token'] = self.csrf(client)
        return client.post(url, data=data, follow_redirects=follow)

    def register(self, username, email=None, password=PASSWORD, client=None):
        """Register through the web form; returns the plaintext OTP secret."""
        response = self.post('/auth/register', {
            'username': username, 'email': email or f'{username}@example.com',
            'password': password, 'confirm_password': password}, client=client)
        match = re.search(r'id="otp-secret"[^>]*value="([A-Z2-7]{32})"',
                          response.get_data(as_text=True))
        assert match, 'registration did not render the 2FA setup page'
        return match.group(1)

    def login(self, username, secret, password=PASSWORD, client=None):
        self.post('/auth/login', {'username': username, 'password': password}, client=client)
        return self.post('/auth/verify-otp', {'otp_code': pyotp.TOTP(secret).now()},
                         client=client)

    def register_and_login(self, username, client=None):
        secret = self.register(username, client=client)
        self.login(username, secret, client=client)
        return secret

    def user_id(self, username):
        return self.app.auth_service.get_user_by_username(username).id
