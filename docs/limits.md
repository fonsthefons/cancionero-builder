# Service limits (GitHub, Cloudflare)

Checked 2026-12-07. Look here first when builds lag, pages don't update, or the online editor
fails. Limits change: re-check the linked pages.

## Summary

| Limit | Value | Our use (2026-12) | Risk |
|---|---|---|---|
| GitHub Actions minutes | unlimited (all 7 repos are public) | — | none while repos stay public (private: 2,000 min/month on Free) |
| GitHub Pages builds | **10 per hour per site, soft** | 2 per editor save | **the one we can hit**: ~5 saves/hour to one book |
| GitHub Pages size / traffic | site ≤ 1 GB; 100 GB/month traffic, soft | cancionero repo ≈ 6.6 MB | none |
| GitHub REST API | 5,000 calls/hour; writes 80/min, 500/hour | a save = 3 calls, 1 write | none |
| Workers requests (Free) | 100,000/day, reset 00:00 UTC | a few hundred/day; page files are free | none |
| Workers calls out per request (Free) | 50 | ≤ 3 | none |
| Workers CPU per request (Free) | **10 ms** (time waiting on GitHub not counted) | opening liturgia ≈ 3.5 ms parsing + unpacking GitHub's reply | half or more used on big books |

Sources: [Actions billing](https://docs.github.com/en/actions/reference/usage-limits-billing-and-administration),
[Actions 2026 pricing](https://resources.github.com/actions/2026-pricing-changes-for-github-actions/),
[Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits),
[REST rate limits](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api),
[Workers limits](https://developers.cloudflare.com/workers/platform/limits/),
[Workers pricing](https://developers.cloudflare.com/workers/about/pricing).

## GitHub Pages builds (most likely to bite)

Books publish from the `main` branch (`pages-build-deployment`), so every push republishes the site.
One Push in the online editor (any number of kept songs, up to 50, in one commit) is 2 pushes: the songs commit, then the "Build [skip ci]" commit from
`templates/github/build.yml`. Over the soft limit GitHub delays or queues publishing; nothing is lost.

- Symptom: the Build action is green but the site shows the old song for a long time.
- Check: `gh run list --repo fonsthefons/<book> --limit 30` (count `pages-build-deployment` runs in the last hour).
- Fix if it keeps happening: publish from the Build workflow itself (`actions/upload-pages-artifact` +
  `actions/deploy-pages`, Pages source set to "GitHub Actions" in each book's settings). One publish per
  save, and the 10/hour limit does not apply to Actions-based publishing.

## Workers CPU (online editor, `cloud/`)

`/api/book` reads `songs.json` (id, title, autor of every song), which each book's build writes
(`song_list` in `builder/build.py`); a push reads only the names in `songs/` and the songs it changes.
Only a book built before songs.json existed still falls back to reading every song and parsing each
song's header (`bookList` in `cloud/src/worker.js`). That fallback, measured on a Mac with `node cloud/tools/book_cpu.mjs`:

| Book | Songs | Header parsing |
|---|---|---|
| liturgia | 455 | 3.3–3.7 ms |
| pagano | 387 | 2.7–3.0 ms |
| cancionero | 173 | 1.7–2.3 ms |
| hakuna | 126 | 0.7–1.0 ms |
| organo | 26 | 0.1–0.2 ms |

Unpacking GitHub's reply (≈ 1 MB for pagano) comes on top. Cloudflare's machines may be slower than a Mac.

- Symptom: opening or saving a big book fails with "Error 1102" (CPU limit exceeded).
- Check: re-run `node cloud/tools/book_cpu.mjs`; Cloudflare dashboard → Workers → the editor → Metrics (CPU time).
- Fix: check the book has `songs.json` (run its Build action once); otherwise Workers Paid ($5/month, 30 s CPU).

## Other failures that look like limits

- Editor answers 403: Cloudflare Access login expired or the book is not in `BOOKS` (`cloud/wrangler.toml`).
- Editor answers 409: the song changed since it was opened; reload.
- GitHub API 403/429 with "secondary rate limit": too many writes in a short time; wait a minute.
- Daily Workers requests: over 100,000 the Worker fails until 00:00 UTC.
