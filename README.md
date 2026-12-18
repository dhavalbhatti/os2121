# OS2121 Magnesium

An installable Debian 13 desktop for using your own ChatGPT, Claude or Gemini account. This release targets a 64-bit ARM guest in VMware Fusion on Apple silicon. The desktop and applications are shared packages for future machine targets.

## Development

Read the [OS2121 Magnesium changelog](CHANGELOG.md) for Alpha, Beta and Stable, or browse [the individual release notes](release-notes/). Each version lists the changes and any remaining checks for which records are available.

Use [development](development/) to build the latest development snapshot. See the [signed release inventory](development/RELEASE.json) for package verification and the [version](development/VERSION) for the build number. The update service determines the version served by each channel.

The original top-level packages, build tools, feeds and release history below describe the legacy 0.7.6-1 checkout. They are preserved for older clients. Build this release from the development directory.

## Magnesium 0.7.6-1 · Chromium launch and live app context

Install in Hub → System → Updates and restart once.

- Ask ChatGPT to open Chromium, YouTube or a public HTTPS site. Without pairing, approve each website or search destination. Opening a window grants no access to its contents. Existing browser blocks and paired action choices still apply.
- For page reading and tab control, follow the Browser Access prompt and confirm in Chromium.
- App text is refreshed on request after switching windows. When text is unavailable, ChatGPT can summarize earlier results. A declined action still stops the task. Check completed changes before trying again.

## Magnesium 0.7.5-1 · Computer Use and Developer Mode

Save your work, install from Hub → System → Updates and restart once. Use the signed-in ChatGPT bar by voice or text.

- Ask ChatGPT to inspect the active Magnesium app, compare desktop spacing with the responsive Eclipse layout, check clipping or review a fresh screenshot. Choose and approve each requested image.
- Navigate supported app sections and Hub, Quick Settings or Stack. Scroll visible areas and use Calculator and supported search fields. Existing document and authorized Chromium actions work in the same task. Controls expire when the view changes.
- Ask for a diagnostic report in the same request. Review it before saving a new JSON file in Files → Generated. Reports omit typed values, document contents, URLs and screenshots.
- Open Settings → Security & Privacy → Applications and input to block Computer Use, pointer actions, keyboard input or Developer Mode. App restrictions and AI access still apply. Use Ctrl + Alt + Esc to stop work and revoke temporary access.
- Developer Mode is off by default. Verify locally in Security & Privacy for up to 15 minutes. Review each source request and proposed change. ChatGPT can edit a private copy of selected interface files, compare CSS on 30 simulated layouts and check JavaScript syntax. Ask to test and export a patch in the same request before the copy expires. Review and test it separately before applying.

The test uses sample data in a separate Chromium profile. It cannot reproduce every display, WebKit or hardware issue. Developer Mode cannot run edited scripts, change installed files, sign or publish updates. Stopping does not undo completed actions or recall shared data.

Try “Open Settings, measure the command bar and check whether Quick Settings covers the active app. Dismiss the menu and save a diagnostic report.” Browser Access requires its own site permissions. This release supports named controls, with no system-wide input injection.

Development checks live in tests/test_computer.py, tests/test_security.py, tests/check_computer.py and tests/check_security.py. The developer preview uses installed scripts and CSS from the working copy in sandboxed frames with no desktop bridge. A successful preview covers only the measured UI checks. Always inspect the exported diff and run the relevant tests in a separate checkout before integrating it.

## Magnesium 0.6.0-1 · Security & Privacy, Chromium and Eclipse

Save your work, install from Hub → System → Updates and restart once. The shield opens Settings → Security & Privacy. Use Ctrl + Alt + Esc to stop AI work and temporary access.

- Review AI permissions, block individual Magnesium apps or Chromium, control microphone and screen access and choose how long to keep security events. Existing restrictions still apply. First sign-in offers Essential, Balanced and Advanced choices.
- Use Pause, Disable or Lock down AI to prevent new requests. A detected remote Linux login for the same user suspends AI until the session ends and you verify locally. Review familiar networks and security history in Settings. Local account verification protects persistent permissions and sensitive changes.
- Close any old blocked setup tab. Choose Browser Access, check the selected sites and actions, and confirm in Chromium. The extension now opens its own options page. If it does not appear, click the OS2121 extension icon or open its Options within ten minutes. Private windows stay excluded.
- Eclipse restores the reference wordmark, spacing, wallpaper grid and command bar proportions. The rails adapt to your display. Classic recovery remains available.

