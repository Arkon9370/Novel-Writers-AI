# Database and recovery

Alembic runs at API startup. `uv run --locked alembic upgrade head` applies the same migrations explicitly. The initial migration adopts existing tables and adds generation jobs, scene versions and reference rows. The next revision adds model request accounting and structured Story Bible storage. Back up a legacy database before upgrading.

SQLite is the default SQL backend and PostgreSQL is the deployment backend. Set `NOVEL_BIBLE_STORE=sql` to use PostgreSQL-backed Story Bible data for API novels. When migrating from file-based Story Bibles, the first SQL write seeds from the existing file. Keep the source files for the backup retention period.

A single worker owns the queue on each shared data volume. SQL holds the job status, active-generation uniqueness, scene versions and provider usage. The worker resumes a process-interrupted job using its existing thread ID and last graph checkpoint. Manual edits and restores use compare-and-set scene versions. Approved chapter facts are recorded alongside their source scenes. Editing or regenerating a scene replaces its indexed summary and recorded events.

The data volume holds the SQLite database in demo mode, checkpoint database, Chroma index, raw reference documents, optional Story Bible files and CLI Markdown exports. Redis is available for ancillary caching and existing integrations. Job control and completed work use SQL and the checkpoint database.

Long manuscripts still increase checkpoint payload size. Narrative dependency analysis and full downstream propagation of revised facts remain open.
