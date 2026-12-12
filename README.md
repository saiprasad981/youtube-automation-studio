# YouTube Automation Studio

A local-first, production-oriented multi-account YouTube publishing, smart scheduling, AI metadata generation, and Whop Content Rewards automation studio built for Windows 11.

## Core Capabilities
- **Multi-Account YouTube OAuth 2.0**: Connect multiple YouTube channels independently with encrypted, isolated OAuth credentials and automatic token refresh.
- **Bulk Video Library**: Scan local folders recursively or drag & drop MP4/MOV/MKV/AVI/WEBM files, extract FFprobe specs, compute SHA-256 checksums, and detect duplicates automatically without modifying or deleting originals.
- **Full Metadata & Thumbnail Editor**: Preview videos with HTTP Range streaming, validate/optimize custom thumbnails (<=2 MB, min 640px), edit YouTube API-supported fields, and copy/bulk-edit across videos.
- **Multi-Provider AI Router**: Connect Gemini, OpenAI, Anthropic, local Ollama, or OpenAI-compatible endpoints with Windows Credential Manager / DPAPI vault storage, task-based model selection, automatic fallback with exponential backoff, and daily/monthly spend caps.
- **Resumable Upload Engine & Verification**: Chunked resumable uploads, duplicate prevention, throttling controls, dry-run mode, and mandatory post-upload YouTube API verification.
- **Smart Per-Channel Scheduler**: UTC-backed scheduling (defaulting to `Asia/Kolkata`), per-channel daily limits, conflict detection, and drag-and-drop calendar rescheduling.
- **Whop Content Rewards Manager**: Integrates with Whop REST API v1 (`GET /bounties`, `POST /bounty_submissions`, `POST /bounty_submissions/{id}/submit`) plus a guided browser-assisted submission fallback and urgent 30-minute deadline alerts.
- **10 Independent Background Workers & Crash Recovery**: Isolates YouTube uploads, AI generation, Whop submissions, OAuth refreshes, and publication verification so one integration failure never blocks others.

## Quick Start (Windows 11)
1. Run `scripts\setup.bat` once to create `.env`, set up `backend\.venv`, and build the frontend.
2. Run `scripts\start.bat` to start the application and open the dashboard.
3. Read [docs/YOUTUBE_SETUP.md](docs/YOUTUBE_SETUP.md), [docs/WHOP_SETUP.md](docs/WHOP_SETUP.md), and [docs/AI_PROVIDERS.md](docs/AI_PROVIDERS.md) to connect external integrations.