Stopping cannot undo completed actions, recall submitted data or close independent remote sessions. Network recognition is a local hint. It cannot identify a person, detect every remote desktop tool or secure a compromised host. This release uses the local Linux account for verification. It does not enroll phones or passkeys.

The OS2121 security and browser packages can be updated independently. The platform and agent packages provide identical copies for updaters that only stage the old package names. Keep Chromium security updates enabled. The existing Chromium extension ID and optional HTTPS permissions are unchanged. The packaged extension uses Debian Chromium’s unpacked extension mechanism until a matching extension signing key is available.

## Magnesium 0.5.5-1 · Intelligent Browser Access

Save your work, install from Hub → System → Updates and restart once. Sign in to the ChatGPT desktop bar. Open Settings → Privacy → Browser Access if you skipped the invitation.

- Choose individual HTTPS websites or all supported HTTPS sites, choose actions and a permission duration, then confirm in Chromium. Allow until revoked remembers routine actions for this ChatGPT account. Private windows are excluded.
- Try “Search YouTube for piano lessons”, then “Read the results and open the second lesson”. Use Chromium · Stop on the bottom bar to end the task. Stopping cannot reverse a request the website has already received.
- Share page text only with sites you trust. A site may receive text as you type. Empty ordinary text fields support temporary access. Button clicks and submissions require individual review. Complete credentials, verification and payments yourself.
- Change or revoke the connection under Privacy. Removing the extension’s site permissions from its options in Chromium affects all accounts in that browser profile. The toolbar button still shares one tab temporarily.
- A local test page checks tab creation, navigation and interaction when the paired browser starts after an update. Review the last check under Browser Access. If disconnected, reopen your regular Chromium profile. The eye control allows a separately approved screen view for guidance.

## Magnesium 0.5.4-1 · Eclipse

Eclipse brings the 0.5 desktop changes together in one update. Save your work, install through Hub → System → Updates and restart once. Your projects, accounts, permissions, finish and display scale carry over.

- Use the window tabs to switch apps. Open Stack for window previews, split view, saved layouts and AI tasks.
- Click the centre orb for chat. Hold to speak and release to finish. Escape cancels. The microphone opens language and review settings. Shift+Enter adds a line in the expanded command bar.
- Click Ask to review text from the active app or selection. Use the eye to pin a visible Magnesium window for Ask, or choose a screenshot in the window picker. The pin expires when the pane closes or is replaced. Pinned text is reviewed each time. Turning off awareness keeps screen context private.
- Choose Work in background to keep using the desktop during a reply. Return through Stack → AI tasks to stop, review or save a reply as a new note. Stack → Completed reopens recent saved ChatGPT tasks and their layouts if activity memory is enabled. One request runs at a time for the selected assistant. Signing out or switching accounts can interrupt it.
- Search Settings, adjust larger text and contrast in Accessibility, or choose Classic under Appearance and sign in again to restore the previous layout.

For recovery from a session that cannot load Eclipse, create an empty file named `classic` inside the user's `os2121` configuration directory (normally `~/.config/os2121/classic`) and sign in again. Remove that file to use the saved layout preference. This switch affects the shell layout only.

## Magnesium 0.4.10-1 · Chromium and desktop appearance

Choose a finish in Settings → Appearance. Chromium uses the desktop palette for its tab strip, navigation controls, address bar and standard new-tab background. GTK windows, file pickers, window menus, the app switcher and local document previews follow the same finish. Apps that only support light and dark receive the matching preference.

Install from Hub → System → Updates. Save your work and sign out and back in once. Reopen existing terminals to use the new colors. If you previously selected a different Chromium theme, choose GTK in Chromium → Settings → Appearance. Custom new-tab images and website designs stay as you set them.

## Magnesium 0.4.9-1 · Desktop menu overlays

