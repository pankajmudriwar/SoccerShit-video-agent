export type SourceType = "text" | "file";

export type RenderStyle = "auto" | "swiss_studio" | "cinematic_flux";

export type PublishMode =
  | "review_before_upload"
  | "auto_unlisted"
  | "auto_public";

export type JobStatus =
  | "queued"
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
  | "failed";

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
}

export interface YouTubeStatus {
  connected: boolean;
  channelId: string | null;
  channelTitle: string | null;
  tokenExpiry: string | null;
  updatedAt: string | null;
}
