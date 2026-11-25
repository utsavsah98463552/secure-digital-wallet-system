import os
from cryptography.fernet import Fernet


def _load_or_create_secret(path, factory):
    """Load a persisted secret from `path`, creating it with `factory()` on first use.

    Used only in development so that encrypted OTP seeds and transaction notes
    remain readable across server restarts. Production must supply keys via
    environment variables.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        with open(path, 'rb') as fh:
            return fh.read().strip()
    value = factory()
    with open(path, 'wb') as fh:
        fh.write(value)
    return value


class Config:
    """Base application configuration."""
    SECRET_KEY = os.environ.get('SECRET_KEY') or os.urandom(32).hex()
    DATABASE_PATH = os.environ.get('DATABASE_PATH') or 'ewallet.db'
    ENCRYPTION_KEY = os.environ.get('ENCRYPTION_KEY') or Fernet.generate_key()
    SESSION_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    PERMANENT_SESSION_LIFETIME = 1800  # 30 minutes

    # Week 4: Authentication & 2FA
    BCRYPT_LOG_ROUNDS = 12
    TOTP_ISSUER = 'SecureDigitalWallet'
    TOTP_VALID_WINDOW = 1          # accept codes from +/- one 30-second step
    PENDING_2FA_TIMEOUT = 300      # seconds allowed between password and OTP step

    # Week 5: Wallet limits
    MAX_DEPOSIT_AMOUNT = '10000.00'

    # Week 6: Transfer limits
    MAX_TRANSFER_AMOUNT = '5000.00'
    MAX_NOTE_LENGTH = 255

    # Week 8: Brute-force protection
    LOGIN_MAX_ATTEMPTS = 5
    LOGIN_WINDOW_SECONDS = 900     # failures counted over 15 minutes
    LOGIN_LOCKOUT_SECONDS = 900    # 15-minute lockout

    @staticmethod
    def init_app(app):
        pass


class DevelopmentConfig(Config):
    """Development environment configuration."""
    DEBUG = True
    SESSION_COOKIE_SECURE = False

    @staticmethod
    def init_app(app):
        # Persist keys in the git-ignored instance/ folder so data encrypted in
        # one dev session can still be decrypted after a restart.
        if not os.environ.get('ENCRYPTION_KEY'):
            app.config['ENCRYPTION_KEY'] = _load_or_create_secret(
                os.path.join(app.instance_path, 'encryption.key'), Fernet.generate_key)
        if not os.environ.get('SECRET_KEY'):
            app.config['SECRET_KEY'] = _load_or_create_secret(
                os.path.join(app.instance_path, 'secret.key'),
                lambda: os.urandom(32).hex().encode()).decode()


class TestingConfig(Config):
    """Testing environment configuration."""
    TESTING = True
    DEBUG = True
    DATABASE_PATH = ':memory:'
    SESSION_COOKIE_SECURE = False
    BCRYPT_LOG_ROUNDS = 4          # fast hashing for the test suite


class ProductionConfig(Config):
    """Production environment configuration."""
    DEBUG = False
    SESSION_COOKIE_SECURE = True

    @staticmethod
    def init_app(app):
        # Week 8 audit fix: refuse to start with auto-generated keys. Random keys
        # would log every user out and make every encrypted field unreadable
        # after a restart.
        missing = [name for name in ('SECRET_KEY', 'ENCRYPTION_KEY') if not os.environ.get(name)]
        if missing:
            raise RuntimeError(
                'Production requires environment variables: ' + ', '.join(missing))


config = {
    'development': DevelopmentConfig,
    'testing': TestingConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}
