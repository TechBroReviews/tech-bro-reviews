# Tech Bro Reviews — Affiliate & Video Showcase Website

Dark-neon Tech Bro Reviews website built for GitHub + Cloudflare Pages.

## Key Features
- **Trending & Top Deals (`data/products.json`):** Displays trending Amazon India & Flipkart products at the top with automatic affiliate tags (`techbroreview-21` and `inf_dd0423fe-569b-4b29-9c0e-59586261b1e2`).
- **Video-Related Products:** Links reviewed products directly to their YouTube review videos.
- **Auto-Synced YouTube Videos (`data/videos.json`):** `.github/workflows/sync-content.yml` runs every 6 hours via `scripts/sync_content.py` to pull the latest videos from `TechBroReviewsbyRishu`.

## How to Deploy
1. Upload all files and folders in this package to `TechBroReviews/tech-bro-reviews` on GitHub.
2. Connect the repository in Cloudflare Pages (Framework preset: `None`, Build command: empty, Output directory: `/`).
3. *(Optional)* Add `YOUTUBE_CHANNEL_ID` in **Settings -> Secrets and variables -> Actions** if needed.