Open Hub, Stack, Quick Settings or the voice and chat panels over your current app. Native windows stay visible and keep updating behind the menu, including in split view. Click the same control again, press Escape or click back into the app to dismiss the panel. Choose Show desktop in Stack when you want to clear the workspace.

Install through Hub → System → Updates. Save your work, then sign out and back in once or restart to load the updated desktop.

## Magnesium 0.4.8-1 · System updates

Open Hub → System → Updates. The window checks the signed OS2121 and Debian catalogs as soon as it opens. Check again refreshes the list without asking for a password in the active local desktop session. Installing updates manually and changing automatic updates still require administrator authorization.

Review the available packages and version changes on the left. The percentage and bar on the right track the current operation. Installation starts its own progress count after you choose Install updates. When installation finishes, follow the message to reopen apps, sign out or restart.

The previous updater may still ask for a password to get this release. Close and reopen System updates after installation to use the new window.

## Magnesium 0.4.7-1 · Display fit and keyboard input

Install through Hub → System → Updates and restart once. Num Lock starts enabled at the LightDM sign-in screen and when Magnesium opens. You can switch it off after signing in.

Magnesium checks the desktop position after login, display changes and VMware resizing. It keeps both bars on the primary display and fits a large zoom preference to smaller screens without erasing it. Automatic scale uses the display density when available or the guest resolution in VMware. When multiple active displays are reported, select a display in Settings → Display and choose Use for desktop to move Magnesium there. Native app placement follows the selected screen.

Click in the bottom bar or ChatGPT to type. You can write your next message during a reply. Wait for the reply or choose Stop before sending. Enter sends, including keypad Enter, and Shift+Enter adds a line in chat. The desktop keeps text being composed separate from the message already sent.

## Magnesium 0.4.6-1 · Intelligent permissions

Install through Hub → System → Updates and restart once. In the bottom bar, send a request to ChatGPT. Review the list of routine actions and choose Always allow to save those choices for this account. Cancel keeps your current permissions. No existing installation is automatically opted in.

For eligible individual actions, choose Allow once, Allow for 10 minutes or Always allow. Decline stops the request. Temporary permissions expire independently, even if reused. Select the timer in the bottom bar to review or end access. Locking, signing out and switching accounts end temporary permissions. Settings → Privacy → AI access shows saved permissions, authorized folders and permission history. Revoke one or all at any time.

For example, ask “Create a Business Research folder in Projects, write a new Word draft with five research questions, export a new DOCX there, make a checklist app and tile Files with Notes.” When ChatGPT submits one plan, review its ordered steps together or choose Review each action. A plan can contain 2 to 20 supported new items, calculations and window actions. It stops at the first failure. Completed steps remain in place.

New files, new Word exports and filename lists have separate folder permissions. Saved append access is limited to unchanged assistant-created items. Reading contents, moving files and interacting with a shared Chromium tab can receive temporary access. Screen sharing still uses the eye control. Replacing text, connecting devices or networks, display previews, power commands and typing into a website require fresh confirmation. Update checks read a signed catalog. Installation stays in System Updates.

## Magnesium 0.4.5-1 · Desktop controls and recovery

Open Hub → System → Updates, check for updates, install the offered release and restart once. This combines 0.4.0 through 0.4.5 on the existing X11 desktop. Keep using your connected ChatGPT account in the bottom bar.

On your first request, choose whether to allow routine window arrangements until lock, sign-out or an account change. Cancel keeps individual prompts. Settings → Privacy → AI access lets you disable groups of requests, end session access and clear local activity. Changes to files, documents, devices and system settings need individual approval.

Try “Open Notes and Calculator side by side, then calculate (1250 + 350) / 4.” ChatGPT can request an updated excerpt from the active pane, save a new project layout, find files by name, review Activity, create simple Builder apps and switch the built-in Word count or Reading time extensions. Screen sharing remains separately controlled.

Review edits to Notes, Word drafts and small text, Markdown and CSV files. Word imports and exports are text-only. Use a new name for exported copies. Ask “Show my recent AI actions” and then “Undo step 12” using the number of an eligible edit or move. Undo checks for intervening edits. Recent activity retains up to 100 steps per account, including local recovery copies for eligible changes. Resume a task to reopen one of the last 12 conversation layouts. An unconfirmed action may have taken effect. Verify its result before repeating it.

