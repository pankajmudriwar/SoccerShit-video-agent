"""Rank practical FetchUp stories using measured, in-domain channel history."""
import re
from collections import defaultdict
from urllib.parse import urlsplit

TOPICS = {
    "Consumer Hardware & Chips": r"apple|iphone|macbook|ipad|samsung|pixel|qualcomm|snapdragon|nvidia|amd|intel|tsmc|arm|chip[s]?|silicon|processor|cpu|gpu|npu|oled|battery|usb-c|camera|wearable|vision pro|foldable|hardware|laptop|smartphone",
    "Big Tech Business & Outages": r"outage|downtime|antitrust|doj|ftc|acquisition|merger|layoffs?|cloud|aws|azure|gcp|cloudflare|crowdstrike|microsoft|google|meta|amazon|app store|pricing|subscription|antitrust|monopoly|revenue|margin|shutdown",
    "AI, Software & OS Shifts": r"ai|llm|agent\w*|openai|anthropic|claude|gemini|ollama|windows|macos|ios|android|linux|browser|chrome|firefox|open.source|github|git|software|app[s]?|api[s]?|cli|sql\w*|postgres\w*|python|typescript|rust|docker|kubernetes|k8s|mcp|workflow\w*",
    "Cybersecurity & Privacy": r"cybersecurity|security|breach|ransomware|malware|zero.day|vulnerabilit\w*|cve|patch\w*|encryption|passkey\w*|password\w*|privacy|tracking|telemetry|phishing|2fa|auth\w*|oauth|vpn|firewall|supply chain attack|hijacked",
    "EVs, Smart Home, Gaming Tech & Infrastructure": r"ev\b|electric vehicle|tesla|rivian|charging|solid.state|smart home|matter\b|thread\b|home assistant|steam deck|nintendo|switch|playstation|xbox|gaming|dlss|frame gen|undersea cable|data center|power grid|fiber|starlink|telecom",
}
EXCLUDE = re.compile(r"\b(home decor|home décor|interior design|skin ?care|lifestyle|grooming|makeup|wellness|fashion tips|rbi|sensex|nifty|stock market|personal finance|mortgages?|loans?|wealth|crypto trading|medical|ct scans?|diagnosis|celebrity|elections?|football|recipes?|food|wildlife|real estate|travel agents?|trading bots?|sports betting)\b", re.I)
ACTION = re.compile(r"\b(debug|fix|build|find|test|compare|deploy|trace|reduce|replace|save|run|detect|protect|avoid|restore|inspect|monitor|migrate|install|measure|automate|troubleshoot|verify|explain|reveal|break)\w*\b", re.I)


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


# Stable primary sources across broad technology pillars. Never describe these as breaking news.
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
    ("Cloudflare BGP", "https://www.cloudflare.com/learning/cdn/what-is-bgp/",
     "How one BGP routing leak knocks major cloud apps offline globally",
     "Trace how Border Gateway Protocol route announcements direct global traffic and how RPKI route origin validation stops accidental blackholes."),
    ("FIDO Passkeys", "https://fidoalliance.org/passkeys/",
     "Why passkeys stop phishing attacks that bypass SMS codes",
     "Show how WebAuthn cryptographic keys bound to the origin domain reject fake login domains inside device hardware enclaves."),
    ("USB-C Power", "https://www.usb.org/usb-charger-pd",
     "Why identical USB-C cables charge devices at wildly different speeds",
     "Compare USB Power Delivery negotiation and e-marker chips inside cables to explain wattage drops across phones and laptops."),
    ("Docker", "https://docs.docker.com/build/cache/optimize/",
     "Fix Docker builds that reinstall dependencies on every edit",
     "Compare copying the whole project before npm install with copying package files first, installing dependencies, then copying source. Show cache invalidation after a source edit versus a dependency change."),
]


