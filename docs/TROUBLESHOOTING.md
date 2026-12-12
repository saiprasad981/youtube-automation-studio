# Troubleshooting

## FFprobe / Thumbnail Extraction Fails
- Verify `ffmpeg -version` and `ffprobe -version` work in PowerShell.
- If missing, install via `winget install Gyan.FFmpeg` and restart your terminal.

## Google OAuth "Access Blocked" or "Error 403: access_denied"
- Ensure your Google account is listed under **Test users** on the Google Cloud OAuth Consent Screen while the app is in Testing mode.
- Verify the Redirect URI in Google Cloud Console matches `http://127.0.0.1:8000/api/accounts/oauth/callback` exactly.

## YouTube Upload Quota Exceeded
- Default YouTube Data API v3 projects allow ~6 uploads/day (10,000 units/day). Wait for the daily Pacific Time quota reset or request a quota increase in Google Cloud Console.

## Whop Submission Marked "Manual Action Required"
- Check whether the channel is marked Connected & Verified under **Content Rewards -> Configured Campaigns**.
- If using a company API key instead of a creator User Bearer token, Whop restricts automated creator submissions; use the **Browser-Assisted Submit** button and confirm after submitting.
