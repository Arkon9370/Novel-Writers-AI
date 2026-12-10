# Database and recovery

This document describes workspace storage, schema upgrades, and the data needed to recover a manuscript and its jobs.

## Table of contents

1. [Storage responsibilities](#storage-responsibilities)
2. [Schema migrations](#schema-migrations)
3. [Scene versions and job recovery](#scene-versions-and-job-recovery)
4. [Backups](#backups)
5. [Related documents](#related-documents)

## Storage responsibilities

| Store | Contents |
| --- | --- |
| SQLite or PostgreSQL | Owners, projects, novels, chapters, current scenes, scene versions, jobs, reference records, workspace preferences, and usage. |
| SQLite checkpoint database | LangGraph thread state, interrupt position, and generated workflow artifacts. |
| Story Bible files or SQL rows | Characters, locations, rules, factions, source-scene facts, and continuity status. File storage is the default. |
| Chroma and reference files | Project-scoped search metadata and vectors alongside the uploaded source files. |
| Redis | Optional cache and older integrations. Durable job control and completed work use SQL and checkpoints. |

See the [database diagram](../README.md#database-relationships) for the primary table relationships.

## Schema migrations

The API applies Alembic migrations on startup. Set `DATABASE_URL` to select PostgreSQL or use the SQLite default. The production overlay sets `NOVEL_BIBLE_STORE=sql`. The first SQL write can seed structured story data from an existing Story Bible file.

| Revision | Change |
| --- | --- |
| `10b3c567b421` | Adopts or creates the baseline schema and adds durable jobs, scene versions, and reference records. |
| `60fc228b6409` | Adds structured SQL Story Bibles and provider usage records. |
| `c14ef981bd20` | Adds workspace preferences. |

Back up existing data before migrating. Use Alembic with the intended environment settings to apply migrations explicitly.

```bash
uv run --locked alembic upgrade head
```

## Scene versions and job recovery

Scene edits and restores check the expected version before writing. A restored scene becomes a new version. Saved facts and summaries record their source scenes. Editing or regenerating a scene can invalidate downstream facts. The recheck replaces derived facts after review while preserving manuscript versions.

One worker owns queue processing on the shared application volume. After a restart, it can resume unfinished work using its existing thread identifier and the last saved checkpoint. Large manuscripts increase checkpoint size because the graph retains completed prose.

## Backups

Back up the application volume, including checkpoints, Chroma data, reference files, file-based Story Bibles, and local exports. The volume contains the SQL database when SQLite is in use. Include a separate database dump with PostgreSQL. See [Storage and recovery](DEPLOYMENT.md#storage-and-recovery) for the backup and restore procedure.

## Related documents

- [Architecture](ARCHITECTURE.md)
- [Deployment](DEPLOYMENT.md)
- [Test and deployment report](TEST_REPORT.md)
