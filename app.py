import os
import sys
from flask import Flask, jsonify
from config import config
from database import Database
from services.encryption_service import EncryptionService
from services.auth_service import AuthService
from services.wallet_service import WalletService
from services.transaction_service import TransactionService

def create_app(config_name='development'):
    """Application factory for the Secure Digital Wallet System."""
    app = Flask(__name__)
    app.config.from_object(config[config_name])
    config[config_name].init_app(app)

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

    @app.route('/')
    def index():
        return jsonify({
            "system": "Secure Digital Wallet System",
            "status": "online",
            "phase": "Week 6: Peer-to-Peer Transfer Engine Initialized",
            "version": "0.6.0",
            "environment": config_name
        }), 200

    @app.route('/health')
    def health():
        # Verify DB connectivity
        try:
            db.execute_query("SELECT 1")
            db_status = "connected"
        except Exception as e:
            db_status = f"error: {str(e)}"

        # Verify encryption subsystem
        try:
            sample_cipher = encryption_service.encrypt("health_check_payload")
            decrypted = encryption_service.decrypt(sample_cipher)
            crypto_status = "operational" if decrypted == "health_check_payload" else "validation_failed"
        except Exception as e:
            crypto_status = f"error: {str(e)}"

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
                "session_lifetime_sec": app.config['PERMANENT_SESSION_LIFETIME']
            }
        }), 200

    return app

if __name__ == '__main__':
    app = create_app('development')
    print("=" * 60)
    print("Secure Digital Wallet System — Week 6 Transfer Engine")
    print("=" * 60)
    print("Server starting on http://127.0.0.1:5000")
    print("Press CTRL+C to quit")
    print("=" * 60)
    app.run(debug=True, host='127.0.0.1', port=5000)
