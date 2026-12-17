# OS2121 Magnesium 0.22.0-3

Alpha candidate based on 0.21.4-1. Use the signed Updates channel when available. Never install the unsigned build directory. Update the full set of seven packages together.

## Turn on the test bridge

This first release supports an existing paired ARM64 VMware test user on Alpha. A fresh install, Beta, Stable and a different login cannot enroll through this command. The local test identity must already exist. No keys are generated or transmitted by setup.

1. Sign into the original Alpha desktop. Choose the signed-in ChatGPT workspace and leave the screen unlocked.
2. At the VM terminal run `os2121-bridge enable`. Match the displayed fingerprint to your previous test. Read the disclosure and type `RUN` to opt in. Enter cancels.
3. Save work, sign out and back in. Startup waits 20 seconds before checking for approved work. Check `os2121-bridge status` for consent and the time of the last local check. This is a last-known state, not a guarantee of connectivity.
4. Run `os2121-bridge off` at any time to withdraw consent. The agent checks consent again before handling an offer, during an AI check and before returning data. An already transmitted message cannot be withdrawn. The old device identity is preserved.

## Delivery retries

The mailbox and controller must support this exact Alpha version. A still-open matching offer can recover an undelivered result after a connection failure. Within 90 seconds the reply is unchanged. For later returns the bridge verifies the original response, rechecks host health, policy and consent, and refreshes the transport timestamp and nonce only. The original local completion, request allowance and offer deadline stay fixed. PING is never repeated for the same request. The delivery timestamp does not measure when the model ran.

## Limits

Only the two predefined tests are supported. HEALTH verifies the unlocked session, ChatGPT selection, provider access, package versions and file hashes. It checks Calculator, window and Chromium policy scopes without invoking any of them. Clear scopes can still require action-specific approval. PING asks the installed ChatGPT adapter for one random acknowledgment with no history, screenshot, commands or available tools. It uses the selected plan. At most three PING attempts may start in a rolling 24 hours in installed mode. A failed or interrupted test can consume an attempt. Each request ID can start the adapter once. Only a retry under the same account and uninterrupted opt-in can resend a cached receipt. An earlier or unbound result stays consumed without another model call. A new opt-in does not reset the rolling limit.

The bridge sends outbound HTTPS requests only. The separate mailbox issues short challenges and receives signed results. The result contains a public device identifier, mode, build version, timestamps, random identifiers, a fixed outcome and three binary policy flags. No raw provider response, text from the desktop, screen image, login token, signing material or chat history goes to the mailbox. Anyone with permission to submit private test tickets can request the two tests while opted in. The bridge cannot install packages, grant itself access or change settings. The mailbox remains separate from product signing and distribution.

The first scope is the selected Alpha version only. It pauses with a locked or inactive desktop, a different account or workspace, or restricted AI access. A channel or incompatible build change stops processing. A stopped agent can be restarted by signing out and back in. In a paused session a remote test can remain pending. Local setup is independent of approval for other desktop tasks.

## Reproduction and verification

From a fresh extraction on Debian 13, use a normal user and Python 3, dpkg-dev, sqv, curl, apt, Node.js, Python cryptography and GTK 3. The archive includes the parent indices, packages and signed descriptor. When those inputs have been omitted from a source checkout, the bootstrap retrieves only pinned parent hashes. Missing inputs or different hashes must stop a reproduction.

```sh
set -eu
umask 022
python3 -B src/bootstrap.py
bash build.sh
sha256sum --quiet -c qa/unsigned.sha256
for suite in validate scope recovery channels safety
do
    python3 -B "qa/$suite.py"
done
/usr/bin/python3 -IB qa/bridge.py
/usr/bin/python3 -B qa/native.py
```

For offline Chromium checks, provide an installed headless Chromium executable in HEADLESS and use Python Playwright. Run each of qa/motion.py, qa/press.py, qa/desktop.py and qa/review.py with Python 3. These tests use mock host data. Check the real VM separately. The two suite catalogs are unsigned reproducible build outputs. Only Alpha is requested for this candidate. No other suite is activated by these commands.

## Recovery and acceptance

Keep the old signed descriptors and the current VM recovery point. If package configuration is interrupted, use Repair update on the selected Alpha channel. Verify all seven package versions before enabling the bridge. If checks affect the desktop, disable the bridge, save work and sign out and in again. Use the existing recovery desktop if necessary. A newer corrective release must have a new version. Do not overwrite an immutable package or force a downgrade.

For installed acceptance, verify unchanged appearance, login, existing provider identity and graphics settings. With consent enabled, require signed HEALTH, PING and HEALTH results bound to the same public key and 0.22.0-3. Repeat a health check after another sign-in without rerunning setup. Check that a locked or revoked session stops responding. Complete one further login with consent off. A temporary pilot on 0.21.4-1 exercises transport and the same executable, and cannot establish installed startup or persistence.
