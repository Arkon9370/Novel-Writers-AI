export const providers = ["ollama", "openai", "anthropic"] as const;
export type ProviderName = typeof providers[number];
export const roles = ["default", "planning", "writing", "criticism", "classification", "summarization"] as const;
export type Role = typeof roles[number];
export const approvals = ["requirements", "planning", "chapter", "final"] as const;

export interface Preferences {
  mode: "server" | "demo" | "local" | "openai" | "anthropic" | "hybrid";
  models: Partial<Record<ProviderName, string>>;
  routes: Partial<Record<Role, { provider: ProviderName; model: string }>>;
  timeout: number | null;
  context_window: number | null;
  max_output_tokens: number | null;
  temperature: number | null;
  attempts: number | null;
  retry_wait_seconds: number | null;
  max_revision_iterations: number | null;
  overall_threshold: number | null;
  continuity_threshold: number | null;
  quality_gate: "pause" | "flag";
  exact_overlap_words: number | null;
  max_model_requests: number | null;
  max_model_tokens: number | null;
  web_research: boolean;
  chunk_size: number | null;
  chunk_overlap: number | null;
  chapter_count: number;
  scenes_per_chapter: number;
  target_word_count: number;
  approvals: string[];
  demo_revision: boolean;
  autosave: boolean;
  theme: "light" | "dark";
  export_format: "markdown" | "txt" | "docx" | "pdf" | "epub";
}

export interface PreferenceResponse {
  values: Preferences;
  effective_mode: string;
  providers: Record<ProviderName, { configured: boolean; choices: string[]; model: string }>;
  web_research_available: boolean;
}
