# FetchUp standalone articles

The single replacement scheduler is fetchup-articles.yml: 02:30 and 13:30 UTC,
equivalent to 08:00 and 19:00 IST. GitHub may delay runs. Publication follows
editorial validation, so these are scheduling times, not guaranteed release seconds.

The existing private fetchup-editorial bucket stores policy/articles.json, queued
topics, immutable slot IDs, per-slot summaries, publication receipts, and the
publication-lock.json mutex under articles/. Exact private previews use the
existing UUID/preview.json and revision hash format. No video_jobs are created.

The final WordPress publish boundary checks every page of the authenticated
inventory under a global mutex. Both scheduled and companion posts count toward
two new articles per IST day. Receipts count newly published backdated drafts.
Future Technology posts reserve capacity toward 50. Fifty is the owner's target,
not an AdSense rule or guarantee. Private holds never count as live articles.

Ambiguous WordPress responses retain the publication lock. Reconcile the actual
post ID and exact revision marker before removing a lock. Never blindly retry
creation. The existing model router retries temporary failures within bounds;
failed slots do not bulk-generate catch-up articles. Existing mandatory private
approvals remain in effect. Code lacking execution evidence stays on hold.

Activation order: verify a genuine article publication, pause the existing
FetchUp Daily Articles ChatGPT task, then set scheduler_active true in the private
policy. Until verification succeeds, leave the replacement schedule inactive.

The authenticated Studio /articles page shows summaries and has an immediate
disable button. Shutdown prevents new publication; it does not delete content.

Rollback: disable publication, reconcile any active lock, revert the release
through GitHub, and retain all private receipts/revisions. Re-enable the old
scheduler only after confirming the replacement is inactive.
