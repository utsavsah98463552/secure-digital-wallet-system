import logging

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from routes.guards import login_required
from services.wallet_service import WalletError

security_log = logging.getLogger('security')

wallet_bp = Blueprint('wallet', __name__, url_prefix='/wallet')


@wallet_bp.route('/')
@login_required
def dashboard():
    wallet = current_app.wallet_service.get_wallet(g.user.id)
    recent = current_app.transaction_service.get_history(g.user.id, limit=5)
    summary = current_app.transaction_service.get_summary(g.user.id)
    return render_template('wallet/dashboard.html', wallet=wallet, recent=recent,
                           summary=summary)


@wallet_bp.route('/deposit', methods=['GET', 'POST'])
@login_required
def deposit():
    amount = ''
    if request.method == 'POST':
        amount = request.form.get('amount', '').strip()
        try:
            new_balance = current_app.wallet_service.deposit(g.user.id, amount)
        except WalletError as exc:
            flash(str(exc), 'danger')
        else:
            security_log.info('deposit_ok user_id=%s amount=%s', g.user.id, amount)
            flash(f'Deposit successful. New balance: {new_balance:,.2f}', 'success')
            return redirect(url_for('wallet.dashboard'))
    return render_template('wallet/deposit.html', amount=amount,
                           max_amount=current_app.config['MAX_DEPOSIT_AMOUNT'])