ChatGPT can request display previews, scaling, supported backlight changes, sound devices, saved network connections, paired Bluetooth devices, diagnostics, locking, restart and shutdown. Updates and new connections use their native windows. Accounts, permission grants, credentials, terminal commands and administrative authorization remain under your control.

In a regular Chromium tab click Extensions → OS2121. You can share selected text or headings, find text, scroll, follow listed same-site links and approve entry into one empty HTTPS search field. Sites may receive input immediately. The assistant does not submit forms. Switching tabs, navigating, clicking the extension again or reaching ten minutes ends sharing.

## Magnesium 0.3.3-1 · Update delivery

Install 0.3.3-1 once through Hub → System → Updates. Reopen Updates after installation. Existing installations can still get this transition through the old signed feeds.

The desktop and AI agent channels now use updates.os2121.com. The updater tries the same signed Cloudflare archive through its Pages address if the custom domain is unreachable. Older mirrors remain available for recovery. Debian and Debian security use their usual repositories.

The update details show which source supplied each signed catalog. Automatic updates respect the existing pause setting. When enabled, the timer checks shortly after boot and hourly for work due, normally six hours after the previous full check. A manual check is available immediately. Archive signatures, download hashes and the previous version checks remain in force.

## Magnesium 0.3.2-3 · Desktop chat and multilingual text

Install 0.3.2-3 from Hub → System → Updates, then restart once. The updater installs Noto Color Emoji, Noto Core and a local Markdown parser from Debian.

Desktop chat and saved conversations in Files → Chats display headings, lists, emphasis, tables and code. Long replies open at the beginning. Original messages and editable files stay intact. Links and images in replies are inert.

The assistant now distinguishes settings it can change with your approval (finish, motion, output volume and mute) from pages it can open. You still control display resolution, scaling, accounts, networking, microphone setup, privacy and update installation. This update adds no permissions.

## Magnesium 0.3.2-2 · Desktop graphics and scrolling

Install 0.3.2-2 from Hub → System → Updates, then restart once.

The desktop draws the metallic 21 from scalable curves in all six finishes. Display resolution, Retina scaling and the selected finish stay as configured.

Files, menus and chat use native scrolling. Large folders can skip offscreen rows. Splitting or restoring a window preserves its content and scroll position. Rapid switches save the latest layout and skip intermediate window placements.

When the guest reports hardware acceleration, Magnesium requests GPU compositing and uses a short slide for built-in apps. The software fallback animates the title only. Settings → Appearance → Motion → Reduced turns off the transitions. For display details open Settings → Display → VMware diagnostics & host settings and choose Copy display details.

## Magnesium 0.3.2-1 · Voice Intelligence

Open Hub → System → Updates, install 0.3.2-1 and restart once. This includes Desktop Intelligence. After sign-in the desktop downloads a checksum-verified multilingual Whisper base model (57 MiB) per user. If interrupted, open the microphone and select Retry download.

In the ChatGPT workspace, select the bottom microphone → Record, speak, then choose Finish. Recognized shortcuts run locally. Other requests go to your connected ChatGPT account as text, subject to the same access and sharing controls as typed requests. Audio stays on this device. Use Review first to edit before sending. Closing the panel cancels recording. A 24-second recording goes to review automatically.

Automatic detection supports multiple languages. For shorter commands try English, Hindi or Gujarati in the language menu to skip detection. Recognition runs at low priority in a separate process with two inference threads. Timing and accuracy vary with the guest CPU, language and microphone. If you select Hindi or Gujarati and no matching script is detected in the result, the bar asks you to check the transcript.

## Magnesium 0.3.1-2 · Desktop Intelligence

Use the signed-in ChatGPT bar to open or tile built-in apps. Choose Allow for session on the first request to reuse that approval until lock, sign-out, workspace change or revocation in Settings → Privacy. File changes, content sharing and setting changes keep individual reviews. Try “Set the finish to Snow”, “Mute the speakers” or “Create a folder named Invoices in Projects”. Files supports new folders, text files, renaming and moving regular files without overwriting existing items.

Open Activity → All to reopen a recent task or type “Resume my last task”. Up to 12 layouts and conversation references stay on this device per connected account. Clearing recent tasks keeps saved chats.

