import hmac
import re
import sqlite3
import time

import bcrypt
import pyotp

from models.user import User


class AuthError(Exception):
    """Base class for authentication-related failures."""


class RegistrationError(AuthError):
    """Raised when registration input is invalid or already in use."""


class AuthenticationError(AuthError):
    """Raised when credentials do not match. The message is deliberately generic."""


USERNAME_PATTERN = re.compile(r'^[A-Za-z0-9_]{3,30}$')
EMAIL_PATTERN = re.compile(r'^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$')
MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_BYTES = 72  # bcrypt silently truncates beyond 72 bytes, so we reject instead
GENERIC_LOGIN_ERROR = 'Invalid username or password.'


class AuthService:
    """Registration, password verification (factor 1) and TOTP verification (factor 2)."""

    def __init__(self, db, encryption_service, issuer='SecureDigitalWallet',
                 bcrypt_rounds=12, totp_valid_window=1, wallet_service=None):
        self.db = db
        self.encryption_service = encryption_service
        self.issuer = issuer
        self.bcrypt_rounds = bcrypt_rounds
        self.totp_valid_window = totp_valid_window
        self.wallet_service = wallet_service
        # A real hash of a random value. Checking against it when a username does
        # not exist keeps response time similar to a wrong password, so attackers
        # cannot enumerate valid usernames by timing.
        self._dummy_hash = bcrypt.hashpw(b'dummy-password-for-timing', bcrypt.gensalt(bcrypt_rounds))

    # ------------------------------------------------------------------ validation
    @staticmethod
    def validate_username(username):
        if not username or not USERNAME_PATTERN.match(username):
            raise RegistrationError(
                'Username must be 3-30 characters: letters, digits or underscore.')

    @staticmethod
    def validate_email(email):
        if not email or len(email) > 254 or not EMAIL_PATTERN.match(email):
            raise RegistrationError('Please provide a valid email address.')

    @staticmethod
    def validate_password(password):
        if not password or len(password) < MIN_PASSWORD_LENGTH:
            raise RegistrationError(
                f'Password must be at least {MIN_PASSWORD_LENGTH} characters long.')
        if len(password.encode('utf-8')) > MAX_PASSWORD_BYTES:
            raise RegistrationError('Password must not exceed 72 bytes.')
        if not re.search(r'[A-Za-z]', password) or not re.search(r'\d', password):
            raise RegistrationError('Password must contain at least one letter and one digit.')

    # ---------------------------------------------------------------- registration
    def register(self, username, email, password):
        """Create a user account. Returns (User, plaintext_otp_secret).

        The plaintext OTP secret is returned exactly once so it can be shown to the
        user for enrolment in an authenticator app; only the Fernet-encrypted form
        is persisted.
        """
        username = (username or '').strip()
        email = (email or '').strip().lower()
        self.validate_username(username)
        self.validate_email(email)
        self.validate_password(password)

        existing = self.db.execute_query(
            'SELECT 1 FROM users WHERE username = ? COLLATE NOCASE OR email = ?',
            (username, email))
        if existing:
            raise RegistrationError('Username or email is already registered.')

        password_hash = bcrypt.hashpw(
            password.encode('utf-8'), bcrypt.gensalt(self.bcrypt_rounds)).decode('utf-8')
        otp_secret = pyotp.random_base32()  # 32 base32 chars = 160-bit seed (RFC 4226)
        encrypted_secret = self.encryption_service.encrypt(otp_secret)

        try:
            # User row and wallet row are written in ONE transaction: an account
            # can never exist without its wallet (FR3).
            with self.db.get_connection() as conn:
                cursor = conn.execute(
                    'INSERT INTO users (username, email, password_hash, otp_secret) '
                    'VALUES (?, ?, ?, ?)',
                    (username, email, password_hash, encrypted_secret))
                user_id = cursor.lastrowid
                if self.wallet_service is not None:
                    self.wallet_service.create_wallet(user_id, conn=conn)
        except sqlite3.IntegrityError:
            raise RegistrationError('Username or email is already registered.')

        return self.get_user_by_id(user_id), otp_secret

    # -------------------------------------------------------------------- lookups
    def get_user_by_id(self, user_id):
        rows = self.db.execute_query('SELECT * FROM users WHERE id = ?', (user_id,))
        return User.from_row(rows[0]) if rows else None

    def get_user_by_username(self, username):
        rows = self.db.execute_query(
            'SELECT * FROM users WHERE username = ? COLLATE NOCASE', ((username or '').strip(),))
        return User.from_row(rows[0]) if rows else None

    # ------------------------------------------------------------------- factor 1
    def authenticate(self, username, password):
        """Verify username + password. Returns the User or raises AuthenticationError."""
        password_bytes = (password or '').encode('utf-8')
        user = self.get_user_by_username(username)
        if user is None:
            bcrypt.checkpw(password_bytes, self._dummy_hash)  # equalise timing
            raise AuthenticationError(GENERIC_LOGIN_ERROR)
        if not bcrypt.checkpw(password_bytes, user.password_hash.encode('utf-8')):
            raise AuthenticationError(GENERIC_LOGIN_ERROR)
        return user

    # ------------------------------------------------------------------- factor 2
    def get_otp_secret(self, user):
        """Decrypt and return the user's TOTP seed."""
        return self.encryption_service.decrypt(user.otp_secret)

    def get_totp(self, user):
        return pyotp.TOTP(self.get_otp_secret(user))

    def get_provisioning_uri(self, user, otp_secret=None):
        """otpauth:// URI that authenticator apps (Google Authenticator, Authy) can import."""
        secret = otp_secret or self.get_otp_secret(user)
        return pyotp.TOTP(secret).provisioning_uri(name=user.username, issuer_name=self.issuer)

    def verify_totp(self, user, code, for_time=None):
        """Verify a 6-digit RFC 6238 code within +/- `totp_valid_window` time steps.

        Week 8 hardening: each code can be used only once. The matched time-step is
        stored in `users.last_otp_step` with a compare-and-set UPDATE, so a code
        that has already been used (by the user, or by an attacker who saw it) is
        rejected, even when two requests race.
        """
        code = (code or '').strip().replace(' ', '')
        if not re.fullmatch(r'\d{6}', code):
            return False
        totp = self.get_totp(user)
        now = time.time() if for_time is None else for_time
        current_step = int(now // totp.interval)
        for offset in range(-self.totp_valid_window, self.totp_valid_window + 1):
            step = current_step + offset
            if hmac.compare_digest(totp.generate_otp(step), code):
                accepted = self.db.execute_update(
                    'UPDATE users SET last_otp_step = ? WHERE id = ? AND last_otp_step < ?',
                    (step, user.id, step))
                return accepted == 1
        return False
