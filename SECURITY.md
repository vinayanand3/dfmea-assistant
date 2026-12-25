# Security Policy

## Prototype scope

This public demonstration is intended for synthetic or approved non-confidential data only. Do not upload proprietary vehicle data, personal information, credentials, export-controlled information, or confidential engineering records.

## Reporting a vulnerability

Please report security issues privately through the repository owner's GitHub profile rather than opening a public issue with exploit details.

## Known security gaps

Each browser session has its own in-memory knowledge base, and uploads are not written to disk. This separates visitors of the demo, but it is not audited tenant isolation. Saved work files are unencrypted and include the text of uploaded documents.

The prototype does not provide authentication, RBAC, malware scanning, enterprise audit logging, or formal data-retention controls. See `LIMITATIONS.md` before considering any internal pilot.