In a regular Chromium tab, click Extensions → OS2121 to share the current page for up to ten minutes. Try “Summarize my shared Chromium tab” or “Scroll the shared tab down”. Review text or a same-site link before proceeding. Click the extension again to stop. Switching tabs or navigating stops the previous share. Private tabs, sign-in profiles and form entry are excluded.

## Magnesium 0.3.1-1 · Scrolling and VMware playback

Open **Hub → System → Updates**, check for updates, install **0.3.1-1** and restart the guest. This release updates the platform, shell and desktop packages. The ChatGPT client, screen controls, updater and Retina scale settings are unchanged.

- In VMware and on software renderers, Magnesium groups rapid wheel input by frame and drops pending movement when you reverse direction. Menus open without a fade. Maximized apps hide the wallpaper behind them. Files loads long folders in groups of 100 as you scroll.
- VMware guests default to buffered playback for the virtual PCI analog stereo output. The profile requests 48 kHz playback with 3,072 frames of headroom. It leaves the microphone, Bluetooth and USB routes alone. A larger buffer can add a little delay.
- Under **Settings → Sound & network → VMware playback**, compare **Buffered** with **Debian default** using the same audio clip. Switching briefly interrupts sound. Your choice persists after restart. If a different output is selected, open **Sound and microphone** to inspect the active device.

To check the change, scroll down a long folder, reverse direction, then open and close Hub during music playback. Try both normal and Retina scale. The automated frontend and package checks do not measure Fusion frame times or speaker quality.

## Magnesium 0.3.0-2 · Download recovery

Install **0.3.0-2** from **Hub → System → Updates**. This package revision retains the 0.3.0-1 ChatGPT assistant, platform and shell. It changes the updater and desktop metapackage. If a server times out during a download, the new updater retries the other host with the exact version, size and SHA256 from the signed APT index. Both manual and automatic installation use the verified local packages.

An older updater must download this fix before it can use the new fallback. The signed ARM64 recovery bundle for this release can install the same packages offline. Restart the guest after either route. Only one installation is needed.

## Magnesium 0.3.0 · ChatGPT in the desktop bar

Select **Hub → System → Updates**, check for updates and install the latest version. Restart the guest. Your existing ISO and local account can stay in place.

1. Select **ChatGPT** and open the chat button beside the bottom bar. Choose **Continue with ChatGPT** once. Sign in through Chromium and authorize plan usage for OS2121 Magnesium. Eligibility and usage limits depend on OpenAI. Signing in on the website alone does not authorize the bar.
2. Open Settings → Display. Type “What am I looking at right now? Read the selected resolution.” Approve screen sharing after hiding private content. The status under the reply shows the dimensions of the view sent. Switch to Files, then ask “What about now?” The red eye stops sharing.
3. Try “Please put Calculator and Notes side by side.” Approve the desktop request. Exact shortcuts such as “Open Settings” still run locally and display a Magnesium shortcut message.
4. Restart again. The selected registration and active local chat should return. Reconnect under **Account** if your permission expires or is revoked. Screen permission expires after ten minutes and resets at restart.

The desktop bar uses ChatGPT directly for eligible text, images and approved desktop actions. The microphone offers optional local English dictation with review. This update does not include cloud voice, automatic web history sync or arbitrary control of third-party apps. The web conversation remains separate.

## Magnesium 0.2.1 screen awareness update

Install **0.2.1-1** from **Hub → System → Updates**, then restart or sign out and back in. The existing 0.2.0 installer remains available. The update changes the agent, platform, shell and desktop packages.

1. Use **Eye → Preview display** to check local capture without sending an image.
2. Connect your native assistant in the bottom chat panel. With a window visible, type or dictate “What am I looking at right now?” and approve the 10-minute permission. Recognized screen questions then include a fresh view. Switch windows and ask “What about now?”.
3. The red eye stops sharing. **Share each turn for 10 min** is optional and includes the display with each bottom-bar message. **Ask about screen** retains the reviewed window picker. Images can contain private text, so hide sensitive information before approving.

