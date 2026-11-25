import logging
import os
from logging.handlers import RotatingFileHandler

from flask import Flask, g, jsonify, redirect, render_template, url_for
from config import config
from database import Database
from services.encryption_service import EncryptionService
from services.auth_service import AuthService
from services.wallet_service import WalletService
from services.transaction_service import TransactionService
from services.login_throttle import LoginThrottle
from routes import register_routes

VERSION = '1.0.0'
PHASE = 'Week 8: Security Audit Complete, Release Candidate'



def configure_security_logging(app):
    """Week 8: audit trail of authentication and money-movement events.

    Writes to instance/security.log (git-ignored). Tests get a NullHandler so
    log output does not clutter the test run.
    """
    logger = logging.getLogger('security')
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
    if app.config.get('TESTING'):
        logger.addHandler(logging.NullHandler())
        return
    os.makedirs(app.instance_path, exist_ok=True)
    handler = RotatingFileHandler(os.path.join(app.instance_path, 'security.log'),
                                  maxBytes=1_000_000, backupCount=5, encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    logger.addHandler(handler)


def create_app(config_name='development', config_overrides=None):
    """Application factory for the Secure Digital Wallet System.

    `config_overrides` lets tests inject values (e.g. a temporary DATABASE_PATH).
    """
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    config[config_name].init_app(app)
    if config_overrides:
        app.config.update(config_overrides)

    configure_security_logging(app)

    # Persistence Layer (Week 2)
    db = Database(app.config['DATABASE_PATH'])
    app.db = db

    # Cryptography Service (Week 3)
    encryption_service = EncryptionService(app.config['ENCRYPTION_KEY'])
    app.encryption_service = encryption_service

    # Wallet Core Service (Week 5)
    app.wallet_service = WalletService(db, max_deposit=app.config['MAX_DEPOSIT_AMOUNT'])

    # Authentication & 2FA Service (Week 4); provisions wallets on signup (Week 5)
    app.auth_service = AuthService(
        db,
        encryption_service,
        issuer=app.config['TOTP_ISSUER'],
        bcrypt_rounds=app.config['BCRYPT_LOG_ROUNDS'],
        totp_valid_window=app.config['TOTP_VALID_WINDOW'],
        wallet_service=app.wallet_service,
    )

    # Peer-to-Peer Transfer Engine (Week 6)
    app.transaction_service = TransactionService(
        db,
        encryption_service,
        max_transfer=app.config['MAX_TRANSFER_AMOUNT'],
        max_note_length=app.config['MAX_NOTE_LENGTH'],
    )

    # Brute-force protection (Week 8)
    app.login_throttle = LoginThrottle(
        max_attempts=app.config['LOGIN_MAX_ATTEMPTS'],
        window_seconds=app.config['LOGIN_WINDOW_SECONDS'],
        lockout_seconds=app.config['LOGIN_LOCKOUT_SECONDS'],
    )

    # Presentation Layer (Week 7) + security headers (Week 8)
    register_routes(app)

    @app.template_filter('money')
    def money(value):
        return f'{value:,.2f}'

    @app.route('/')
    def index():
        if g.get('user'):
            return redirect(url_for('wallet.dashboard'))
        return redirect(url_for('auth.login'))

    @app.route('/api/status')
    def status():
        return jsonify({
            "system": "Secure Digital Wallet System",
            "status": "online",
            "phase": PHASE,
            "version": VERSION,
            "environment": config_name
        }), 200

    @app.route('/health')
    def health():
        # Verify DB connectivity
        try:
            db.execute_query("SELECT 1")
            db_status = "connected"
        except Exception:
            db_status = "error"

        # Verify encryption subsystem
        try:
            sample_cipher = encryption_service.encrypt("health_check_payload")
            decrypted = encryption_service.decrypt(sample_cipher)
            crypto_status = "operational" if decrypted == "health_check_payload" else "validation_failed"
        except Exception:
            crypto_status = "error"

        return jsonify({
            "status": "healthy",
            "database": db_status,
            "cryptography": {
                "algorithm": "Fernet (AES-128-CBC + HMAC-SHA256)",
                "status": crypto_status
            },
            "authentication": {
                "password_hashing": f"bcrypt (cost {app.config['BCRYPT_LOG_ROUNDS']})",
                "second_factor": "TOTP (RFC 6238, 30s step)"
            },
            "security": {
                "session_httponly": app.config['SESSION_COOKIE_HTTPONLY'],
                "session_lifetime_sec": app.config['PERMANENT_SESSION_LIFETIME'],
                "csrf_protection": True,
                "login_lockout": f"{app.config['LOGIN_MAX_ATTEMPTS']} attempts / "
                                 f"{app.config['LOGIN_LOCKOUT_SECONDS'] // 60} min",
                "security_headers": True
            }
        }), 200

    def render_error(code, title, message):
        return render_template('errors/error.html', code=code, title=title,
                               message=message), code

    @app.errorhandler(400)
    def bad_request(error):
        return render_error(400, 'Bad Request', error.description)

    @app.errorhandler(404)
    def not_found(error):
        return render_error(404, 'Page Not Found', 'The page you requested does not exist.')

    @app.errorhandler(405)
    def method_not_allowed(error):
        return render_error(405, 'Method Not Allowed', 'This action is not permitted here.')

    @app.errorhandler(500)
    def server_error(error):
        # Never expose stack traces or internal messages to the client.
        return render_error(500, 'Server Error', 'Something went wrong. Please try again.')

    return app


if __name__ == '__main__':
    app = create_app('development')
    print("=" * 60)
    print(f"Secure Digital Wallet System v{VERSION} — {PHASE}")
    print("=" * 60)
    print("Server starting on http://127.0.0.1:5000")
    print("Press CTRL+C to quit")
    print("=" * 60)
    app.run(debug=True, host='127.0.0.1', port=5000)
