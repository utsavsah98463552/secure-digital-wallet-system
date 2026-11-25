import logging

from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from routes.guards import login_required
from services.transaction_service import TransferError

security_log = logging.getLogger('security')

transactions_bp = Blueprint('transactions', __name__, url_prefix='/transactions')


@transactions_bp.route('/send', methods=['GET', 'POST'])
@login_required
def send():
    form = {'recipient': '', 'amount': '', 'note': ''}
    if request.method == 'POST':
        form = {key: request.form.get(key, '').strip() for key in form}
        try:
            tx = current_app.transaction_service.transfer(
                g.user.id, form['recipient'], form['amount'], form['note'])
        except TransferError as exc:
            security_log.info('transfer_rejected user_id=%s reason=%r', g.user.id, str(exc))
            flash(str(exc), 'danger')
        else:
            # Amount and parties are logged for audit; the note is never logged.
            security_log.info('transfer_ok tx_id=%s from=%s to=%s amount=%s',
                              tx.id, tx.sender_id, tx.receiver_id, tx.amount)
            flash(f'Sent {tx.amount:,.2f} to {tx.receiver_username}.', 'success')
            return redirect(url_for('transactions.history'))
    balance = current_app.wallet_service.get_balance(g.user.id)
    return render_template('transactions/send.html', form=form, balance=balance,
                           max_amount=current_app.config['MAX_TRANSFER_AMOUNT'],
                           max_note=current_app.config['MAX_NOTE_LENGTH'])


@transactions_bp.route('/history')
@login_required
def history():
    transactions = current_app.transaction_service.get_history(g.user.id, limit=100)
    return render_template('transactions/history.html', transactions=transactions)
