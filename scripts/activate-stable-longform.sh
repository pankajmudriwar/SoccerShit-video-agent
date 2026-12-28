#!/usr/bin/env bash
# Switch only the ephemeral long-form Actions runner back to the last confirmed
# successful split-screen render. Never run this in the Shorts/website workflows.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
readonly baseline=c3487d0cf594329ade9f4b4071e45dc71cc109a3
if ! git cat-file -e "${baseline}^{commit}" 2>/dev/null; then
  git fetch --no-tags --depth=1 origin "$baseline"
fi
test "$(git rev-parse "${baseline}^{commit}")" = "$baseline"
# Restore the producer, scene compiler/visuals, timeline and matching QA from
# the verified Dec 24 engine. Shared release policy, article publisher, job
# dispatcher, Shorts and website sources in the deployed branch remain current.
git restore --source="$baseline" --worktree -- \
  worker/longform_pipeline.py worker/longform_director.py \
  worker/longform_audio.py worker/longform_illustrations.py \
  worker/longform_motion.py worker/longform_progression.py \
  worker/longform_qa.py worker/longform_toolkit.py \
  worker/fetchup_motion.py \
  remotion/src/InsiderForceLongform.tsx remotion/src/IllustratedStory.tsx \
  remotion/src/fetchup.js remotion/src/theme.ts remotion/src/types.ts
# Keep the later shared metadata preflight entry point, but validate against
# the matching historical renderer schema (not the incompatible semantic plan).
cat >> remotion/src/types.ts <<'TS'

export function compositionMetadata(props:LongformProps) {
  PropsSchema.parse(props);
  for (const key of ['fps','width','height','durationInFrames'] as const) {
    if (props[key]!==undefined && (!Number.isInteger(props[key]) || props[key]<=0))
      throw new Error("Invalid composition configuration: "+key);
  }
  return {fps:props.fps??24,width:props.width??1920,height:props.height??1080,durationInFrames:props.durationInFrames};
}
TS
# The current finalizer reads this diagnostic file on failure; preserve the
# newer operational reporting while leaving the restored renderer unchanged.
python3 - <<'PY'
from pathlib import Path
p = Path("worker/longform_pipeline.py")
text = p.read_text()
needle = '        print(traceback.format_exc())\n        if "QA Gate Failed" not in str(exc):'
replacement = '''        print(traceback.format_exc())
        Path("longform_failure.txt").write_text(
            f"{type(exc).__name__}: {str(exc)[:500]}", encoding="utf-8")
        if is_job_cancelled(sb, args.job_id):
            return 1
        if "QA Gate Failed" not in str(exc):'''
assert text.count(needle) == 1, "unexpected baseline error handler"
p.write_text(text.replace(needle, replacement))
PY
printf 'Activated stable split-screen long-form renderer %s (successful workflow 51488655171)\n' "$baseline"
