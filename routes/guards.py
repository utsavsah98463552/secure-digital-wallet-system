"""Request guards for the presentation layer: authentication and CSRF protection."""
import hmac
import secrets
from functools import wraps

from flask import abort, current_app, g, redirect, request, session, url_for, flash

CSRF_SESSION_KEY = '_csrf_token'
CSRF_FORM_FIELD = 'csrf_token'
CSRF_HEADER = 'X-CSRF-Token'
UNSAFE_METHODS = {'POST', 'PUT', 'PATCH', 'DELETE'}


def generate_csrf_token():
    """Return the per-session synchroniser token, creating it on first use."""
    token = session.get(CSRF_SESSION_KEY)
    if not token:
        token = secrets.token_urlsafe(32)
        session[CSRF_SESSION_KEY] = token
    return token


def rotate_csrf_token():
    """Issue a fresh token, e.g. after a privilege change such as login."""
    session[CSRF_SESSION_KEY] = secrets.token_urlsafe(32)
    return session[CSRF_SESSION_KEY]


def _csrf_protect():
    if request.method not in UNSAFE_METHODS:
        return
    expected = session.get(CSRF_SESSION_KEY)
    supplied = request.form.get(CSRF_FORM_FIELD) or request.headers.get(CSRF_HEADER)
    # compare_digest runs in constant time, so the token cannot be guessed byte by byte.
    if not expected or not supplied or not hmac.compare_digest(expected, supplied):
        abort(400, description='Invalid or missing CSRF token. Please reload the page and try again.')


def _load_current_user():
    g.user = None
    user_id = session.get('user_id')
    if user_id is not None:
        g.user = current_app.auth_service.get_user_by_id(user_id)
        if g.user is None:          # account deleted while logged in
            session.clear()


def login_required(view):
    """Allow the view only for fully authenticated (password + TOTP) users."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.get('user') is None:
            flash('Please sign in to continue.', 'warning')
            return redirect(url_for('auth.login'))
        return view(*args, **kwargs)
    return wrapped


def init_guards(app):
    app.before_request(_csrf_protect)
    app.before_request(_load_current_user)
    app.jinja_env.globals['csrf_token'] = generate_csrf_token
