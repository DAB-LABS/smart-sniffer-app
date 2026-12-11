# Security Policy

## Reporting a vulnerability

Please report it privately through GitHub: open the repository's **Security** tab and click **Report a vulnerability**, or go straight to https://github.com/DAB-LABS/smart-sniffer-app/security/advisories/new.

Only the maintainers see the report. Please do not open a public issue for a security problem.

A problem in the agent or the integration itself belongs to [SMART Sniffer](https://github.com/DAB-LABS/smart-sniffer/security/advisories/new).

## What to include

- What the problem is
- Steps to reproduce
- What an attacker could do with it
- A suggested fix, if you have one

## Scope

The App runs the SMART Sniffer agent inside Home Assistant with raw access to the drives. Security-relevant areas include:

- **The page and its proxy** (`web/proxy.py`), served through Home Assistant's ingress
- **The agent password**, which the App generates and hands to the integration
- **The image build** (`Dockerfile`, `.github/workflows/build.yaml`), which downloads the agent and is published to GitHub's container registry
- **Container permissions** (`config.yaml`, `apparmor.txt`)

## Response

We aim to acknowledge a report within 48 hours, and to provide a fix or a mitigation plan within 7 days for a confirmed vulnerability.