The screen service runs in the logged-in desktop shell. It checks the active login and workspace and keeps permission in memory. It captures on request, without a background stream. Browser conversations remain separate. Use **Super+Shift+S** to share a reviewed still with a web chat.

## Magnesium 0.2.0 internet installer

Verify the ISO with [SHA256SUMS](release/SHA256SUMS). See [first start](packages/desktop/usr/share/doc/os2121-desktop/whats-new.txt) for the installed release notes.

- The sign-in screen remembers your local account. Enter your password to continue. VMware guest tools, Retina scaling and display preview with automatic rollback are included.
- Screen awareness starts on for a new workspace. Click the eye to change it. Review a screenshot using **Ask about screen** or press **Super+Shift+S** to copy it into a web conversation. Web sign-in does not grant an existing thread live desktop control.
- Choose **Connect** in the bottom chat panel to set up the official desktop client. Once authorized, type or dictate a prompt, then read the reply in the bar. Management actions use reviewed tools. Click the same menu button twice to open and close it.
- **Files → Chats** saves local sessions. Choose **Import chat export** for a ChatGPT or Claude export or put the ZIP or JSON in `~/OS2121/Chats/Inbox` for the next login. Select **Continue in desktop chat** to prepare an editable excerpt. Browser history and account credentials are never scraped.
- **Hub → System → Updates** displays percentage progress and status by source. The signed primary feeds are configured in the updater. This release keeps the combined signed archive available to earlier installations.

## Magnesium 0.1.10 update

**Hub → System → Updates** retries the live release check when the connection fails. If a signed mirror has a newer Magnesium release, the window offers it and tells you whether it could verify the latest stable release. Automatic checks use the same update path.

## Magnesium 0.1.9 update

Open **Hub → System → Updates**, select **Check for updates**, then install the offered packages. Reopen System Updates after installation to see your installed Magnesium version beside the verified stable release. A failed release check now shows an error and a retry option. Updating from 0.1.7 also installs the 0.1.8 display improvements below.

## Magnesium 0.1.8 update

Install the signed update from **Hub → System → Updates**, then restart the guest. In **Settings → Display**, select **Fit guest display** and resize the Fusion window. With Retina enabled in Fusion, check the pixel dimensions Magnesium reports. To try a specific size, select it under **Resolution**, click **Preview display mode**, then **Keep** if the image is clear. An unconfirmed change reverts after 15 seconds. On a 16-inch Retina workspace, try 3456 × 2168 with Automatic scale (200%). Fit guest display also follows a 5K mode when Fusion supplies it. **VMware diagnostics & host settings** shows the graphics renderer and the available display modes.

## Magnesium 0.1.7 update

Existing VMs can install this release through **Hub → System → Updates**. Restart the guest after installation, then open **Settings → Display** to inspect the guest pixel dimensions, scale and VMware session status. In Fusion on a Retina Mac, enable full-resolution rendering and select the display option that resizes the guest to its window. Resize the window to see the guest dimensions change.

The updated System updates window shows live stages and APT-reported progress during an update. The automatic installation checkbox controls the daily schedule. The new interface appears when you reopen the updater after this upgrade.

## Magnesium 0.1.6 installer

The ARM64 internet installer includes all six 0.1.6-1 Magnesium packages. The native Debian installer uses the updated Magnesium banners. After local sign-in, a geometric first-use screen lets you choose ChatGPT, Claude or Gemini, review screen sharing, and open the web workspace or its separate desktop assistant.

The desktop uses the material artwork from the approved HTML preview, its six finishes and fixed controls around the app canvas. Open the Hub to find Word, Files, Notes, Library, Projects, Chromium, the window stack and utilities. For the native terminal select **Hub → Apps → Terminal** or press **Ctrl+Alt+T** in the guest. In Terminal use **Ctrl+Shift+C** for a selection and **Ctrl+Shift+V** to paste. Other guest apps use **Ctrl+C/V**.

The eye opens the screenshot controls from the first session. Choose a window or the full guest display, review the still, then copy it or save it. Paste or attach the result in the provider conversation and send it. A supported desktop assistant can also request a selected window through the local bridge.

## Install in VMware Fusion

