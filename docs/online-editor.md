# Online editor

## How it works

page (Cloudflare Worker assets) -> Worker `/api/*` -> GitHub commit to the book repo -> GitHub Action (`.github/workflows/build.yml`) builds -> Pages.

- The Worker (`cloud/`) only answers calls that pass Cloudflare Access (`ACCESS_TEAM` + `ACCESS_AUD`); until both are set, every `/api` call answers 403.
- It may change only the repos listed in `BOOKS` (`cloud/wrangler.toml`), using the `CF_TO_GITHUB_TOKEN` secret.
- The Action runs `cancionero.py build` and commits the built files with `[skip ci]`.
- Commits made from the Mac (`edit` > Publish) already contain the built files, so the Action's build changes nothing and commits nothing.

## One-time steps (only you can do them)

1. Create a Cloudflare account (free plan is enough).
2. Log in: `! npx --prefix /Users/fons/Documents/programs/cancionero-builder/cloud wrangler login` (interactive, opens the browser).
3. GitHub: Settings > Developer settings > Fine-grained tokens. Repositories: only the books in `BOOKS`. Permission: Contents read/write. Set an expiry (renew it then).
4. Store it: `npx --prefix /Users/fons/Documents/programs/cancionero-builder/cloud wrangler secret put CF_TO_GITHUB_TOKEN --config /Users/fons/Documents/programs/cancionero-builder/cloud/wrangler.toml` and paste the token.
5. Deploy: `npx --prefix /Users/fons/Documents/programs/cancionero-builder/cloud wrangler deploy --config /Users/fons/Documents/programs/cancionero-builder/cloud/wrangler.toml`. Note the `<name>.<account>.workers.dev` host.
6. Cloudflare dashboard > Zero Trust > Access > Applications > add a self-hosted application for that workers.dev host. Policy: Allow, Include "Emails" = your email.
7. Copy the team name (`<team>.cloudflareaccess.com`) into `ACCESS_TEAM` and the application's AUD tag into `ACCESS_AUD` in `cloud/wrangler.toml`, then deploy again.

## Deploying

Merging a change under `cloud/` into main deploys the Worker (`.github/workflows/deploy-editor.yml`: tests, then
`wrangler deploy`). It needs two secrets in cancionero-builder (Settings > Secrets and variables > Actions):
- `CLOUDFLARE_API_TOKEN`: Cloudflare > My Profile > API Tokens > Create Token > template "Edit Cloudflare Workers".
- `CLOUDFLARE_ACCOUNT_ID`: Workers & Pages overview, right column "Account ID".

By hand, if ever needed: step 5's command. Re-run the last deploy: Actions > Deploy online editor > Run workflow.

## Adding a book

1. Add its repo name to `BOOKS` (comma-separated) in `cloud/wrangler.toml` and merge (this deploys).
2. Copy `templates/github/build.yml` to `.github/workflows/build.yml` in the book repo and push it.
3. Add the repo to the GitHub token's repositories.
