# Test and deployment report

This report records executed checks and their scope. Historical runs are kept separate from the current documentation audit.

## Table of contents

1. [December 23 quality and recovery review](#december-23-quality-and-recovery-review)
2. [December 10 documentation audit](#december-10-documentation-audit)
3. [December 4 baseline results](#december-4-baseline-results)
4. [Reproduction](#reproduction)
5. [Demonstration scope](#demonstration-scope)
6. [Story Bible, continuity and settings follow-up](#story-bible-continuity-and-settings-follow-up)
7. [Local Ollama generation and continuity](#local-ollama-generation-and-continuity)
8. [Downstream status after a confirmed contradiction](#downstream-status-after-a-confirmed-contradiction)
9. [Related documents](#related-documents)

The December 4 baseline ran on Ubuntu under WSL 2. Python 3.12.16, uv 0.13.12, Node 22.22.1 and npm 9.2.0 were used. For the final integration run, Redis 8.0.5 and PostgreSQL 18 were started in isolated workspace-local environments.

## December 23 quality and recovery review

| Check | Result |
| --- | --- |
| Backend suite | 90 tests passed and 6 were skipped: 5 need Redis, and 1 is the opt-in live Ollama test. The files ran in three parallel groups. |
| Live continuity recheck | An edited canon said the protagonist works one-handed, and the scene said "She clapped both hands over her eyes". The first recheck missed it and flagged an unrelated sentence. After the pairing fix, the repeat recheck cited the right fact and sentence. |
| Chromium | Four scenarios passed: the two existing ones, a quality review with an unsaved-edit warning, and a failed generation that was reopened and retried. |
| Static checks and build | Ruff, ESLint, TypeScript, and the Next.js production build passed. |
| Database upgrade | A scene stored before the `quality_status` column kept its prose through the migration, and Alembic found no difference from the models. |
| Accuracy | Contradiction detection and reference search were measured on held-out cases. [Results](evaluation/accuracy.md) |
| PDF export | A manuscript mixing Latin, Japanese, Hindi, Cyrillic, and Arabic rendered every character. |
| Dependencies | `npm audit` found zero advisories after a semver update. ChromaDB 1.5.9, orjson 3.13.0, and Pillow 13.0.0 still have listed advisories and were the newest releases. |
| Not verified | Container images, the PyInstaller package with the new search model, hosted providers, and the Redis and PostgreSQL paths. |

A two-chapter, four-scene novel was generated through the browser with local `qwen2.5:3b`. The quality review held the first scene at 3 of 10. After author revisions it reached 4.5 and was accepted. Ollama was then stopped during the second scene. After a reload the workspace showed the cause, and **Retry** continued from the saved scene. A later writer reply was cut off at the output limit twice and failed the job. Cut-off replies are now requested again, and a second retry finished the novel. No scene reached the 7 of 10 target with this model. It also left a sound in a scene about a deaf character after an explicit instruction, and the contradiction check did not flag that sentence. Use a stronger model for prose you intend to keep.

## December 10 documentation audit

| Check | Result |
| --- | --- |
| Backend suite | 54 passed. Five Redis-dependent tests and the opt-in live Ollama test skipped in this run. |
| Redis-dependent tests | All five passed when rerun separately with a disposable local Redis 8.0.5 service. |
| Chromium | Both acceptance scenarios passed. The documentation captures were validated at 1440 by 900 pixels. |
| Static checks and build | Ruff, the uv lock and offline environment checks, ESLint, TypeScript, and the Next.js production build passed. |
| CLI and evaluation | The demo CLI doctor passed. The documented CLI generated the demo and produced a valid EPUB archive. All six deterministic benchmark tasks passed. |
| Compose | Demo and production overlay configuration checks passed. No fresh images were built. |
| Platforms | Ubuntu under WSL 2 using Python 3.12.16, uv 0.13.12, Node.js 22.22.1, and npm 9.2.0. Native macOS, standalone Linux, and Windows Docker Desktop are **To be confirmed**. |

## December 4 baseline results

| Check | Executed result |
|---|---|
| Original backend baseline | 40 passed, 5 skipped because Redis was unavailable at baseline. |
| Final backend suite with Redis | **51 passed, 0 failed, 0 skipped** in 91.09 seconds. Selected core modules had **81% statement coverage**. |
| PostgreSQL acceptance with SQL Story Bible | **1 passed** in 25.76 seconds. |
| Chromium acceptance | **1 passed** in 22.9 seconds. |
| Python static checks | Ruff passed and the uv lock check passed. |
| Frontend static checks | ESLint, TypeScript and the Next.js 16.5.0 production build passed. |
| Browser observation | The built application was opened in Orca with the three-chapter demo, and the captured console contained zero entries. |
| CLI | Doctor passed for SQL migrations, Chroma, writable directories, demo provider and four MCP servers. The CLI generated six scenes and exported an EPUB whose archive passed an integrity check. |
| Evaluation | 6 of 6 deterministic tasks passed. Reports include measured model and MCP calls, dataset hash and execution mode. [Markdown](evaluation/deterministic.md) [JSON](evaluation/deterministic.json) |
| Dependency checks | npm audit found zero advisories in the final frontend lock. pip-audit found five entries for four unique ChromaDB 1.5.9 advisories and listed no fixed version. [Upstream tracking](https://github.com/chroma-core/chroma/issues/7909) |
| Compose | Demo and production overlay configurations passed `config --quiet`. A demo build/start attempt could not connect to a daemon. A workspace-local rootless engine attempt stopped at WSL UID mapping with `Operation not permitted`. |
| Hosted deployment and live cloud models | Unverified. The local Ollama result is recorded below. |

## Reproduction

```bash
uv sync --locked
uv run --locked ruff check .
uv run --locked pytest --cov=agents --cov=apps --cov=graph --cov=memory --cov=llm --cov=exporters --cov=ingestion --cov=mcp_servers --cov-report=term-missing -q
NOVEL_TEST_POSTGRES=1 uv run --locked pytest -q tests/test_demo_acceptance.py
npm --prefix apps/frontend run lint
npm --prefix apps/frontend run build
npm --prefix apps/frontend run typecheck
npm --prefix apps/frontend run test:e2e
uv run --locked novelwriter doctor
uv run --locked novelwriter benchmark
docker compose --profile demo config --quiet
docker compose --profile demo up --build -d
```

The PostgreSQL command requires a disposable `DATABASE_URL`. Browser tests require Chromium installed through Playwright. Redis tests require an isolated listener at localhost port 6379. For container and real-provider configuration, see [Deployment](DEPLOYMENT.md).

## Demonstration scope

The archivist acceptance scenario exercised structured specification and outline edits, distinct characters, world rules, reference indexing and search, streamed progress, the controlled revision loop, approval, pause, worker and API restarts, manual edits, targeted regeneration, unrelated scene version preservation, and validation of all five exports. It reopened persisted data before testing reference and project deletion on the isolated fixture.

The deterministic benchmark validates routing, persistence and reporting. Its synthetic quality scores do not measure live-model quality. Chroma runs as an embedded index and its standalone HTTP server is outside the application topology. Current coverage validates the single-host path and does not substitute for hosted load and recovery testing.

## Story Bible, continuity and settings follow-up

The expanded backend suite passed 52 tests with 81% statement coverage across the measured modules. After tightening the upstream continuity guard, the focused SQLite/API suite passed 7 tests and the isolated PostgreSQL acceptance scenario passed. Chromium passed both workspace scenarios, including draft preservation when closing Settings and the continuity recheck after an earlier scene edit. Frontend lint, TypeScript and the production build passed.

Browser tests ran in deterministic mode. Tests also verified per-owner settings, hybrid routing configuration and an immutable preference snapshot for queued jobs. Live provider model discovery requires a reachable Ollama server or configured cloud credentials.

## Local Ollama generation and continuity

Ollama 0.40.21 running `qwen2.5:1.5b` on CPU generated a chapter with two distinct scenes. The application recorded 21 completed model calls and 6,412 output tokens for generation. The original smoke test reached its 10-minute deadline during the last scene's quality check. The embedded worker resumed the same job from its checkpoint and completed the chapter. The opt-in test now allows 20 minutes per job.

Editing scene one marked both scenes for review. The first live recheck surfaced ordinary scene details as contradictions. After requiring quotes from both the established story and the saved scene for each contradiction, a repeat recheck used two Ollama calls, rebuilt the timeline and marked both scenes current. It preserved all saved prose and both scene versions, including the edit to scene one. The Chromium workspace tests also passed for the adjacent theme toggle, theme persistence after reload and draft preservation when closing Settings.

## Downstream status after a confirmed contradiction

On an isolated copy of the Ollama manuscript, the Story Bible established that the harbor ledger had a red cover. An edit to scene one said its cover was blue. The real `qwen2.5:1.5b` recheck cited both passages, marked scene one `conflict`, and stopped after reviewing one scene. Scene two stayed `needs_review` at version 1 with identical prose. Removing the change to the cover color and rechecking marked both scenes `current`. The compatible silver-ribbon detail remained in scene one throughout.

The reviewer checks candidate passages for a contradiction before extracting facts for the timeline. In the earlier CPU trials, the 1.5B model missed a separate contradiction about the library's smoking policy, and the 3B model hit a request timeout.

### Smoking-policy recheck with Qwen 2.5 3B

The GPU-backed `qwen2.5:3b` run completed the original smoking-policy case on an isolated manuscript copy. The first pass recognized the contradiction but paraphrased the canon, so the verification code rejected its evidence. After instructing verification to quote both sources verbatim, the model cited the established no-smoking policy and the scene's claim that the harbor library had no smoking ban. The completed job recorded two calls to the local 3B model, marked scene one `conflict`, and stopped after reviewing that scene. Scene two stayed `needs_review` at version 1 with identical prose. The recheck preserved the edited prose and version of scene one as well.

The ledger regression also passed again with `qwen2.5:1.5b`. Removing the ledger contradiction returned both scenes to `current`.

On the same smoking-policy test copy, scene one was corrected to say that smoking was prohibited throughout the library. The follow-up recheck completed seven local `qwen2.5:3b` calls, reviewed both scenes, and recorded `current` with no findings for scene one at version 6 and scene two at version 1. Scene two's prose and version stayed the same, and the Story Bible's no-smoking rule remained in place.

### Character edits and downstream continuity

The character endpoint changed Mara's appearance to long, straight hair. The saved first scene described short, curly hair. Saving only the character profile flagged the manuscript for review and preserved its prose and versions. The initial live review missed the conflict. A diagnostic run showed that the model could name the right fact in its explanation while selecting a different source identifier. The reviewer now checks the character facts explicitly and verifies the source pairs mentioned in the explanation as well as the selected pair.

The local `qwen2.5:3b` recheck flagged scene one using the edited character profile and the original prose as evidence. A copy of the manuscript seeded with four additional downstream scenes confirmed that the recheck stopped after scene one, all five later scenes stayed `needs_review`, and all six scenes kept the same prose and versions. The smoking-policy regression also passed. Separate trials with Arin's background in the six-scene demo produced a wrong citation or missed the contradiction, so the result confirms downstream blocking for the verified Mara finding.

### Arin's background contradictions

The original six-scene demo reproduced the missed conflict. The general review cleared all six scenes after a profile edit said Arin had never been an archivist, although the first scene called him one. The reviewer now directly compares relevant background passages with scene passages that name the character before scanning the rest of the canon. It still requires source quotes before recording a conflict.

Local `qwen2.5:3b` then confirmed both the occupation contradiction and a separate background edit denying that Arin traced the duplicate ledger entry. In each isolated run the job cited the edited background and the first scene, stopped after reviewing scene one, left all five later scenes `needs_review`, and preserved the prose and versions of all six scenes. The smoking-policy regression passed again. The focused provider and demo acceptance suites passed 14 tests.

Restoring Arin's original junior-archivist background in the occupation test copy cleared all six scenes. The saved recovery job recorded 14 completed local `qwen2.5:3b` calls, reviewed six scenes, and reported no conflicts. All six scenes had status `current` at version 1 with empty findings. The saved prose and versions matched the original six-scene manuscript.

The recovery was repeated on December 10, 2026 with the separate ledger-entry test copy and the same local model. It also recorded 14 completed model calls and returned all six scenes to `current` with no findings. Scene prose, versions, and world rules remained unchanged in both copies.

## Related documents

- [Testing](TESTING.md)
- [Progress](PROGRESS.md)
- [Deterministic evaluation results](evaluation/deterministic.md)
- [Deployment](DEPLOYMENT.md)
