import logging
import time

from flask import (Blueprint, current_app, flash, g, redirect, render_template, request,
                   session, url_for)

from routes.guards import rotate_csrf_token
from services.auth_service import AuthenticationError, RegistrationError

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

MAX_OTP_ATTEMPTS = 3        # per password success; failures also feed the account lockout
security_log = logging.getLogger('security')


def _lockout_message(seconds):
    minutes = max(1, (seconds + 59) // 60)
    return f'Too many failed attempts. Please try again in {minutes} minute(s).'


def _clear_pending():
    for key in ('pending_user_id', 'pending_since', 'pending_attempts'):
        session.pop(key, None)


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if g.user:
        return redirect(url_for('wallet.dashboard'))
    form = {'username': '', 'email': ''}
    if request.method == 'POST':
        form['username'] = request.form.get('username', '').strip()
        form['email'] = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        if password != confirm:
            flash('Passwords do not match.', 'danger')
        else:
            try:
                user, otp_secret = current_app.auth_service.register(
                    form['username'], form['email'], password)
            except RegistrationError as exc:
                flash(str(exc), 'danger')
            else:
                security_log.info('registration user_id=%s ip=%s', user.id, request.remote_addr)
                uri = current_app.auth_service.get_provisioning_uri(user, otp_secret)
                # The secret is rendered once and never stored in the session.
                return render_template('auth/setup_2fa.html', user=user,
                                       otp_secret=otp_secret, provisioning_uri=uri)
    return render_template('auth/register.html', form=form)


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if g.user:
        return redirect(url_for('wallet.dashboard'))
    username = ''
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        throttle = current_app.login_throttle
        remaining = throttle.seconds_remaining(username)
        if remaining:
            security_log.warning('login_blocked_locked username=%r ip=%s',
                                 username, request.remote_addr)
            flash(_lockout_message(remaining), 'danger')
            return render_template('auth/login.html', username=username), 429
        try:
            user = current_app.auth_service.authenticate(username, password)
        except AuthenticationError as exc:
            if throttle.record_failure(username):
                security_log.warning('account_locked username=%r ip=%s',
                                     username, request.remote_addr)
            else:
                security_log.info('login_failed username=%r ip=%s', username, request.remote_addr)
            flash(str(exc), 'danger')
        else:
            session.clear()                    # drop any pre-login state
            session['pending_user_id'] = user.id
            session['pending_since'] = time.time()
            session['pending_attempts'] = 0
            return redirect(url_for('auth.verify_otp'))
    return render_template('auth/login.html', username=username)


@auth_bp.route('/verify-otp', methods=['GET', 'POST'])
def verify_otp():
    user_id = session.get('pending_user_id')
    started = session.get('pending_since', 0)
    if user_id is None:
        return redirect(url_for('auth.login'))
    if time.time() - started > current_app.config['PENDING_2FA_TIMEOUT']:
        _clear_pending()
        flash('Your verification window expired. Please sign in again.', 'warning')
        return redirect(url_for('auth.login'))

    if request.method == 'POST':
        auth = current_app.auth_service
        throttle = current_app.login_throttle
        user = auth.get_user_by_id(user_id)
        if user is None:
            _clear_pending()
            return redirect(url_for('auth.login'))
        remaining = throttle.seconds_remaining(user.username)
        if remaining:
            _clear_pending()
            flash(_lockout_message(remaining), 'danger')
            return redirect(url_for('auth.login'))
        if auth.verify_totp(user, request.form.get('otp_code', '')):
            throttle.record_success(user.username)
            security_log.info('login_success user_id=%s ip=%s', user.id, request.remote_addr)
            session.clear()                    # session-fixation defence
            session['user_id'] = user.id
            session.permanent = True           # 30-minute idle lifetime
            rotate_csrf_token()
            flash(f'Welcome back, {user.username}!', 'success')
            return redirect(url_for('wallet.dashboard'))

        security_log.info('otp_failed user_id=%s ip=%s', user.id, request.remote_addr)
        # OTP failures also count towards the account lockout, so an attacker who
        # knows the password cannot keep restarting the 5-attempt OTP window.
        if throttle.record_failure(user.username):
            security_log.warning('account_locked user_id=%s ip=%s', user.id, request.remote_addr)
            _clear_pending()
            flash(_lockout_message(throttle.seconds_remaining(user.username)), 'danger')
            return redirect(url_for('auth.login'))
        session['pending_attempts'] = session.get('pending_attempts', 0) + 1
        if session['pending_attempts'] >= MAX_OTP_ATTEMPTS:
            _clear_pending()
            flash('Too many incorrect codes. Please sign in again.', 'danger')
            return redirect(url_for('auth.login'))
        flash('Invalid or expired verification code.', 'danger')
    return render_template('auth/verify_otp.html')


@auth_bp.route('/logout', methods=['POST'])
def logout():
    if g.user:
        security_log.info('logout user_id=%s', g.user.id)
    session.clear()
    flash('You have been signed out.', 'info')
    return redirect(url_for('auth.login'))
