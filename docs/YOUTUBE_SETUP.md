# Google Cloud & YouTube Data API v3 Setup

To connect multiple YouTube channels and upload videos via the official YouTube Data API v3:

1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project (e.g., `YouTube Automation Studio`).
3. Navigate to **APIs & Services -> Library**, search for **YouTube Data API v3**, and click **Enable**.
4. Navigate to **APIs & Services -> OAuth consent screen**:
   - Choose **External** (or Internal if Google Workspace).
   - Add scopes:
     - `https://www.googleapis.com/auth/youtube.upload`
     - `https://www.googleapis.com/auth/youtube.readonly`
     - `https://www.googleapis.com/auth/youtube.force-ssl`
   - Under **Test users**, add every Google account whose YouTube channel you plan to connect while the app is in Testing mode.
5. Navigate to **APIs & Services -> Credentials -> Create Credentials -> OAuth client ID**:
   - Application type: **Web application**.
   - Authorized redirect URI: `http://127.0.0.1:8000/api/accounts/oauth/callback`
6. Copy the **Client ID** and **Client Secret** into **Settings -> Google Cloud OAuth 2.0 Credentials** inside the dashboard (or `.env`).
7. Go to **YouTube Accounts -> Connect YouTube Channel** for each channel you want to authorize. Each channel stores its own independent encrypted refresh token.

## Quota Note
Default Google Cloud projects have 10,000 YouTube Data API quota units/day (`videos.insert` costs ~1,600 units, allowing ~6 uploads/day per project unless Google approves a quota increase audit).
