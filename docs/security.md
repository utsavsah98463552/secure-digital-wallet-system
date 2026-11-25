# Security Documentation

## Security Features

### 1. Password Security

#### Hashing Algorithm
- **Algorithm**: bcrypt
- **Work Factor**: Default (automatically adjusted)
- **Salt**: Unique per password, automatically generated

#### Implementation
```python
# Password hashing
password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt())

# Password verification
bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))
```

#### Rules
- Minimum password length: 8 characters, at least one letter and one digit, maximum 72 bytes (bcrypt limit)
- Work factor: `BCRYPT_LOG_ROUNDS = 12` (4 in the test configuration)
- Unknown usernames are checked against a dummy hash so response timing does not reveal which accounts exist
- Passwords are never stored in plaintext
- Passwords are never logged or displayed

### 2. Data Encryption

#### Encryption Algorithm
- **Algorithm**: Fernet (AES-128 in CBC mode with HMAC)
- **Key Size**: 256 bits
- **Use Case**: Transaction notes **and TOTP seeds** (from Week 4)

#### Implementation
```python
# Encryption
cipher = Fernet(encryption_key)
encrypted_data = cipher.encrypt(data.encode())

# Decryption
decrypted_data = cipher.decrypt(encrypted_data).decode()
```

#### Key Management
- Encryption key stored in environment variable
- Development: auto-generated once and saved in the git-ignored `instance/encryption.key`
- Production: **required**. The app refuses to start without `ENCRYPTION_KEY` and `SECRET_KEY` (Week 8)
- Never hardcoded in source code

### 3. Two-Factor Authentication (2FA)

#### Implementation
- **Type**: Time-based One-Time Password (TOTP)
- **Algorithm**: HMAC-SHA1
- **Time Step**: 30 seconds
- **Validation Window**: ±1 time step

#### Flow
1. User registers → OTP secret generated, encrypted with Fernet, shown once as a QR code
2. User logs in → Enters username + password
3. System validates credentials → session enters the *pending* state (300 s, 3 OTP attempts)
4. User generates OTP using authenticator app
5. System verifies OTP **and marks that time-step as used** (replay protection, Week 8)
6. Session cleared and re-issued with `user_id` → access granted

### 4. Session Security

#### Configuration
- `SESSION_COOKIE_SECURE`: True (HTTPS only in production)
- `SESSION_COOKIE_HTTPONLY`: True (prevents XSS)
- `SESSION_COOKIE_SAMESITE`: 'Lax' (prevents CSRF)
- `PERMANENT_SESSION_LIFETIME`: 1800 seconds (30 minutes)

### 5. CSRF Protection (Week 7)

- Synchroniser token: `secrets.token_urlsafe(32)` stored in the session, embedded in every form
- Validated on every POST/PUT/PATCH/DELETE with `hmac.compare_digest`; failure → HTTP 400
- Token rotated after login; logout is POST-only
- `SameSite=Lax` cookies provide a second, browser-side layer

### 6. Brute-Force & Replay Protection (Week 8)

| Control | Setting |
| :--- | :--- |
| Account lockout | 5 failed password **or** OTP attempts within 15 min → locked 15 min (HTTP 429) |
| Unknown usernames | Throttled identically, so lockout cannot be used to enumerate accounts |
| OTP attempts per password success | 3 |
| OTP replay | Each 30 s time-step accepted once (`users.last_otp_step`, compare-and-set update) |

### 7. HTTP Security Headers (Week 8)

| Header | Value |
| :--- | :--- |
| `Content-Security-Policy` | `default-src 'self'`; scripts only from self + jsDelivr/cdnjs; **no `unsafe-inline`**; `frame-ancestors 'none'`; `object-src 'none'`; `form-action 'self'` |
| `X-Frame-Options` | `DENY` |
| `X-Content-Type-Options` | `nosniff` |
| `Referrer-Policy` | `same-origin` |
| `Permissions-Policy` | camera, microphone, geolocation, payment disabled |
| `Cross-Origin-Opener-Policy` | `same-origin` |
| `Cache-Control` (HTML) | `no-store` |
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains` when `SESSION_COOKIE_SECURE` |

Third-party CSS/JS are pinned with **Subresource Integrity** hashes.

### 8. Security Audit Logging (Week 8)

`instance/security.log` (rotating, 1 MB × 5) records registration, login success/failure, lockouts, OTP failures, logouts, deposits and transfers (IDs and amounts). Passwords, OTP codes and note contents are **never** logged.

### 9. SQL Injection Prevention

#### Parameterized Queries
All database queries use parameterized statements:

```python
# SAFE - Parameterized query
cursor.execute("SELECT * FROM users WHERE username = ?", (username,))

# UNSAFE - String concatenation (NEVER DO THIS)
cursor.execute(f"SELECT * FROM users WHERE username = '{username}'")
```

### 10. Input Validation

#### User Registration
- Username: Required, unique (case-insensitive), `^[A-Za-z0-9_]{3,30}$`
- Email: Required, unique, valid format, stored lower-case
- Password: Minimum 8 characters, letter + digit, ≤ 72 bytes

#### Transactions
- Amount: Decimal, 0.01 – limit, max two decimal places, finite (no NaN/Infinity)
- Sender/Receiver: Must exist and be different
- Balance: Checked and debited in one conditional `UPDATE`, backed by `CHECK (balance >= 0)`
- Note: ≤ 255 characters

### 11. Error Handling

#### Security Principles
- Never expose internal errors to users
- Log errors securely (no sensitive data)
- Generic error messages for authentication failures
- Specific validation errors for user input

### 12. Database Security

#### Atomic Transactions
All money transfers use database transactions:
```python
with db.get_connection() as conn:
    # Deduct from sender
    # Add to receiver
    # Record transaction
    # Commit or rollback
```

#### Indexes
- Indexed columns for performance
- No sensitive data in indexes

### 13. Production Security Checklist

- [x] Set `SECRET_KEY` environment variable (enforced at start-up)
- [x] Set `ENCRYPTION_KEY` environment variable (enforced at start-up)
- [ ] Enable HTTPS (deployment responsibility; HSTS header ready)
- [x] Set `SESSION_COOKIE_SECURE = True` (ProductionConfig)
- [x] Disable debug mode (ProductionConfig)
- [x] Implement rate limiting (per-account lockout; add IP-based limiting at the proxy)
- [x] Add CORS protection (no CORS headers are sent, so the same-origin policy applies)
- [x] Implement request logging (security audit log)
- [ ] Set up monitoring and alerts
- [x] Regular security audits (Week 8 audit: `docs/security_audit.md`)

### 14. Known Limitations

This is a **prototype system**. Status after the Week 8 hardening:

- ~~No rate limiting (vulnerable to brute force)~~ → per-account lockout (Week 8)
- ~~No account lockout after failed attempts~~ → implemented (Week 8)
- ~~No audit logging~~ → security audit log (Week 8)
- No email verification
- No password reset or 2FA recovery codes
- No IP-based restrictions (lockout can be abused for targeted DoS)
- Lockout state in memory (single process only)
- Client-side signed sessions cannot be revoked before expiry
- SQLite (not suitable for production scale)

See `docs/security_audit.md` §5 for the full residual-risk analysis.

### 15. Security Best Practices

#### For Developers
- Never commit secrets to version control
- Use environment variables for sensitive data
- Always validate user input
- Use parameterized queries
- Keep dependencies updated
- Follow principle of least privilege

#### For Users
- Use strong, unique passwords
- Keep OTP secret secure
- Log out after use
- Don't share credentials
- Report suspicious activity
