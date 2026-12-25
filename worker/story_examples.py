"""Reusable, source-checked demonstrations for gaps in live news coverage."""
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import requests

# Each outline is a concrete decision, mechanism, comparison, caveat and resolution.
EXAMPLES = [
    ("https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax",
     "cancel-in-progress", "GitHub Actions concurrency", "Stop paying for stale GitHub Actions runs from AI agents",
     "Why AI agents burn GitHub Actions minutes on old code",
     "Three pushes. Which test run still matters?", "Which jobs are safe to cancel?",
     "Stale builds", [
         "Show a pull request getting three rapid updates while the first test is running.",
         "Identify the commits and highlight the obsolete test results.",
         "Trace a concurrency group scoped to the workflow and pull request.",
         "Contrast queued tests with cancel-in-progress enabled for disposable checks.",
         "Never cancel a deployment blindly. Cancellation cannot undo external changes.",
         "Return to the latest commit and verify its check completed. Avoid invented savings."]),
    ("https://code.claude.com/docs/en/costs", "context", "Claude Code token costs",
     "Cut Claude Code token costs between unrelated tasks",
     "Why a small Claude Code fix can carry a big context bill",
     "A typo fix after a long debugging session. Why is all that history still here?",
     "Which details should survive the next task?", "Old context", [
         "Show a long debugging thread followed by an unrelated typo fix.",
         "Separate instructions, file contents and tool output in the context window.",
         "Distinguish context size from actual billable usage. Pricing depends on plan and caching.",
         "Compare continuing the session with starting a fresh one for the unrelated task.",
         "Starting over discards useful details when the tasks depend on each other.",
         "Keep a short handoff for related work. Compare the scopes without inventing token counts."]),
    ("https://docs.ollama.com/context-length", "memory", "Ollama local AI context length",
     "Why local AI can run out of memory on a longer chat",
     "The hidden memory cost of a longer chat with local AI",
     "The model fits. Then the chat gets longer.", "What else needs memory besides the model?",
     "Memory limit", [
         "Open two illustrated chats with the same local model and different context settings.",
         "Separate model weights from the working memory needed for context.",
         "Trace the context window through one follow-up question in Ollama.",
         "Compare a short prompt with a document-heavy request needing more context.",
         "Increasing the context window can require more memory. A short window can lose important details.",
         "Match the window to the task and available hardware. No invented measurements."]),
    ("https://www.libreoffice.org/discover/what-is-libreoffice/", "microsoft",
     "LibreOffice Microsoft Office open source alternative",
     "Can free open-source LibreOffice replace Microsoft Office for your team?",
     "Before you replace Microsoft Office with free software, test one file",
     "Your document opens. Did the layout survive?", "What would block a team from switching?",
     "Same file?", [
         "A team considers dropping a paid office subscription for open-source software.",
         "Trace a sample document from its author to a reviewer using LibreOffice.",
         "Separate support for opening a format from perfect rendering fidelity.",
         "Compare page breaks, fonts and tables, then reopen an exported copy in the original editor.",
         "A single document cannot establish compatibility with every workflow.",
         "Pilot representative files first. Do not pretend a compatibility check was performed."]),
    ("https://fidoalliance.org/passkeys/", "passkey",
     "FIDO Passkeys vs passwords account takeover",
     "Why passkeys stop phishing attacks that defeat SMS two-factor codes",
     "The Hidden Hardware Trick Inside Every Passkey Login",
     "Two identical login screens. Only one triggers your phone's secure enclave.",
     "Why can a fake site never replay a passkey signature?", "Phish-proof", [
         "Open on a convincing fake login screen requesting a six-digit SMS code.",
         "Show why OTP codes travel safely to attackers while cryptographic passkeys check the origin domain.",
         "Trace the WebAuthn challenge-response inside the device TPM or Secure Enclave.",
         "Compare SMS 2FA, authenticator apps, and hardware-bound passkeys under phishing attack.",
         "Recovery and cross-ecosystem syncing still create lock-in tradeoffs if backups aren't set up.",
         "Audit which critical accounts already support FIDO passkeys and test recovery first."]),
    ("https://www.cloudflare.com/learning/cdn/what-is-bgp/", "bgp",
     "Cloudflare BGP internet routing outages",
     "How one misconfigured BGP update can knock major apps offline worldwide",
     "Why One Bad Routing Table Can Take Down Half The Internet",
     "Zero cables were cut. Yet millions of users hit connection timeouts at once.",
     "How does a single network announcement hijack global traffic?", "Global outage", [
         "Show millions of app requests timing out while servers inside data centers remain healthy.",
         "Explain Border Gateway Protocol as the internet's trust-based highway sign system.",
         "Trace how an unintended route leak pulls traffic into a blackhole or congested link.",
         "Contrast legacy unauthenticated announcements with RPKI cryptographic route validation.",
         "Even automated safety filters cannot undo cascading retry storms immediately.",
         "Inspect multi-region failover and DNS TTLs before relying on a single edge provider."]),
]


def verified_examples(longform=False):
    def check(row):
        url, term = row[:2]
        try:
            res = requests.get(url, timeout=6)
            return (res.ok and urlsplit(res.url).hostname == urlsplit(url).hostname
                    and term in res.text.lower())
        except requests.RequestException:
            return False

    sources, pitches = [], []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for row, valid in zip(EXAMPLES, pool.map(check, EXAMPLES)):
            if not valid:
                continue
            url, _, name, short, long, hook, question, badge, acts = row
            sources.append(dict(title=name, url=url))
            if longform:
                pitches.append(dict(title=long, source_urls=[url], format_type="hidden_mechanism_explainer",
                                    paradox_hook=hook, open_loop_question=question, unspoken_catch=acts[4],
                                    act_outline=acts, thumbnail_metric=badge, thumbnail_circled_word=badge.split()[0].upper(),
                                    target_duration_min=6, watch_hour_score=65, related_shorts_topics=[]))
            else:
                pitches.append(dict(topic_title=short, source_urls=[url], reach_score=65,
                                    hook_options=[hook, question, short], why_now="Documentation",
                                    angle_brief=" ".join(acts)))
    return sources, pitches