def evergreen_candidates():
    import requests
    from concurrent.futures import ThreadPoolExecutor

    def available(row):
        name, url, *_ = row
        terms_map = {
            "Git bisect": "git bisect",
            "Kubernetes": "--previous",
            "Ollama": "ollama ps",
            "Cloudflare BGP": "bgp",
            "FIDO Passkeys": "passkey",
            "USB-C Power": "power delivery",
            "Docker": "npm install",
        }
        try:
            response = requests.get(url, timeout=5)
            return (response.ok and urlsplit(response.url).hostname == urlsplit(url).hostname
                    and terms_map.get(name, "") in response.text.lower())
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
            "Cloudflare BGP": ("Zero cables cut. Why did half the internet go dark?", "Routing tables decide where traffic goes."),
            "FIDO Passkeys": ("Two identical login screens. Only one catches phishing.", "Your phone checks the real domain."),
            "USB-C Power": ("Two identical USB-C cables, half the charging speed.", "A tiny e-marker chip caps wattage."),
            "Docker": ("One edit. Every dependency installs again.", "Which line broke the build cache?"),
        }
        yield dict(topic_title=title, angle_brief=brief, source_urls=[url], reach_score=64,
                   why_now="Evergreen technology explainer from official documentation.",
                   hook_options=[title, *hooks[name]])


def fetch_general_tech_feeds(limit: int = 20, timeout: int = 10) -> list[dict]:
    """Fetch recent general-tech RSS headlines across hardware, outages, security, AI/OS, and infra."""
    import xml.etree.ElementTree as ET
    import requests

    feeds = [
        ("Consumer Hardware & Chips", "https://news.google.com/rss/search?q=Apple+OR+NVIDIA+OR+AMD+OR+TSMC+OR+smartphone+chip+when:4d&hl=en-US&gl=US&ceid=US:en"),
        ("Big Tech Business & Outages", "https://news.google.com/rss/search?q=cloud+outage+OR+antitrust+OR+CrowdStrike+OR+Cloudflare+when:5d&hl=en-US&gl=US&ceid=US:en"),
        ("AI, Software & OS Shifts", "https://news.google.com/rss/search?q=Windows+OR+macOS+OR+Android+OR+open+source+AI+when:4d&hl=en-US&gl=US&ceid=US:en"),
        ("Cybersecurity & Privacy", "https://feeds.feedburner.com/TheHackersNews"),
        ("EVs, Smart Home, Gaming Tech & Infrastructure", "https://arstechnica.com/feed/"),
    ]
    items_out: list[dict] = []
    seen_urls: set[str] = set()
    for pillar, rss_url in feeds:
        try:
            resp = requests.get(rss_url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
            if not resp.ok:
                continue
            root = ET.fromstring(resp.text)
            for item in root.findall(".//item")[:5]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                desc = re.sub(r"<[^>]+>", " ", (item.findtext("description") or "")).strip()[:180]
                if not title or not link.startswith("https://") or link in seen_urls or EXCLUDE.search(title):
                    continue
                seen_urls.add(link)
                items_out.append({
                    "title": title,
                    "description": desc or title,
                    "url": link,
                    "pillar": topic(title + " " + desc) or pillar,
                    "score": 80,
                })
                if len(items_out) >= limit:
                    return items_out
        except Exception as exc:
            print(f"[AudienceFeeds] Feed warning ({pillar}): {str(exc)[:100]}")
    return items_out


def discovery_queries(profile, day):
    """Balance search discovery across all 5 high-reach general technology pillars."""
    queries = {
        "Consumer Hardware & Chips": "Apple NVIDIA TSMC processor smartphone hardware news",
        "Big Tech Business & Outages": "cloud outage antitrust Google Apple Microsoft tech news",
        "AI, Software & OS Shifts": "Windows Android macOS AI browser software update",
        "Cybersecurity & Privacy": "cybersecurity breach zero-day privacy passkeys",
        "EVs, Smart Home, Gaming Tech & Infrastructure": "EV battery gaming hardware data center infrastructure tech",
    }
    def weight(key):
        return profile.get("signals", {}).get(key, {}).get("lift", 0)
    ordered = sorted(queries, key=weight, reverse=True)
    return [queries[key] for key in [*ordered[:3], ordered[3 + day % max(1, len(ordered) - 3)]]]
