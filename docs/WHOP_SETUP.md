# Whop Content Rewards Integration Guide

## Official API Capabilities
Whop exposes Content Rewards / clipping campaigns through its official REST API v1 (`https://api.whop.com/api/v1`):
- `GET /bounties` — List accessible Content Rewards campaigns.
- `GET /bounties/{id}` — Retrieve campaign details.
- `POST /bounty_submissions` — Create a submission attempt (`bounty_id`).
- `POST /bounty_submissions/{id}/submit` — Submit proof URLs (`deliverable.urls`) into the review queue.
- `GET /bounty_submissions/{id}` — Check review status (`pending_review`, `approved`, `rejected`).

### Important Limitation
Per Whop's official documentation, **only a creator User OAuth / User Bearer token** can create and submit bounty attempts (`POST /bounty_submissions` and `/submit`). Company/business API keys are restricted from submitting creator attempts.

## How the Studio Handles Both Cases
1. **Official API Mode**: If you configure a Whop creator Bearer token in **Content Rewards -> Whop Authorized Integration** and link a campaign's `bnty_...` ID, the urgent submission worker automatically submits the verified public YouTube URL as soon as the video becomes public.
2. **Browser-Assisted Fallback**: If no user token is configured, if a campaign is web-only, or if the API returns HTTP 401/403, the Studio immediately raises an **URGENT** notification with the 30-minute deadline, copies the verified YouTube URL to your clipboard, opens the Whop campaign page via **Browser-Assisted Submit**, and records the submission once you explicitly confirm it.
