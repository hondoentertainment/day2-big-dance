# Deploying to Vercel

1. In Vercel, choose **Add New > Project** and import this repository. `vercel.json` has the
   build settings.
2. Optional: add `ODDS_API_KEY` under **Settings > Environment Variables** to use The Odds API
   instead of ESPN. Add the same key as a GitHub Actions secret so the morning picks use it too.
3. Deploy. Every push to `main` deploys again, including the morning update.

## The morning update

The **Update season** GitHub Action must be allowed to push to `main`: under
**Settings > Actions > General**, workflow permissions must not be blocked by an organization
rule, and `main` must not require pull requests. Run it by hand from the **Actions** tab to
check it. GitHub pauses scheduled workflows after 60 days without repository activity, so turn
it back on in the Actions tab at the start of November.

These older settings are no longer used and can be deleted: `TARGET_DATE`, `TIMEZONE`,
`REFRESH_SECRET`, `PICKS_CACHE_TTL_SECONDS`, `ODDS_MIN_INTERVAL_SECONDS`, `DATA_DIR`,
`ALLOWED_ORIGINS`, `SERVE_CACHED_ONLY`.
