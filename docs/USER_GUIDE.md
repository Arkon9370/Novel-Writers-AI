# Writing a novel

Use the browser workspace to create a novel, manage approvals, edit scenes and canon, and export the saved manuscript. The screenshots use fictional demo data. The conflict screenshot shows a saved result from local Ollama.

## Table of contents

1. [Create and approve a novel](#create-and-approve-a-novel)
2. [Manage references](#manage-references)
3. [Edit, restore, and regenerate scenes](#edit-restore-and-regenerate-scenes)
4. [Edit canon and recheck continuity](#edit-canon-and-recheck-continuity)
5. [Monitor work and configure settings](#monitor-work-and-configure-settings)
6. [Export and reopen a manuscript](#export-and-reopen-a-manuscript)
7. [Use the CLI](#use-the-cli)
8. [Related documents](#related-documents)

## Create and approve a novel

1. In the project library, select **New novel**. Enter the title, genre, premise, chapter count, scenes per chapter, and target words. Select the review checkpoints you want. The demo has an optional controlled revision step. [New-novel form](images/02-new-novel.png)
2. Choose **Generate plan**. If you selected **requirements**, open **Outline** to edit the displayed requirements, save, and approve. The job continues to planning. [Requirements review](images/03-requirements-review.png)
3. At **planning**, inspect **Outline** and **Story Bible**. Save any premise edits and approve. Before approving, you can update canon or upload a reference. [Planning review](images/04-planning-review.png)
4. If you enabled **chapter** or **final** review, inspect the available prose and approve the current checkpoint. A chapter approval advances the workflow to its next stage. A final approval lets the job finish. [Chapter review](images/05-chapter-review.png) and [final review](images/06-final-review.png)

![Outline with the generated plan and its pending approval](images/04-planning-review.png)

If a scene still misses its quality target after the last revision, the job pauses and saves the strongest draft with a **Needs attention** mark. The panel shows the scores and the serious findings. Choose **Accept this draft**, enter instructions and choose **Revise again**, or choose **End job**. To let long runs continue without you, open **Settings**, then **Generation**, and choose **Keep the best draft and flag it**.

If generation fails, the panel shows the cause, also after you reopen the novel. Fix the cause and choose **Retry** to continue from the last saved step.

The job panel shows the current stage. A completed job leaves the manuscript available for editing and export.

## Manage references

1. Open **References**, choose a supported file, and select **Upload reference**. Supported formats are TXT, Markdown, PDF, DOCX, and EPUB. PDF ingestion requires extractable text. [Reference upload](images/15-reference-upload.png)
2. Wait for indexing, enter terms in **Search references**, and choose **Search**. Results show matching passages. Search matches words as soon as the upload finishes. Matching by meaning follows once background indexing completes. [Reference search](images/16-reference-search.png)
3. Use **Reindex** to retry indexing or **Delete reference** to remove a file and its index entries.

![Indexed demo reference and search result in the reference library](images/16-reference-search.png)

## Edit, restore, and regenerate scenes

1. Open **Manuscript** and select a scene. Edit **Scene prose** and choose **Save scene**. With **Autosave** enabled, the workspace saves after a brief pause. The app asks before it discards unsaved edits. A successful save creates a new scene version. [Manuscript editor](images/07-manuscript-editor.png)
2. Open **Version history** and expand an older version to compare it with the current scene. Choose **Restore as a new version** to bring back that prose while retaining history. [Version history](images/08-version-history.png)
3. For an AI revision, save any draft edits and write a **Scene revision request**. Choose **Regenerate this scene**. The job targets the selected scene and the workspace reloads its saved result. [Targeted revision](images/09-targeted-revision.png)

![Historical version expanded with its comparison to the current scene](images/08-version-history.png)

## Edit canon and recheck continuity

1. During planning review or after generation, open **Story Bible**. Choose **Edit world** to change locations, rules, factions, or history. Choose **Edit** next to a character to change their profile, relationships, or starting knowledge. Save the edit. [World editor](images/10-edit-world.png) and [character editor](images/11-edit-character.png)
2. A canon edit or an edit to earlier prose can make later scenes depend on stale facts. These scenes are marked **Needs review**, and their prose and version history are preserved. Affected facts are withdrawn from the derived timeline and index. [Pending review](images/12-continuity-pending.png)
3. After generation, select **Recheck continuity**. The configured criticism model reviews saved prose in order. It checks sentences that name the character, and sentences that refer to the character with a pronoun when the profile settles which pronoun applies. If it reports a conflict, the review stops there and leaves affected later scenes pending. [Conflict with downstream scenes pending](images/13-continuity-conflict.png)
4. Correct the contradictory prose or canon, save, and run the recheck again. When the review succeeds, the pending list clears and the timeline uses the reviewed facts. [Cleared continuity review](images/14-continuity-cleared.png)

![Story Bible with one proven continuity conflict and five later scenes pending](images/13-continuity-conflict.png)

## Monitor work and configure settings

1. Open **Agent activity** to see recorded generation and review steps. The job panel provides the available actions. Pause or cancellation takes effect at a graph node boundary. Resume continues a paused job. Rejecting a checkpoint ends that run. [Agent activity](images/17-agent-activity.png)
2. Open **Settings** and choose **Models**. Select server default, deterministic demo, local Ollama, a configured online provider, or hybrid routing. Enter a model ID or use model discovery. Hybrid lets you choose a provider and model per agent role. [Model selection](images/18-model-routing.png) and [per-agent routes](images/21-agent-routing.png)
3. In **Generation**, choose manuscript targets, review stages, revision thresholds, and reference chunking. Expand **Manuscript defaults** for autosave and default export format. Select **Save settings** to apply the choices to new jobs. A queued job keeps its existing preference snapshot. [Generation settings](images/19-generation-settings.png)
4. Close the overlay with **Close settings** or Escape. The adjacent theme control switches between light and dark. Provider credentials and deployment configuration remain on the server. [Configuration](../README.md#configuration)

![Hybrid settings showing provider and model overrides for individual agent roles](images/21-agent-routing.png)

## Export and reopen a manuscript

1. Choose Markdown, TXT, DOCX, PDF, or EPUB from **Export format**. Select **Export**. The browser downloads the current saved manuscript in the selected format. [Export controls](images/20-export.png)
2. Select **Novel Writers** to return to the library. Find the project by name and reopen it. The library also offers project rename and deletion. Deletion removes workspace data for that project. [Project library](images/01-project-library.png) and [data retention](SECURITY.md#data-and-retention)

![Completed manuscript with EPUB selected in the export controls](images/20-export.png)

## Use the CLI

1. Set the demo mode and choose a separate data directory.

   ```bash
   export NOVEL_LLM_MODE=demo NOVEL_DATA_DIR="$PWD/data/cli"
   uv run --locked novelwriter doctor
   ```

2. Create a project and generate the demo novel. The first command returns a project identifier. The second returns a novel identifier and a job identifier.

   ```bash
   project=$(uv run --locked novelwriter create "The City of Forgotten Memories" |
     uv run --locked python -c 'import json, sys; print(json.load(sys.stdin)["project_id"])')
   uv run --locked novelwriter generate "$project" \
     --title "The City of Forgotten Memories" \
     --prompt "A young archivist discovers that the memories of an entire city have been deliberately altered." \
     --chapters 3 --scenes 2
   ```

3. Replace `JOB_ID` and `NOVEL_ID` with the identifiers returned by the CLI. Inspect the job and export the manuscript. When a job was started with `--review` and is awaiting approval, use the middle command to advance it.

   ```bash
   uv run --locked novelwriter status JOB_ID
   uv run --locked novelwriter resume JOB_ID --approve
   uv run --locked novelwriter export NOVEL_ID manuscript.epub
   ```

The verified demo CLI run generated six scenes and produced an EPUB whose archive passed an integrity check. [Test report](TEST_REPORT.md)

## Related documents

- [README and setup](../README.md)
- [Troubleshooting](TROUBLESHOOTING.md)
- [API and MCP](API.md)
