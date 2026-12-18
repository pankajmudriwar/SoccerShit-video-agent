"""Rank practical OpenStack Daily stories using measured, in-domain channel history."""
import re
from collections import defaultdict
from urllib.parse import urlsplit

TOPICS = {
    "Cloud & operations": r"openstack|kubernetes|k8s|cloud|aws|azure|gcp|docker|containers?|devops|linux|servers?|hosting|self.host\w*|infrastructure|deploy\w*|terraform|raspberry pi|vps",
    "Developer tools": r"github|git|open.source|repos?|repositories|developers?|coding|code|debug\w*|programming|software|api[s]?|cli|sql\w*|databases?|postgres\w*|python|javascript|typescript|rust|saas|backend\w*|frontend\w*|terminal|web apps?",
    "AI workflows": r"ai agents?|coding agents?|agentic|llms?|local ai|ai tools?|ai models?|inference|mcp|rag|ollama|n8n|automat\w*|workflows?|chatgpt|claude|copilot",
    "Security": r"cybersecurity|security|ssh|passkeys?|passwords?|vulnerabilit\w*|cve|patch\w*|encryption|privacy|auth|authentication|authorization|oauth|backups?",
}
EXCLUDE = re.compile(r"\b(rbi|sensex|nifty|stock market|personal finance|mortgages?|loans?|wealth|crypto trading|medical|ct scans?|diagnosis|celebrity|elections?|football|recipes?|food|wildlife|real estate|travel agents?|trading bots?|video games?|sports betting)\b", re.I)
ACTION = re.compile(r"\b(debug|fix|build|find|test|compare|deploy|trace|reduce|replace|save|run|detect|protect|avoid|restore|inspect|monitor|migrate|install|measure|automate|troubleshoot|verify)\w*\b", re.I)


def topic(text):
    if EXCLUDE.search(text):
        return None
    counts = {k: len(re.findall(r"\b(?:" + v + r")\b", text, re.I)) for k, v in TOPICS.items()}
    best = max(counts, key=counts.get)
    return best if counts[best] else None


def audience_profile(rows):
    # Shrink toward 55% with 100 prior views. Limit any single viral or looped clip.
    samples = defaultdict(list)
    for row in rows:
        group = topic(row.get("title") or "")
        n = min(200, int(row.get("engaged_views") or 0))
        apv = min(100, float(row.get("avg_view_percentage") or 0))
        if group and n >= 10 and apv > 0 and 0 < int(row.get("duration_sec") or 0) <= 180:
            samples[group].append((n, apv))
    return {
        group: round((5500 + sum(n * p for n, p in values)) / (100 + sum(n for n, _ in values)), 1)
        for group, values in samples.items()
    }


def ranked_candidates(ideas, signals, profile):
    """Require a supplied URL and compatible evidence. Keep the model vote small."""
    sources = {}
    for item in signals:
        url = (item.get("url") or "").strip()
        if url.startswith("https://"):
            sources[url] = " ".join(item.get(k) or "" for k in ("title", "name", "description"))
    for idea in ideas:
        title = idea.get("topic_title") or idea.get("title") or ""
        brief = idea.get("angle_brief") or idea.get("paradox_hook") or ""
        group = topic(title) or topic(brief)
        if not group or EXCLUDE.search(title + " " + brief):
            continue
        tokens = set(re.findall(r"[a-z0-9]{4,}|\b(?:aws|gcp|k8s|n8n|ssh|mcp|git|sql|rag|cli|api)\b", (title + " " + brief).lower()))
        tokens -= set("with this that have your from will what when using into about just more than these open source tools tool github software free best latest code developer developers without first every make faster build guide news".split())
        urls = []
        for url in idea.get("source_urls") or []:
            if url not in sources or EXCLUDE.search(sources[url]):
                continue
            evidence = sources[url] + " " + urlsplit(url).path
            if tokens.intersection(re.findall(r"[a-z0-9]{4,}|\b(?:aws|gcp|k8s|n8n|ssh|mcp|git|sql|rag|cli|api)\b", evidence.lower())):
                urls.append(url)
        if not urls:
            continue
        action = ACTION.search(title + " " + brief)
        model = idea.get("reach_score") or idea.get("watch_hour_score") or 0
        score = round(39 + profile.get(group, 55) * .4 + (15 if action else 0)
                      + (5 if topic(title) else 0) + model * .1)
        yield group, min(100, score), list(dict.fromkeys(urls)), idea
