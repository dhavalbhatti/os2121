# Private feedback delivery

The Feedback window saves reports in the user's private data directory. The user initiates every send and can reopen a saved report to retry. It does not collect logs, account names or screenshots.

To enable the optional receiver, create an Apps Script project under a maintainer-controlled Google account. Add Code.gs and set the OS2121_INBOX script property to the destination address. Deploy a web app configured to execute as its owner and accept user requests, then authorize the mail permission. The public project contains no destination email. Keep the editable Apps Script project private.

Install the resulting HTTPS web app URL in /etc/os2121/feedback-url in a signed configuration package. Test one report and verify the receipt and inbox before shipping that configuration. The unconfigured client keeps reports on the device. Google mail quotas and the receiver's hourly cap apply.
