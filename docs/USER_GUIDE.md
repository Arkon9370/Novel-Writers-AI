# Writing a novel

1. Create a project with a title, genre, premise and chapter and scene targets. Select the checkpoints you want to review.
2. When planning pauses, inspect the outline and Story Bible. Use Outline to edit requirements or the premise during its review. You can upload and search references before approving the plan.
3. Use the manuscript chapter list to read generated scenes. Approve each review checkpoint to continue.
4. Select a completed scene and edit its prose. Autosave waits briefly after typing. Save scene commits immediately, and Version history shows previous prose and offers restore.
5. Submit a scene revision request to revise that scene through the writing and critique pipeline.
6. Choose an export format and download the current manuscript. Return to the library to reopen or rename projects.

Pause is cooperative and takes effect at a graph node boundary. Cancel or reject ends a generation run. If the API cannot reach a provider or parse its response, the job displays a failure category. See [Troubleshooting](TROUBLESHOOTING.md).

## Edit canon and review continuity

Open **Story Bible** during planning review or after generation finishes. Use **Edit world** to change locations, rules, factions and history. Use **Edit** beside a character to update their profile, relationships and starting knowledge.

When an earlier scene is edited, restored or regenerated, dependent later scenes are marked for review. Their prose and version history stay intact. The timeline, character states and searchable scene summaries stop using pending facts. Select **Recheck continuity** to analyze saved scenes in order with the selected criticism model. A reported conflict stops the review at that scene so you can fix it before checking later scenes.

## Settings

Open **Settings** from any page. Save the settings to apply them, or close the dialog with **Close settings** or Escape and continue editing. Choose the server default, the deterministic demo, local Ollama, online OpenAI or Anthropic, or hybrid routing with a provider and optional model override for each agent role. Discover provider model IDs or enter an ID directly. The server supplies provider credentials and the Ollama endpoint.

Settings also include generation defaults, review checkpoints, revision thresholds, request limits, reference chunking, autosave and export defaults. Use the adjacent sun or moon button to switch themes. A queued job keeps its settings through a pause or restart. Deployment configuration controls database and storage locations, provider credentials, the external research gate and worker concurrency.
