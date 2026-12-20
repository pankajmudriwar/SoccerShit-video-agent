"""Rank practical FetchUp stories using measured, in-domain channel history."""
import re
from collections import defaultdict
from urllib.parse import urlsplit

TOPICS = {
    "Cloud & operations": r"openstack|kubernetes|k8s|cloud|aws|azure|gcp|docker|containers?|devops|linux|servers?|hosting|self.host\w*|infrastructure|deploy\w*|terraform|raspberry pi|vps",
    "Developer tools": r"github|git|open.source|repos?|repositories|developers?|coding|code|debug\w*|programming|software|api[s]?|cli|sql\w*|databases?|postgres\w*|python|javascript|typescript|rust|saas|backend\w*|frontend\w*|terminal|web apps?|context mode|log lines?|(?:core )?(?:web )?vitals? metrics|core (?:web )?vitals|libreoffice|microsoft office",
    "AI workflows": r"ai agents?|coding agents?|agentic|llms?|local ai|ai tools?|ai models?|ai subscriptions?|inference|mcp|rag|ollama|n8n|automat\w*|workflows?|chatgpt|claude|copilot",
    "Security": r"cybersecurity|security|ssh|passkeys?|passwords?|vulnerabilit\w*|cve|patch\w*|encryption|privacy|auth|authentication|authorization|oauth|backups?",
}
EXCLUDE = re.compile(r"\b(home decor|home décor|interior design|skin ?care|lifestyle|grooming|makeup|wellness|fashion tips|rbi|sensex|nifty|stock market|personal finance|mortgages?|loans?|wealth|crypto trading|medical|ct scans?|diagnosis|celebrity|elections?|football|recipes?|food|wildlife|real estate|travel agents?|trading bots?|video games?|gaming|cyberpunk|gameplay|sports betting)\b", re.I)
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


INTENTS = {
    "cost savings": r"free|paying|subscriptions?|cheaper|bills?|costs?|savings?|paid|pricing",
    "local control": r"local(?:ly)?|offline|self.host\w*|private|raspberry pi|home ?lab",
    "failure diagnosis": r"fail\w*|slow\w*|broken|crash\w*|leak\w*|bugs?|debug\w*|missing|errors?|timeout\w*|broke",
    "workflow automation": r"agents?|automat\w*|workflows?|skills?|mcp",
    "tradeoffs": r"vs|versus|replac\w*|instead|switch\w*|alternatives?",
}


def intents(title):
    return [k for k, pattern in INTENTS.items() if re.search(r"\b(?:" + pattern + r")\b", title, re.I)]


def performance(rows, longform=False):
    """Compare only measured results within a duration cohort. Two prior videos at baseline."""
    from math import log2
    from statistics import median
    samples = []
    for v in rows:
        title = v.get("title") or ""
        seconds = int(v.get("duration_sec") or 0)
        reach = int(v.get("views" if longform else "engaged_views") or 0)
        pct = min(100, float(v.get("avg_view_percentage") or 0))
        minutes = float(v.get("estimated_minutes_watched") or 0)
        if (seconds > 180) != longform or seconds <= 0 or not topic(title):
            continue
        if reach >= 10 and pct > 0 and minutes > 0:
            samples.append((title, reach, pct, minutes))
    if not samples:
        return {"measured": 0, "signals": {}, "examples": []}
    baseline = [median(col) for col in list(zip(*samples))[1:]]
    grouped = defaultdict(list)
    ranked = []
    for title, reach, pct, minutes in samples:
        # Bound each result to +/- two doublings. Give low samples less influence.
        gains = [max(-2, min(2, log2(x / base))) for x, base in zip((reach, pct, minutes), baseline)]
        weights = (.3, .2, .5) if longform else (.45, .3, .25)
        lift = sum(w*g for w, g in zip(weights, gains)) * (reach / (reach + 40))
        for key in [topic(title), *intents(title)]:
            grouped[key].append(lift)
        ranked.append((lift, title))
    return {"measured": len(samples),
            "signals": {k: {"n": len(v), "lift": round(sum(v)/(2+len(v)), 3)} for k, v in grouped.items()},
            "examples": [t for gain, t in sorted(ranked, reverse=True)[:4] if gain > 0]}


def terms(text):
    words = set(re.findall(r"[a-z0-9]{4,}|\b(?:aws|gcp|k8s|n8n|ssh|mcp|git|sql|rag|cli|api|gpu|llm)\b", text.lower()))
    return words - set(("with this that have your from will what when using into about just more than these open "
                        "source tools tool github software free best latest code developer developers without first "
                        "every make faster build guide news should after before stop start change changes here "
                        "really works work update time save avoid test find check hidden running").split())


