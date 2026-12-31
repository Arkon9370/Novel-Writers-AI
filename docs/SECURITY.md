# Security and privacy

This document explains the workspace's access model, data handling, and requirements for a shared deployment.

## Table of contents

1. [Access controls](#access-controls)
2. [Data and retention](#data-and-retention)
3. [External services](#external-services)
4. [Shared deployment review](#shared-deployment-review)
5. [Related documents](#related-documents)

## Access controls

The loopback demo trusts the local operator. Shared deployments require `NOVEL_AUTH_SECRET` and signed, expiring owner credentials. The API checks project ownership on manuscript, document, export, and job routes. The browser keeps the provided bearer credential in session storage and sends it through the same-origin API proxy.

Protect the application origin and HTTPS termination. Rotate the signing secret to revoke previously signed tokens. Keep infrastructure credentials on the server. See [Deployment](DEPLOYMENT.md#production-oriented-setup) for owner provisioning and reverse proxy settings.

## Data and retention

- Uploaded files have extension, size, and per-novel count limits. The upload size limit is 10 MiB. Archive readers enforce archive limits, and filenames are normalized to a basename.
- Uploaded bytes and vector metadata stay on the application volume. Manuscript and reference content are rendered as text. PDF ingestion requires extractable text.
- Deleting a reference removes its working file and index records. Project deletion removes its working database records, files, derived vectors, and checkpoints. Backups and external copies follow their own retention policies.
- Keep manuscripts, credentials, user details, reference documents, and deployment URLs out of diagnostic logs and screenshots.

## External services

Reference excerpts are treated as untrusted data. Agents call predefined MCP tools, and tool endpoints stay private. External research requires `NOVEL_WEB_RESEARCH=1` and configured research queries. Search excerpts include source attribution and are marked unverified. Hybrid search downloads the MiniLM model once from Chroma's file host and then runs locally. It sends no document text. Set `NOVEL_EMBEDDING=hashing` to prevent the download. The configured model provider receives the request and the context included in it.

## Shared deployment review

Set request-rate and body-size limits at the proxy. Confirm parser isolation and quotas before making document ingestion publicly accessible. A dependency audit recorded four unique advisories for ChromaDB 1.5.9 and no fixed version at the time of that audit. The application uses Chroma's embedded client and keeps its standalone HTTP server out of the deployment. An audit on December 23, 2026 also listed orjson 3.13.0 and Pillow 13.0.0. All three packages were at their newest release, so no upgrade was available. [Upstream tracking](https://github.com/chroma-core/chroma/issues/7909)

## Related documents

- [API and MCP](API.md)
- [Deployment](DEPLOYMENT.md)
- [Database and recovery](DATABASE.md)
- [Test and deployment report](TEST_REPORT.md)
