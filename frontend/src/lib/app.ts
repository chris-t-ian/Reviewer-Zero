/** The parts of config/app.yaml the page needs, filled in at build time (vite.config.ts). */
interface AppInfo {
  name: string
  subtitle: string
  headline: string
  legal: { name: string | null; address: string | null; email: string | null }
  feedback: { max_comment_chars: number }
  plan: { max_idea_chars: number; max_change_chars: number }
  novelty: { max_idea_chars: number }
  split: { shuffles: number; min_per_group: number; max_upload_mb: number }
}

declare const __APP__: AppInfo
export const app = __APP__
