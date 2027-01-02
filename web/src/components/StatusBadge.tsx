import type { JobStatus } from "@/lib/types";

const STATUS_META: Record<
  JobStatus,
  { label: string; badgeClass: string }
> = {
  queued: {
    label: "Queued",
    badgeClass: "bg-neutral-100 text-neutral-700 border-neutral-300",
  },
  scripting: {
    label: "Scripting",
    badgeClass: "bg-indigo-50 text-[#4338CA] border-indigo-200",
  },
  audio: {
    label: "Voiceover",
    badgeClass: "bg-indigo-50 text-[#4338CA] border-indigo-200",
  },
  syncing: {
    label: "Syncing",
    badgeClass: "bg-indigo-50 text-[#4338CA] border-indigo-200",
  },
  directing: {
    label: "Directing",
    badgeClass: "bg-orange-50 text-[#C2410C] border-orange-200",
  },
  rendering: {
    label: "Rendering",
    badgeClass: "bg-orange-50 text-[#C2410C] border-orange-200",
  },
  processing: {
    label: "Processing",
    badgeClass: "bg-indigo-50 text-[#4338CA] border-indigo-200",
  },
  qa_check: {
    label: "QA Check",
    badgeClass: "bg-amber-50 text-amber-800 border-amber-200",
  },
  strategizing: {
    label: "Strategist",
    badgeClass: "bg-indigo-50 text-[#4338CA] border-indigo-200",
  },
  awaiting_review: {
    label: "Ready to Review",
    badgeClass: "bg-emerald-50 text-[#047857] border-emerald-300",
  },
  uploading: {
    label: "Uploading",
    badgeClass: "bg-orange-50 text-[#C2410C] border-orange-200",
  },
  published: {
    label: "Published",
    badgeClass: "bg-[#111111] text-white border-[#111111]",
  },
  failed: {
    label: "Failed",
    badgeClass: "bg-[#FEE2E2] text-[#991B1B] border-red-300",
  },
  cancelled: {
    label: "Cancelled",
    badgeClass: "bg-neutral-100 text-neutral-600 border-neutral-300",
  },
};

export function StatusBadge({ status }: { status: JobStatus }) {
  const meta = STATUS_META[status] || STATUS_META.queued;
  return (
    <span
      className={`inline-flex shrink-0 items-center whitespace-nowrap rounded-full border px-3 py-1 text-xs font-extrabold tracking-tight ${meta.badgeClass}`}
    >
      {meta.label}
    </span>
  );
}
