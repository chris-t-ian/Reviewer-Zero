/** The parts of config/app.yaml the page needs, filled in at build time (vite.config.ts). */
interface AppInfo {
  name: string
  subtitle: string
  headline: string
  feedback: { max_comment_chars: number }
  split: { shuffles: number; min_per_group: number; max_upload_mb: number }
}

declare const __APP__: AppInfo
export const app = __APP__
