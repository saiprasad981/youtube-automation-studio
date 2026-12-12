# Configuration Reference

Copy `.env.example` to `.env` (done automatically by `scripts\setup.bat`).

## Key Settings
- `DATABASE_URL`: Defaults to local SQLite (`sqlite:///../storage/studio.db`) with WAL mode. Compatible with PostgreSQL (`postgresql+psycopg://user:pass@host:5432/dbname`).
- `DEFAULT_TIMEZONE`: Defaults to `Asia/Kolkata`. All timestamps are stored in UTC internally.
- `DRY_RUN_MODE`: Defaults to `true` for safety. Can be toggled per upload batch or in Settings.
- `STUDIO_AUTH_ENABLED`: Set to `true` (or toggle in Settings) to protect the local dashboard with username/password authentication.
- `MAX_CONCURRENT_UPLOADS`, `UPLOAD_DELAY_SECONDS`, `MAX_UPLOADS_PER_HOUR`: Conservative upload throttling controls.

## Secret Storage
- OAuth credentials and AI API keys entered in the dashboard are encrypted and stored via **Windows Credential Manager** (`keyring`) and a DPAPI-protected local vault (`storage/.vault.bin`).
- Never commit `.env`, `storage/.vault.bin`, `storage/.master.key`, or `*.db` files to Git.
