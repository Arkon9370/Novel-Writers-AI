# Security and privacy

Loopback demo mode trusts the local operator. Shared mode requires `NOVEL_AUTH_SECRET` and signed, expiring owner tokens. Project ownership is enforced on manuscript, document, export and job routes. Keep the backend and MCP tools on private interfaces. Apply request-rate and body-size limits at the reverse proxy for any shared deployment.

The browser sends bearer credentials to the same-origin API and keeps them in session storage. Rendered manuscript and reference content are plain text. Keep the origin restricted to this application, protect TLS endpoints and rotate the signing secret to revoke outstanding tokens.

Uploads have size, extension and per-novel count constraints. Active generations are limited per owner. Archive formats have decompressed-size and entry-count limits. Unicode names are normalized to a safe basename. The raw bytes and vector metadata stay on the application volume. The PDF loader requires extractable text. For publicly accessible ingestion, additional parser isolation and quotas remain advisable.

References are untrusted material passed to the writing agents as data. The model cannot select arbitrary MCP tools or operating-system commands. External search is explicitly enabled with `NOVEL_WEB_RESEARCH=1` and requires configured research queries. Search snippets are attributed and marked unverified. Only the configured provider receives model prompts and retrieved context.

Delete documents in the Reference library and delete projects from the project list. Project deletion removes the working database rows, file data, index records and checkpoints. Historical backups and any external copies follow their own retention policy.

The dependency audit identified four unique advisories against ChromaDB 1.5.9, with no fix version listed in the audit. This repository uses its embedded persistent client and keeps Chroma's HTTP server out of the deployment. Treat the dependency as a hosting review item until upstream remediation can be verified. [Chroma upstream tracking](https://github.com/chroma-core/chroma/issues/7909)
