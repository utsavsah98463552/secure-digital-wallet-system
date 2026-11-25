import os
import tempfile
import time
import unittest
from unittest import mock

import pyotp
from cryptography.fernet import Fernet

from database import Database
from models.user import User
from services.auth_service import (
    AuthService, AuthenticationError, RegistrationError, GENERIC_LOGIN_ERROR)
from services.encryption_service import EncryptionService


class AuthTestBase(unittest.TestCase):
    def setUp(self):
        self.fd, self.db_path = tempfile.mkstemp(suffix='.db')
        self.db = Database(self.db_path)
        self.encryption = EncryptionService(Fernet.generate_key())
        self.auth = AuthService(self.db, self.encryption, bcrypt_rounds=4)

    def tearDown(self):
        os.close(self.fd)
        if os.path.exists(self.db_path):
            os.remove(self.db_path)


class TestRegistration(AuthTestBase):
    """FR1: registration, validation and credential storage."""

    def test_register_success_returns_user_and_secret(self):
        user, secret = self.auth.register('alice', 'Alice@Example.com', 'Passw0rd!')
        self.assertIsInstance(user, User)
        self.assertEqual(user.username, 'alice')
        self.assertEqual(user.email, 'alice@example.com')  # email normalised
        self.assertEqual(len(secret), 32)                   # 160-bit base32 seed

    def test_password_is_bcrypt_hashed_never_plaintext(self):
        user, _ = self.auth.register('bob', 'bob@example.com', 'Passw0rd!')
        self.assertNotIn('Passw0rd!', user.password_hash)
        self.assertTrue(user.password_hash.startswith('$2b$'))

    def test_otp_secret_is_encrypted_at_rest(self):
        user, secret = self.auth.register('carol', 'carol@example.com', 'Passw0rd!')
        row = self.db.execute_query('SELECT otp_secret FROM users WHERE id = ?', (user.id,))[0]
        self.assertNotEqual(row['otp_secret'], secret)
        self.assertEqual(self.encryption.decrypt(row['otp_secret']), secret)

    def test_duplicate_username_rejected_case_insensitive(self):
        self.auth.register('dave', 'dave@example.com', 'Passw0rd!')
        with self.assertRaises(RegistrationError):
            self.auth.register('DAVE', 'other@example.com', 'Passw0rd!')

    def test_duplicate_email_rejected(self):
        self.auth.register('erin', 'erin@example.com', 'Passw0rd!')
        with self.assertRaises(RegistrationError):
            self.auth.register('erin2', 'ERIN@example.com', 'Passw0rd!')

    def test_invalid_username_rejected(self):
        for bad in ['', 'ab', 'a' * 31, 'bad name', "x'; DROP TABLE users;--"]:
            with self.assertRaises(RegistrationError, msg=bad):
                self.auth.register(bad, 'valid@example.com', 'Passw0rd!')

    def test_invalid_email_rejected(self):
        for bad in ['', 'plainaddress', 'a@b', 'a b@c.com']:
            with self.assertRaises(RegistrationError, msg=bad):
                self.auth.register('frank', bad, 'Passw0rd!')

    def test_weak_password_rejected(self):
        for bad in ['short1', 'allletters', '12345678', 'a1' * 40]:
            with self.assertRaises(RegistrationError, msg=bad):
                self.auth.register('grace', 'grace@example.com', bad)

    def test_user_repr_hides_credentials(self):
        user, _ = self.auth.register('heidi', 'heidi@example.com', 'Passw0rd!')
        self.assertNotIn(user.password_hash, repr(user))
        self.assertNotIn('password_hash', user.to_public_dict())
        self.assertNotIn('otp_secret', user.to_public_dict())


class TestPasswordAuthentication(AuthTestBase):
    """FR2 (factor 1): username + password verification."""

    def setUp(self):
        super().setUp()
        self.user, self.secret = self.auth.register('ivan', 'ivan@example.com', 'Passw0rd!')

    def test_correct_credentials(self):
        user = self.auth.authenticate('ivan', 'Passw0rd!')
        self.assertEqual(user.id, self.user.id)

    def test_username_lookup_is_case_insensitive(self):
        self.assertEqual(self.auth.authenticate('IVAN', 'Passw0rd!').id, self.user.id)

    def test_wrong_password(self):
        with self.assertRaises(AuthenticationError) as ctx:
            self.auth.authenticate('ivan', 'WrongPass1')
        self.assertEqual(str(ctx.exception), GENERIC_LOGIN_ERROR)

    def test_unknown_user_gives_same_generic_error(self):
        with self.assertRaises(AuthenticationError) as ctx:
            self.auth.authenticate('nobody', 'Passw0rd!')
        self.assertEqual(str(ctx.exception), GENERIC_LOGIN_ERROR)

    def test_unknown_user_still_performs_bcrypt_check(self):
        """Timing-attack mitigation: bcrypt runs even when the username is unknown."""
        with mock.patch('services.auth_service.bcrypt.checkpw', return_value=False) as checkpw:
            with self.assertRaises(AuthenticationError):
                self.auth.authenticate('nobody', 'Passw0rd!')
            checkpw.assert_called_once()


class TestTOTP(AuthTestBase):
    """FR2 (factor 2): RFC 6238 time-based one-time passwords."""

    def setUp(self):
        super().setUp()
        self.user, self.secret = self.auth.register('judy', 'judy@example.com', 'Passw0rd!')
        self.totp = pyotp.TOTP(self.secret)

    def test_current_code_accepted(self):
        self.assertTrue(self.auth.verify_totp(self.user, self.totp.now()))

    def test_previous_step_accepted_within_window(self):
        code = self.totp.at(time.time() - 30)
        self.assertTrue(self.auth.verify_totp(self.user, code))

    def test_expired_code_rejected(self):
        code = self.totp.at(time.time() - 120)
        self.assertFalse(self.auth.verify_totp(self.user, code))

    def test_malformed_codes_rejected(self):
        for bad in [None, '', '12345', '1234567', 'abcdef', '12 34 5x']:
            self.assertFalse(self.auth.verify_totp(self.user, bad), msg=bad)

    def test_provisioning_uri(self):
        uri = self.auth.get_provisioning_uri(self.user)
        self.assertTrue(uri.startswith('otpauth://totp/'))
        self.assertIn('judy', uri)
        self.assertIn(self.secret, uri)


if __name__ == '__main__':
    unittest.main()