1. Use an ARM64 Linux virtual machine with UEFI on an Apple silicon Mac. Power off the VM, attach the 0.2.0 internet ISO to its CD/DVD drive, connect the guest network adapter, and choose manual installation if Fusion offers the choice.
2. A starting configuration is 4 virtual CPUs, 8 GB RAM and a 40 GB virtual disk. For high-DPI displays, enable full-resolution Retina display and automatic guest resizing in Fusion if offered. Enable **Settings → Isolation → Enable Copy and Paste** in Fusion for host–guest text exchange. Voice input requires a guest sound device and permission for Fusion to use the Mac microphone.
3. Start the VM from the ISO. The first boot entry opens graphical setup. A keyboard installer is also available. Use the native dialogs to set the Linux username and password. Review the virtual disk and confirm before writing partitions. The installer downloads Debian dependencies from a package mirror.
4. Disconnect the ISO when setup asks you to restart. At the sign-in screen, enter the password for the selected Linux user. The Magnesium desktop then offers ChatGPT, Claude and Gemini, with a choice to connect later.

## Use the desktop

- The Hub opens apps and system settings. The three provider web workspaces use separate persistent Chromium profiles and official sign-in pages. Their web features follow your account's access and service availability.
- The agent tools entry opens an optional, isolated official client. The client asks before downloading its vendor software. It uses a separate official sign-in flow. Choose your account's subscription or included allowance. OS2121 provides no API key.
- In a connected official client, try asking it to save a Markdown draft, share text from a file you choose, or change output volume. The desktop asks for approval and shows what the tool will do. The eye beside the microphone controls whether this provider can request a window title or screenshot. You choose a window, review the result and approve each share. The provider's website and its command-line client are separate sessions.
- Notes, local history, saved custom tools and files are available during a network outage. Use the microphone or Super+Shift+Space for the voice panel. Select an input, watch its live level while recording, and choose Finish. The ChatGPT workspace uses local Whisper. Other workspaces retain English dictation and shortcuts.
- Open **Hub → Apps → Projects** to save and restore a named workspace with its app layout, selected file and note. **Agent tools → Second opinion** prepares a local copy in Shared and opens the chosen provider when requested. You select any attachment yourself.
- Files has Projects, Downloads, Shared, Generated and Chats tabs. It previews PDF pages, images, supported audio/video, Word text, slides and first-sheet spreadsheet contents. Text and CSV edits have recoverable local drafts. The Chats tab works with local files and exports.
- App Builder saves offline checklists, counters, timers, writing pads and configurable trackers. It accepts JSON app recipes. The desktop also includes Calculator, Chromium, Audio Recorder, Screenshot, quick settings, window stacking, split view and Focus audio.
- For layout recovery, open **Settings → System → Restore desktop layout**, or choose **Magnesium Recovery** as the session on the local login screen.
- Open **Settings → Display** for guest resolution, tools and scaling. Automatic scaling uses the guest display dimensions. Manual scale is available for host displays with ambiguous density.
- Feedback keeps private local drafts. The optional mail receiver and delivery configuration are documented in [feedback](feedback/README.md). Online submission is enabled only when a receiver is configured.

## Updates

Open **Hub → System → Updates** to check the repositories and review packages. The active local session can refresh catalogs through a dedicated helper with no arguments. Manual installation and automatic update preferences use the separate administrator action. Reopen the affected app, sign out for session changes, or restart for kernel/firmware changes as indicated. Debian supplies its own packages. OS2121 packages come from signed APT feeds served by Cloudflare Pages from a private R2 bucket. The installer contains the OS2121 public signing key. The update-signing private key is outside this repository.

When automatic updates are enabled, a timer checks shortly after boot and then hourly. A successful full check normally starts a six-hour interval before the next one. You can pause automatic updates or check manually at any time. System details lists the installed versions. Manual review also covers available Debian updates.

The updater tries the primary address for each Magnesium catalog, then the same path at `https://os2121-updates.pages.dev`. The legacy GitHub and jsDelivr feeds remain available for recovery. APT checks the archive signature and the hashes of indexes and packages. Details identify the source of each catalog. A signed catalog establishes which packages the publisher approved. The separate latest-release indicator can show “Could not verify” when freshness has no independent confirmation.