def priority(idea, group, sources, signals, profile):
    from math import log10
    title = idea.get("topic_title") or idea["title"]
    keys = intents(title)
    history = profile.get("signals", {})
    angle = max((k for k in keys if k in history), key=lambda k: history[k]["n"], default=None)
    group_gain = history.get(group, {}).get("lift", 0)
    gain = .45 * group_gain + .55 * history.get(angle, {}).get("lift", group_gain)
    evidence = angle or group
    count = history.get(evidence, {}).get("n", 0)
    why = (f"{angle} · " if angle else "") + (f"{count} measured videos" if count else "New channel test")
    # Demand can support an angle independently of its primary factual citation.
    matches = []
    for item in signals:
        speed = item.get("views_per_day", 0)
        if not speed:
            continue
        shared = terms(title) & terms(item.get("title", ""))
        phrases = ("local ai", "claude code", "microsoft office", "github actions", "raspberry pi")
        same_subject = any(x in title.lower() and x in item.get("title", "").lower() for x in phrases)
        if len(shared) >= 2 or same_subject or shared.intersection({"docker", "kubernetes", "ollama", "postgresql", "openstack", "terraform"}):
            matches.append(speed)
    speed = max(matches, default=0)
    external = min(18, 4 * log10(1 + speed))
    if speed:
        why += f" · related YouTube video ~{speed:,} views/day"
    else:
        why += " · no direct YouTube match"
    community = max((s.get("stars") or s.get("score") or 0 for s in sources), default=0)
    model = idea.get("reach_score") or idea.get("watch_hour_score") or 0
    score = (46 + max(-12, min(12, gain * 12)) + external + min(6, 2 * log10(1+community))
             + (6 if keys else 0) + (4 if ACTION.search(title) else 0) + (4 if topic(title) else 0)
             + (5 if any(not s.get("video_id") for s in sources) else 0) + .06 * model)
    return min(100, round(score)), why


def supported_claims(idea, source_text):
    """Reject high-risk claims without direct support. This is a screen, not fact verification."""
    title = idea.get("topic_title") or idea.get("title") or ""
    story = " ".join([title, idea.get("angle_brief", ""), idea.get("paradox_hook", ""),
                      idea.get("unspoken_catch", ""), idea.get("open_loop_question", ""),
                      *idea.get("hook_options", []), *idea.get("act_outline", [])]).lower()
    source = source_text.lower()
    # Support for a new feature does not imply that an existing feature was removed.
    if re.search(r"\b(?:replaces|replacing|ditching|abandoning|dead|killing|discontinued|shutting down)\b", title, re.I):
        if not re.search(r"\b(?:replac\w*|discontinu\w*|dropping|retir\w*|deprecat\w*|shutting down)\b", source):
            return False
    if re.search(r"\b(?:already compromised|unlimited access|harvesting your|secretly stealing|guaranteed|100% safe)\b", story):
        return False
    # Check prices, percentages, multiples, large figures and measured quantities.
    quantities = r"(?:[$€£₹]\s?\d[\d,.]*|\b\d+(?:[.,]\d+)?\s?(?:%|[x×]|(?:gb|mb|tb|years?|dollars?|seconds?|minutes?|hours?|times)\b)|\b\d{3,}\b)"
    return all(match in source for match in re.findall(quantities, story))


def ranked_candidates(ideas, signals, profile):
    sources = {item["url"]: item for item in signals if (item.get("url") or "").startswith("https://")}
    for idea in ideas:
        title = idea.get("topic_title") or idea.get("title") or ""
        brief = idea.get("angle_brief") or idea.get("paradox_hook") or ""
        group = topic(title) or topic(brief)
        if re.search(r"ghost in the machine|changes everything|game changer|you won.t believe|the future of", title, re.I):
            continue
        if not title or not group or EXCLUDE.search(title + " " + brief):
            continue
        urls = []
        for url in dict.fromkeys(idea.get("source_urls") or []):
            if url not in sources:
                continue
            text = " ".join(sources[url].get(k) or "" for k in ("title", "name", "description"))
            evidence = terms(text + " " + urlsplit(url).path)
            if EXCLUDE.search(text) or not (terms(title) & evidence or len(terms(brief) & evidence) >= 2):
                continue
            if not topic(title) and not topic(text):
                continue
            urls.append(url)
        if not urls:
            continue
        facts = " ".join(sources[u].get(k) or "" for u in urls
                         for k in ("title", "name", "description") if not sources[u].get("video_id"))
        if not facts or not supported_claims(idea, facts):
            continue
        score, why = priority(idea, group, [sources[u] for u in urls], signals, profile)
        if "why_now" in idea or "paradox_hook" in idea:
            idea = {**idea, "why_now": f"{group} • {why}"}
        yield group, score, urls, idea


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


def discovery_queries(profile, day):
    """Reserve one of three searches for exploration outside the two best known angles."""
    queries = {
        "cost savings": "free open source software alternatives",
        "workflow automation": "AI coding agent workflow mistakes",
        "local control": "self hosted Linux tools",
        "failure diagnosis": "Docker Kubernetes debugging",
        "tradeoffs": "local AI vs cloud AI",
        "Security": "developer security mistakes",
    }
    def weight(key):
        return profile.get("signals", {}).get(key, {}).get("lift", 0)
    ordered = sorted(queries, key=weight, reverse=True)
    return [queries[key] for key in [*ordered[:2], ordered[2 + day % (len(ordered)-2)]]]
