# Security

![Risk governance layers: shipped controls in solid boxes, host-only controls dashed](docs/images/risk_governance.png)

## What this folder cannot do

It cannot sign, build or submit a transaction. It has no wallet code, holds no keys and makes no network
calls. `release_check.py` fails if any of the following appear outside an allow-list entry with a reason:
signer or wallet libraries, transaction submission, live-enable flags, private keys, API tokens, `.env*`
files, databases, logs, home-directory paths, wallet-length base58 strings, email addresses or IP addresses.
The gate includes a planted-file negative control so it cannot pass by scanning nothing.

## Reporting a problem

Please open a GitHub issue **without** secrets or exploit detail, and ask for a private contact. Do not
post keys, wallet addresses or personal data in issues or pull requests.

## If you find a secret

Tell us in an issue that a secret may be exposed (do not repeat it). It will be revoked first; history is
not rewritten.
