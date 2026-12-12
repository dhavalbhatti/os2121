# OS2121 release publishing

Cloudflare Pages serves a dedicated private Standard R2 bucket. The read-only endpoint exposes the signed apps, agents and combined APT repositories, plus a human-readable release identifier. The Pages function accepts GET and HEAD requests. The OS trusts only the signed APT metadata, never the public version display.

## Release procedure

1. Build the six Debian packages. Reuse the exact published bytes of each unchanged package. Run the desktop tests and simulate upgrades from all supported starting versions.
2. Run tools/build-channels using the approved archive key in an isolated signing environment. Remove the temporary key immediately. Keep all signing material away from Cloudflare and GitHub.
3. Run tools/publish-r2 without flags for an offline check. The publisher validates the signed repositories, both architectures and all referenced package digests. Keep the existing package pool for older installations.
4. Provide CLOUDFLARE_ACCOUNT_ID, AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY only to the publishing process. Use short-lived object read/write access restricted to the os2121-updates bucket. Install boto3 with conditional PutObject support in the publishing environment.
5. Run tools/publish-r2 --publish. The publisher uploads named packages and content-addressed indexes, verifies the uploaded bytes and saves an immutable release snapshot. One conditional replacement of live.json promotes all feeds. The public check tests both Cloudflare addresses. If either fails, inspect the published version and use `tools/publish-r2 --verify` to recheck both without uploading. During DNS setup, `tools/publish-r2 --verify-pages` checks just the Pages address without credentials. Never overwrite a published package or reuse its version with different bytes.
6. Revoke temporary credentials. Sync the source and signed recovery feeds to GitHub for previous clients. The primary service works independently of the GitHub mirror refresh.

## Routing and maintenance

Use updates.os2121.com as the canonical hostname and os2121-updates.pages.dev for DNS recovery. The third and fourth download routes are legacy GitHub and jsDelivr repositories. Debian packages continue to use Debian and Debian security. The agent and app URLs remain separate. Signed release and unversioned index responses use no-store. Hash paths and versioned packages can be cached.

Ordinary updates only need object access. For a change to the read-only endpoint, use temporary Pages Edit access, run Wrangler Pages deploy from hosting/pages with the production branch main, and verify that ARCHIVE points to the private os2121-updates bucket. Revoke deployment access after verification. The GoDaddy CNAME points only updates to the project's assigned Pages hostname.

For a faulty release, ship a corrected package under a higher version. Never reset installed version history. Retain immutable objects while clients can still reference them.
