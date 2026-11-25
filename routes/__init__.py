"""Presentation routes and HTTP blueprints for auth, wallet, and transaction handling."""
from routes.auth_routes import auth_bp
from routes.guards import init_guards
from routes.security_headers import init_security_headers
from routes.transaction_routes import transactions_bp
from routes.wallet_routes import wallet_bp


def register_routes(app):
    init_guards(app)
    init_security_headers(app)
    app.register_blueprint(auth_bp)
    app.register_blueprint(wallet_bp)
    app.register_blueprint(transactions_bp)
