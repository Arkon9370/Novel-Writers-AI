import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

const data = mkdtempSync(join(tmpdir(), "novel-browser-"));

export default defineConfig({
  testDir: "./tests",
  timeout: 90_000,
  workers: 1,
  use: { baseURL: "http://127.0.0.1:3300", browserName: "chromium", actionTimeout: 15_000, trace: "retain-on-failure" },
  webServer: [
    {
      cwd: "../..",
      command: "uv run --locked uvicorn apps.api.main:app --host 127.0.0.1 --port 8300",
      url: "http://127.0.0.1:8300/ready",
      env: { NOVEL_LLM_MODE: "demo", NOVEL_WORKER_MODE: "embedded", NOVEL_DATA_DIR: data, DATABASE_URL: "", NOVEL_AUTH_SECRET: "" },
    },
    {
      command: "npm run dev -- --hostname 127.0.0.1 --port 3300",
      url: "http://127.0.0.1:3300",
      env: { API_INTERNAL_URL: "http://127.0.0.1:8300", NEXT_TELEMETRY_DISABLED: "1" },
    },
  ],
});
