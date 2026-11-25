from flask import Blueprint, current_app, flash, g, redirect, render_template, request, url_for

from routes.guards import login_required
from services.transaction_service import TransferError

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
            flash(str(exc), 'danger')
        else:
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
