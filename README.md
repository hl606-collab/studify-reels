# Studify reels

Daily Instagram Reels for [Studify](https://apps.apple.com/app/id6816710039), posted automatically.

- `videos/`, `covers/` — served by GitHub Pages so Instagram can fetch them
- `schedule.csv` — date → video, cover, caption
- `posted.json` — what has been posted (prevents duplicates)
- `.github/workflows/post.yml` — posts today's reel at 00:00 UTC (7 PM ET)
- `.github/workflows/refresh-token.yml` — refreshes the Instagram token weekly

Secrets: `IG_ACCESS_TOKEN` (Instagram long-lived token), `GH_PAT` (fine-grained
token with "Secrets: read and write" on this repo, used to save refreshed tokens).