| Source | Fixed primary URL | Scope |
| --- | --- | --- |
| Debian | `https://deb.debian.org/debian` | Debian 13 and its updates, with the security archive at `https://deb.debian.org/debian-security` |
| AI agents | `https://updates.os2121.com/agents` | OS2121 desktop agent integration. ChatGPT is built into the bar. Other command-line clients are separate. |
| Apps | `https://updates.os2121.com/apps` | Desktop, platform, shell, updater and feedback |

The progress percentage combines verification stages, APT transfer reports and package installation. The updater reserves 100% for a completed operation. A partial check lists failed sources in the details. Normal checks do not depend on a separate GitHub API lookup.

## Rebuild

The main branch contains the installer and package source. See [installer build instructions](installer/README.md) for the media, package and rebuild commands. This release targets VMware Fusion on Apple silicon.

## Chromium maintenance

Keep Debian Chromium security updates enabled. The OS2121 extension uses MV3 optional HTTPS origins and an account-scoped native messaging bridge. Regular Chromium starts the bridge for a paired profile. Startup rechecks host permissions. A new browser or extension version triggers a local, inactive test tab. The appearance check verifies the GTK startup configuration. It cannot verify the rendered browser colors. If activation fails, inspect Chromium’s extension list and restart the browser. Screen review is optional and does not grant automated mouse or keyboard access.

The signed 0.5.5-1 feed publishes os2121-browser separately. To support the six-package updater used through 0.5.4, os2121-agents 0.5.5-1 also provides that exact browser version and contains identical files. For a browser-only release increment the browser package and extension versions, keep the prior unchanged Debian archives byte for byte and rebuild the signed indexes. A newer os2121-browser takes ownership through Replaces. When replacing the transitional agents package, remove its versioned Provides, require os2121-browser and publish a newer browser version together. Check staged upgrades from pre-transition clients first.

The current release keeps the Debian startup fragment and existing public extension identity. A future Linux CRX3 trial can use tools/build-packages with --browser-extension-key and the original private PEM outside the checkout. The build checks the key against the manifest and stages external registration in place of the startup fragment. Test that migration on stock Debian Chromium with its extension allowlist before publishing it. The Debian archive key is separate. Do not change extension identity or relax global browser policies to force installation.

## Publish a package update

Change the component under `packages/` and increment its Debian version in `DEBIAN/control`. To deliver a new component to existing installations, add a dependency to `os2121-desktop` and bump its version too. Build the packages, keep previously published versions in the package pool and rebuild the signed repository using the trusted maintainer signing key. The key fingerprint is `D4A1 76C4 DD88 E1F8 DF4A 1B59 9523 17A0 A393 7E3A`.

```sh
tools/build-packages out/debs
tools/build-channels out/debs --gpg-key D4A176C4DD88E1F8DF4A1B59952317A0A3937E3A
```

Follow the [Cloudflare publishing procedure](hosting/README.md) to verify and promote the signed release directly to R2. Verify the live catalogs before announcing availability. If the custom domain is pending, verify the Pages address independently before relying on it. A failure of the public check after promotion can mean that the new release is already live. Check the published files before retrying.

For backward compatibility, commit the source, package pools and signed indexes in `apt-agents/`, `apt-apps/` and `apt/` together. The **Verify published package feed** workflow runs when the signed release changes on `main`. To run it manually after publishing, run `tools/verify-published-feed NEW_COMMIT --previous PREVIOUS_RELEASE_COMMIT --purge` from the matching release checkout on Debian 13. Supply full commit hashes. The command verifies the signed metadata and both architectures at the immutable release and raw branch URLs, purges the mutable CDN paths, and checks what older clients receive when they revalidate a previous release. Run it without `--purge` from another network to check a second location. The output identifies the responding edge when available.

If a CDN still serves older bytes, the workflow waits and retries the affected path. Twice a day it checks for a verification receipt for the current feed and verifier. It repeats the network checks only when a receipt is missing or expired. A manual workflow run always performs the checks.

Confirm the legacy mirror separately for installations that still depend on it. Keep the immutable package archives available for clients with an update already in progress. Preserve versioned user data when changing its format. Use a fresh virtual disk to test first installation.

Debian components retain their upstream notices and licenses. See the installed packages under `/usr/share/doc`.
