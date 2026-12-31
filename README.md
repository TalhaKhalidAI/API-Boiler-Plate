# API Boilerplate (SQLite + Auth + MFA + Email OTP + RBAC)

A production-ready FastAPI boilerplate with **async SQLite (`sqlite+aiosqlite`)**, **Redis-backed JWT refresh rotation & blocklisting**, **MFA (TOTP & Email OTP)**, **granular RBAC permissions**, and **security middleware**.

## Features

### Authentication & Session Security
- JWT access tokens (with `jti`) + refresh tokens (with `jti` + `family`)
- Argon2 password hashing (`MEMORY_COST`, `PARALLELISM`, `HASH_LENGTH`, `SALT_LENGTH`)
- Redis-based refresh token rotation, reuse detection, and per-session / logout-everywhere revocation
- Server-side access token blocklisting on logout
- Optional `cookie_login=true` mode setting HttpOnly `CSO` & `refresh_token` cookies

### Multi-Factor Authentication (MFA) & Email OTP
- TOTP Authenticator app enrollment (`POST /app/v1/mfa/enroll/start`, `POST /app/v1/mfa/enroll/verify`) with encrypted secrets (`mfa_crypto.py`)
- Email-based MFA & step-up OTPs (`POST /app/v1/mfa/send_generic_otp`)
- Standalone Email OTP send/verify (`POST /app/v1/email_otp/send`, `POST /app/v1/email_otp/verify`)

### User Management & Granular RBAC
- User CRUD, activation/deactivation, soft delete & restore, password change & admin reset
- Sole Admin & promoted manager RBAC (`App/models/Permissions.py`) with per-user permission assignment, bulk assignment, and referred-account scoping
- Short-lived temporary recovery tokens (`POST /app/v1/admin/account/temp_token/{user_id}`)

### Operational & Security Middleware
- Async SQLite via `sqlite+aiosqlite` (`App/core/Connector.py`) with automatic table creation on startup
- Global rate limiting, emergency manual & auto-kill switch (`/health`, `/reset-kill-switch`), request ID tracking, body-size limit, idempotency middleware, and optional GZip request/response middleware

---

## Quick Start

### 1. Create virtual environment & install dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure `.env`
```env
# Security (REQUIRED, min 32 chars)
SECRET_KEY=your-secret-key-here-min-32-chars-long!
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_TTL_SECONDS=604800

# SQLite Database
SQLITE_DATABASE_URL=sqlite:///./app.db

# Redis
REDIS_URL=redis://127.0.0.1:6379/0

# Admin Seed
ADMIN_USERNAME=admin
ADMIN_EMAIL=admin@example.com
ADMIN_PASSWORD=Admin@123

# Argon2 Hashing
MEMORY_COST=65536
PARALLELISM=2
HASH_LENGTH=32
SALT_LENGTH=16

# Rate Limiting & Maintenance
RATE_LIMIT_DEFAULT=100/minute
KILL_SWITCH_ENABLED=false
MAX_LOGIN_ATTEMPTS=5

# MFA & Email (optional)
ENABLE_MFA=false
MFA_ISSUER_NAME=API Boilerplate
EMAIL_ENABLED=false
EMAIL_SMTP_HOST=localhost
EMAIL_SMTP_PORT=1025

# Logging & Environment
LOG_FILEPATH=./logs/
ENVIRONMENT=development
ALLOWED_ORIGINS=*
```

### 3. Run the application
```bash
uvicorn main:app --reload --port 8002
```

API docs are available at `http://localhost:8002/docs` and `http://localhost:8002/redoc`.

---

## API Endpoints Overview

### System
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | DB, Redis, and auto-kill health check |
| POST | `/reset-kill-switch` | Reset automatic safety kill switch (Admin) |

### Auth (`/app/v1/auth`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/app/v1/auth/signup` | Register a new user |
| POST | `/app/v1/auth/login` | Login (supports `cookie_login` & MFA challenge) |
| POST | `/app/v1/auth/refresh` | Rotate refresh token & issue new access token |
| POST | `/app/v1/auth/logout` | Revoke access token & refresh family (`logout_everywhere`) |

### Users (`/app/v1/users`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/app/v1/users/me` | Get current user profile |
| GET | `/app/v1/users/` | List active users |
| GET | `/app/v1/users/deleted/list` | List soft-deleted users |
| GET | `/app/v1/users/{user_id}` | Get user by ID |
| PUT | `/app/v1/users/{user_id}` | Update user |
| DELETE | `/app/v1/users/{user_id}` | Soft or hard delete user |
| POST | `/app/v1/users/{user_id}/restore` | Restore soft-deleted user |
| POST | `/app/v1/users/{user_id}/activate` | Activate user |
| POST | `/app/v1/users/{user_id}/deactivate` | Deactivate user |
| POST | `/app/v1/users/change-password` | Change own password |
| POST | `/app/v1/users/{user_id}/reset-password` | Admin password reset |

### Admin & RBAC (`/app/v1/admin`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/app/v1/admin/account/temp_token/{user_id}` | Issue short-lived temporary token (Sole Admin) |
| GET | `/app/v1/admin/get_all_permissions` | List all available RBAC permissions |
| POST | `/app/v1/admin/set_permissions` | Assign permissions & referred account IDs |
| POST | `/app/v1/admin/set_permissions_bulk` | Bulk assign permissions |
| GET | `/app/v1/admin/users/permissions` | Inspect user permissions |
| DELETE | `/app/v1/admin/remove_permissions` | Remove permissions or referred accounts |

### MFA (`/app/v1/mfa`) & Email OTP (`/app/v1/email_otp`)
| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/app/v1/mfa/enroll/start` | Start TOTP or Email MFA enrollment |
| POST | `/app/v1/mfa/enroll/verify` | Verify & enable MFA |
| POST | `/app/v1/mfa/disable` | Disable MFA |
| GET | `/app/v1/mfa/status` | Get MFA status |
| POST | `/app/v1/mfa/send_generic_otp` | Send purpose-scoped OTP |
| POST | `/app/v1/email_otp/send` | Send standalone 6-digit email OTP |
| POST | `/app/v1/email_otp/verify` | Verify standalone email OTP |

---

## Running Tests
```bash
.venv/bin/python -m pytest test/test_permissions.py -q
```
