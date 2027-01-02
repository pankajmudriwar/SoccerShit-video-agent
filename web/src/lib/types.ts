export type SourceType = "text" | "file";

export type FormatMode = "short_9x16" | "long_16x9";

export type RenderStyle = "auto" | "swiss_studio" | "cinematic_flux";

export type AnimationStyle = "mixed" | "motion_graphics" | "3d_cinematic";

export type RenderMode = "motion_graphics" | "hybrid" | "full_3d";

export type BlenderStyle =
  | "warm_explainer"
  | "industrial_workshop"
  | "dark_tech_studio"
  | "clean_lab";

export type BlenderQuality = "preview" | "standard" | "cinematic";

export interface BlenderShotStatus {
  shot_id: string;
  status: string;
  fallback_used?: boolean;
  error?: string | null;
  contact_thumb_url?: string | null;
  spec_hash?: string | null;
  duration_sec?: number | null;
}

export type PublishMode =
  | "review_before_upload"
  | "auto_unlisted"
  | "auto_public";

export type JobStatus =
  | "queued"
  | "processing"
  | "scripting"
  | "audio"
  | "syncing"
  | "directing"
  | "rendering"
  | "qa_check"
  | "strategizing"
  | "awaiting_review"
  | "uploading"
  | "published"
  | "failed"
  | "cancelled";

export interface VideoJob {
  id: string;
  created_at: string;
  updated_at: string;
  source_type: SourceType;
  raw_text: string | null;
  source_file_path: string | null;
  instructions: string | null;
  watermark_text: string;
  render_style?: RenderStyle;
  publish_mode: PublishMode;
  status: JobStatus;
  progress_percent: number;
  current_step_log: string | null;
  error_message: string | null;
  generated_script: string | null;
  storyboard_json: Record<string, unknown> | null;
  theme_id?: string | null;
  transition_pack?: string | null;
  scene_signature?: string[] | null;
  video_storage_path: string | null;
  video_public_url: string | null;
  thumbnail_public_url: string | null;
  yt_title: string | null;
  yt_description: string | null;
  yt_tags: string[] | null;
  yt_pinned_comment: string | null;
  yt_category_id: string;
  yt_video_id: string | null;
  yt_url: string | null;
  github_run_id?: number | null;
  cancelled_at?: string | null;
}

export interface YouTubeStatus {
  connected: boolean;
  channelId: string | null;
  channelTitle: string | null;
  tokenExpiry: string | null;
  updatedAt: string | null;
  analyticsGranted?: boolean;
  grantedScopes?: string | null;
}

export interface YtVideoInsight {
  youtube_video_id: string;
  video_job_id: string | null;
  title: string;
  published_at: string | null;
  duration_sec: number;
  render_style: string | null;
  views: number;
  engaged_views: number;
  hook_hold_ratio: number;
  estimated_minutes_watched: number;
  avg_view_duration_sec: number;
  avg_view_percentage: number;
  subscribers_gained: number;
  likes: number;
  comments_count: number;
  shares: number;
  synced_at: string;
}

export interface YtStrategyRun {
  id: string;
  created_at: string;
  channel_id: string | null;
  videos_analyzed: number;
  summary_diagnosis: string;
  winning_patterns: string[];
  avoid_patterns: string[];
  best_render_style: string;
  channel_metrics: {
    total_views?: number;
    total_engaged_views?: number;
    avg_hook_hold_pct?: number;
    avg_retention_pct?: number;
    net_subscribers?: number;
    swiss_avg_retention?: number;
    cinematic_avg_retention?: number;
  };
}

export interface LongformPitch {
  title: string;
  format_type:
    | "business_moat_breakdown"
    | "hidden_mechanism_explainer"
    | "industry_clash_showdown"
    | "systemic_shift_documentary";
  target_duration_min: number;
  watch_hour_score: number;
  why_now?: string;
  paradox_hook?: string;
  open_loop_question?: string;
  unspoken_catch?: string;
  hook_paradox?: string;
  open_loop_payoff?: string;
  thumbnail_metric: string;
  thumbnail_circled_word: string;
  act_outline?: string[];
  chapter_outline?: string[];
  source_urls?: string[];
  related_shorts_topics?: string[];
}

export interface YtContentIdea {
  id: string;
  strategy_run_id: string | null;
  created_at: string;
  rank_order: number;
  topic_title: string;
  angle_brief: string;
  why_now: string;
  source_urls: string[];
  recommended_style: RenderStyle;
  hook_options: string[];
  reach_score: number;
  status: string;
  video_job_id: string | null;
}
