# User & Deployment Manual

## 1. Requirements

- Python 3.11 or newer
- An authenticator app on a phone: Google Authenticator, Microsoft Authenticator, Authy, or any RFC 6238 app
- A modern browser (Chrome, Edge, Firefox, Safari). Bootstrap and the QR-code library load from public CDNs, so an internet connection is needed for styling.

## 2. Installation

```powershell
git clone https://github.com/utsavsah98463552/secure-digital-wallet-system.git
cd secure-digital-wallet-system
python -m venv venv
.\venv\Scripts\Activate.ps1          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
python -m unittest discover tests     # expect: Ran 127 tests ... OK
```

## 3. Running the Application

### Development
```bash
python app.py
```
Open http://127.0.0.1:5000. On first start the app creates:
- `ewallet.db`: the SQLite database
- `instance/encryption.key` and `instance/secret.key`: development keys (git-ignored). **Do not delete them** if you want to keep existing accounts; without them, OTP seeds and notes cannot be decrypted.
- `instance/security.log`: the security audit log

### Production-style
```powershell
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
$env:ENCRYPTION_KEY = python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
$env:DATABASE_PATH = "C:\data\ewallet.db"
python -c "from app import create_app; create_app('production').run(host='127.0.0.1', port=8000)"
```
`ProductionConfig` refuses to start if either key is missing. Serve over **HTTPS**, because cookies are `Secure` and HSTS is sent. Use a production WSGI server such as `waitress` on Windows or `gunicorn` on Linux, behind a TLS-terminating reverse proxy.

## 4. Using the Wallet

### 4.1 Create an account
1. Click **Create account**.
2. Choose a username (3–30 letters, digits or `_`), enter your email and a password (≥ 8 characters, at least one letter and one digit).
3. The next page shows a **QR code and a setup key, once only**. Scan the QR code with your authenticator app, or type the key in.
4. Click **continue to sign in**.

### 4.2 Sign in (two steps)
1. Enter your username and password, then **Continue**.
2. Enter the 6-digit code currently shown in your authenticator app, then **Verify and sign in**.
   - Each code works **once**. If a code is rejected, wait for the next one.
   - You have 5 minutes and 3 attempts before you must re-enter your password.

### 4.3 Dashboard
Shows your available balance, total deposited/received/sent, and your five most recent transactions.

### 4.4 Add funds
**Add Funds** → enter an amount (0.01 – 10,000.00, max two decimals). This is a simulated gateway; no real money moves.

### 4.5 Send money
**Send Money** → recipient username, amount (≤ 5,000.00 and ≤ your balance), optional private note (≤ 255 characters). The note is encrypted. Only you and the recipient can read it.

### 4.6 History
**History** lists up to 100 recent transactions with type (Deposit / Sent / Received), counterparty, decrypted note and signed amount.

### 4.7 Sign out
Click **Sign out**. Sessions also expire after **30 minutes of inactivity**.

## 5. Troubleshooting

| Symptom | Cause / Fix |
| :--- | :--- |
| "Invalid or expired verification code" | Phone clock out of sync (enable automatic time), the code was already used, or it is older than about 30 s. Wait for a new code. |
| "Too many failed attempts. Please try again in N minute(s)" | 5 failed password/OTP attempts in 15 minutes. Wait for the lockout to end. |
| "Invalid or missing CSRF token" | The form was open in an old tab or the session expired. Reload the page. |
| Pages unstyled | No internet access to the CDN; the app still works. |
| Cannot log in after deleting `instance/` | The encryption key was lost and existing OTP seeds are undecryptable. Delete `ewallet.db` and register again (development only). |
| `RuntimeError: Production requires environment variables` | Set `SECRET_KEY` and `ENCRYPTION_KEY`. |

## 6. Configuration Reference (`config.py`)

| Setting | Default | Meaning |
| :--- | :--- | :--- |
| `DATABASE_PATH` | `ewallet.db` | SQLite file (`:memory:` supported for tests) |
| `PERMANENT_SESSION_LIFETIME` | 1800 s | Idle session timeout |
| `BCRYPT_LOG_ROUNDS` | 12 | Password hashing cost (4 in tests) |
| `TOTP_VALID_WINDOW` | 1 | ± time steps accepted |
| `PENDING_2FA_TIMEOUT` | 300 s | Time allowed between password and OTP |
| `MAX_DEPOSIT_AMOUNT` | 10,000.00 | Per deposit |
| `MAX_TRANSFER_AMOUNT` | 5,000.00 | Per transfer |
| `MAX_NOTE_LENGTH` | 255 | Characters |
| `LOGIN_MAX_ATTEMPTS` / `LOGIN_WINDOW_SECONDS` / `LOGIN_LOCKOUT_SECONDS` | 5 / 900 / 900 | Brute-force lockout |
