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
    if re.search(r"\b(?:security|cybersecurity|breach|hijacked|vulnerabilit\w*|cve|data leak|supply chain attack)\b", text, re.I):
        return "Security"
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
        action = ACTION.search(title)
        model = idea.get("reach_score") or idea.get("watch_hour_score") or 0
        score = round(35 + profile.get(group, 55) * .4 + (15 if action else 0)
                      + (5 if topic(title) else 0) + model * .1)
        yield group, min(100, score), list(dict.fromkeys(urls)), idea


# Stable primary sources for practical demonstrations. Never describe these as breaking news.
GUIDES = [
    ("Git bisect", "https://git-scm.com/docs/git-bisect",
     "Find the Git commit that broke a passing test",
     "Start git bisect with a known bad and a known good revision. Test the selected commit, mark it good or bad, and repeat. Show the first bad commit and git bisect reset. A flaky test can mislead the search."),
    ("Kubernetes", "https://kubernetes.io/docs/reference/kubectl/generated/kubectl_logs/",
     "Find the missing logs after a Kubernetes container restarts",
     "Compare kubectl logs POD -c CONTAINER with kubectl logs POD -c CONTAINER --previous. Highlight which container instance each returns. The previous instance must still be available."),
    ("Ollama", "https://docs.ollama.com/faq",
     "Check whether Ollama is using your GPU",
     "Run ollama ps with a model loaded. Inspect the PROCESSOR column for CPU, GPU or a split. Explain model placement separately from speed. Never invent a benchmark."),
    ("PostgreSQL", "https://www.postgresql.org/docs/current/using-explain.html",
     "Inspect a slow PostgreSQL query before adding an index",
     "Use EXPLAIN on a SELECT to locate the scan and estimate. Explain why a sequential scan may be sensible on a small table. Avoid claiming cost units are milliseconds."),
    ("Docker", "https://docs.docker.com/build/cache/optimize/",
     "Fix Docker builds that reinstall dependencies on every edit",
     "Compare copying the whole project before npm install with copying package files first, installing dependencies, then copying source. Show cache invalidation after a source edit versus a dependency change."),
]


def evergreen_candidates():
    import requests
    from concurrent.futures import ThreadPoolExecutor

    def available(row):
        name, url, *_ = row
        terms = {"Git bisect": "git bisect", "Kubernetes": "--previous", "Ollama": "ollama ps",
                 "PostgreSQL": "sequential scan", "Docker": "npm install"}
        try:
            response = requests.get(url, timeout=5)
            return (response.ok and urlsplit(response.url).hostname == urlsplit(url).hostname
                    and terms[name] in response.text.lower())
        except requests.RequestException:
            return False

    with ThreadPoolExecutor(max_workers=5) as pool:
        valid = {row[1] for row, ok in zip(GUIDES, pool.map(available, GUIDES)) if ok}

    for name, url, title, brief in GUIDES:
        if url not in valid:
            continue
        hooks = {
            "Git bisect": ("Which commit broke the test?", "Stop checking every commit by hand."),
            "Kubernetes": ("Your pod restarted. Where did the logs go?", "The crash is in the previous container."),
            "Ollama": ("Is that model actually on your GPU?", "A loaded model can split across processors."),
            "PostgreSQL": ("Does this query need another index?", "Query cost is not milliseconds."),
            "Docker": ("One edit. Every dependency installs again.", "Which line broke the build cache?"),
        }
        yield dict(topic_title=title, angle_brief=brief, source_urls=[url], reach_score=60,
                   why_now="Evergreen demonstration from the official documentation.",
                   hook_options=[title, *hooks[name]])
