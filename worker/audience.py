"""Rank practical FetchUp stories using measured, in-domain channel history."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import html as _html
import json as _json
import re
from collections import defaultdict
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

TOPICS = {
    "Consumer Hardware & Chips": r"apple|iphone|macbook|ipad|samsung|pixel|qualcomm|snapdragon|nvidia|amd|intel|tsmc|arm|chip[s]?|silicon|processor|cpu|gpu|npu|oled|battery|usb-c|camera|wearable|vision pro|foldable|hardware|laptop|smartphone",
    "Big Tech Business & Outages": r"outage|downtime|antitrust|doj|ftc|acquisition|merger|layoffs?|cloud|aws|azure|gcp|cloudflare|crowdstrike|microsoft|google|meta|amazon|app store|pricing|subscription|antitrust|monopoly|revenue|margin|shutdown",
    "AI, Software & OS Shifts": r"ai|llm|agent\w*|openai|anthropic|claude|gemini|ollama|windows|macos|ios|android|linux|browser|chrome|firefox|open.source|github|git|software|app[s]?|api[s]?|cli|sql\w*|postgres\w*|python|typescript|rust|docker|kubernetes|k8s|mcp|workflow\w*",
    "Cybersecurity & Privacy": r"cybersecurity|security|breach|ransomware|malware|zero.day|vulnerabilit\w*|cve|patch\w*|encryption|passkey\w*|password\w*|privacy|tracking|telemetry|phishing|2fa|auth\w*|oauth|vpn|firewall|supply chain attack|hijacked",
    "EVs, Smart Home, Gaming Tech & Infrastructure": r"ev\b|electric vehicle|tesla|rivian|charging|solid.state|smart home|matter\b|thread\b|home assistant|steam deck|nintendo|switch|playstation|xbox|gaming|dlss|frame gen|undersea cable|data center|power grid|fiber|starlink|telecom",
}

# Proven winning developer niche weights (must sum to 1.0)
CONTENT_PILLAR_WEIGHTS: Dict[str, float] = {
    "Open-Source AI Tools": 0.35,
    "Practical Dev Tutorials": 0.25,
    "AI Agent Engineering": 0.20,
    "Cloud & DevOps": 0.15,
    "Verified Dev News": 0.05,
}

CONTENT_PILLAR_PATTERNS: Dict[str, str] = {
    "Open-Source AI Tools": r"open[- ]source|github|ollama|llama|qwen|deepseek|huggingface|hugging face|vllm|whisper|local ai|local llm|self[- ]host\w*|gguf|weights|apache[- ]2|mit license|repo\b|repository|safetensors|onnx|stable diffusion|comfyui|pytorch",
    "Practical Dev Tutorials": r"tutorial|debug\w*|how to|fix\b|bisect|optimize|cache|benchmark|cli\b|terminal|command|python|node\.?js|typescript|rust\b|go\b|sql\b|postgres\w*|sqlite|git\b|regex|profiling|refactor|migration|recipe|guide|faq|quickstart|install|setup|docs?",
    "AI Agent Engineering": r"agent\w*|mcp\b|model context protocol|tool[- ]call\w*|function[- ]call\w*|claude code|codex|cursor|windsurf|langgraph|langchain|autogen|crewai|openhands|evals?|rag\b|vector|embedding|prompt|context window|sandbox|subagent|workflow automation",
    "Cloud & DevOps": r"kubernetes|k8s|docker|container|terraform|opentofu|helm|ci/cd|github actions|cloudflare|bgp|nginx|envoy|aws|gcp|azure|vercel|serverless|edge|observability|prometheus|grafana|opentelemetry|dns|tls|ssl|firewall|outage|downtime|deploy\w*|infra\w*|linux|ebpf",
    "Verified Dev News": r"release[sd]?|changelog|v\d+\.\d+|announc\w*|deprecat\w*|cve-\d+|security advisory|patch|vulnerability|breach|passkey|webauthn|standard|rfc\b|spec\b|acquisition|shutdown|pricing|license change|outage",
}

AUTHORITATIVE_DOMAINS: Tuple[str, ...] = (
    "github.com",
    "raw.githubusercontent.com",
    "docs.github.com",
    "github.blog",
    "docs.ollama.com",
    "docs.docker.com",
    "kubernetes.io",
    "git-scm.com",
    "blog.cloudflare.com",
    "www.cloudflare.com",
    "developers.cloudflare.com",
    "openai.com",
    "platform.openai.com",
    "anthropic.com",
    "docs.anthropic.com",
    "code.claude.com",
    "huggingface.co",
    "python.org",
    "www.python.org",
    "docs.python.org",
    "nodejs.org",
    "blog.rust-lang.org",
    "vercel.com",
    "www.docker.com",
    "simonwillison.net",
    "fidoalliance.org",
    "www.libreoffice.org",
    "arstechnica.com",
    "thehackernews.com",
)

_RUMOR_TITLE_RE = re.compile(
    r"\b(?:"
    r"rumou?r(?:ed|s)?|allegedly|reportedly|unconfirmed|vaporware|"
    r"leaked?|leak\s+suggests|insider\s+claims?|waitlist\s+only|"
    r"might\s+(?:launch|release|replace|drop|ship)|"
    r"could\s+(?:launch|release|replace|kill|end)|"
    r"coming\s+soon|teaser\s+hints?|speculat(?:ion|ive|ing)|"
    r"gpt[- ]?(?:6|7|8|9)\b|claude\s+(?:6|7|8)\b|gemini\s+(?:5|6|7)\b|llama\s+(?:6|7|8)\b"
    r")\b",
    re.I,
)

_HYPE_ESSAY_RE = re.compile(
    r"\b(?:"
    r"ghost in the machine|changes everything|game changer|you won.t believe|"
    r"the future of|will replace all (?:programmers|developers|engineers|coders)|"
    r"ai is (?:dead|doomed|over)|hot take|unpopular opinion|my thoughts on|"
    r"why everyone is wrong about|stop everything and|"
    r"mind[- ]blowing|insane new|destroyed everything"
    r")\b",
    re.I,
)

_COMMAND_PROOF_RE = re.compile(
    r"(?:"
    r"(?:pip|pip3|pipx|uv)\s+(?:install|add|tool\s+install)\s+[a-z0-9_.@\-\[\]]+|"
    r"(?:npm|pnpm|yarn|bun)\s+(?:i|install|add)\s+(?:-[gD]\s+)?[@a-z0-9_.\-/]+|"
    r"npx\s+(?:-y\s+)?[@a-z0-9_.\-/]+|"
    r"brew\s+install\s+(?:--cask\s+)?[a-z0-9_.\-/]+|"
    r"cargo\s+(?:install|add)\s+[a-z0-9_.\-]+|"
    r"go\s+(?:install|get)\s+[a-z0-9_.\-/]+|"
    r"docker\s+(?:run|pull|build|compose)\s+[^\n<\"']{3,60}|"
    r"ollama\s+(?:run|pull|ps|list)\s*[a-z0-9_.\-:]*|"
    r"git\s+(?:clone|bisect)\s+[^\n<\"']{3,60}|"
    r"kubectl\s+(?:logs|apply|get|exec)\s+[^\n<\"']{3,60}|"
    r"curl\s+-[a-zA-Z]*s[a-zA-Z]*L?\s+https?://[^\s<\"']{5,80}"
    r")",
    re.I,
)

_BENCHMARK_PROOF_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s?(?:%(?!\w)|(?:x\s+(?:faster|slower|smaller|cheaper|less|more)|"
    r"ms|tok(?:ens)?/s|fps|gb\s+(?:vram|ram|memory)|req/s|rps|ops/s|qps)\b)",
    re.I,
)

_VERSION_PROOF_RE = re.compile(r"\bv?\d+\.\d+(?:\.\d+)?(?:-[a-z0-9.]+)?\b", re.I)

_LICENSE_PROOF_RE = re.compile(
    r"\b(?:MIT|Apache[- ]?2(?:\.0)?|BSD[- ]?[23]|GPL[- ]?v?[23]|LGPL|AGPL|MPL[- ]?2\.0|ISC|Unlicense)\b",
    re.I,
)

_DEFAULT_UA = "Mozilla/5.0 (compatible; FetchUpTrendScout/2.0; +https://github.com/pankajmudriwar/SoccerShit-video-agent)"

EXCLUDE = re.compile(r"\b(home decor|home décor|interior design|skin ?care|lifestyle|grooming|makeup|wellness|fashion tips|rbi|sensex|nifty|stock market|personal finance|mortgages?|loans?|wealth|crypto trading|medical|ct scans?|diagnosis|celebrity|elections?|football|recipes?|food|wildlife|real estate|travel agents?|trading bots?|sports betting)\b", re.I)
ACTION = re.compile(r"\b(debug|fix|build|find|test|compare|deploy|trace|reduce|replace|save|run|detect|protect|avoid|restore|inspect|monitor|migrate|install|measure|automate|troubleshoot|verify|explain|reveal|break)\w*\b", re.I)


def http_get(
    url: str,
    timeout: float = 6.0,
    headers: Optional[Dict[str, str]] = None,
    max_bytes: int = 262_144,
) -> SimpleNamespace:
    """HTTP GET using `requests` when installed, falling back cleanly to stdlib urllib."""
    req_headers = {"User-Agent": _DEFAULT_UA}
    if headers:
        req_headers.update(headers)
    try:
        import requests  # type: ignore

        resp = requests.get(url, timeout=timeout, headers=req_headers, allow_redirects=True, stream=True)
        chunks: List[bytes] = []
        read_len = 0
        for chunk in resp.iter_content(chunk_size=16_384):
            if not chunk:
                continue
            chunks.append(chunk)
            read_len += len(chunk)
            if read_len >= max_bytes:
                break
        resp.close()
        raw = b"".join(chunks)[:max_bytes]
        encoding = resp.encoding or "utf-8"
        text = raw.decode(encoding, errors="replace")
        return SimpleNamespace(
            ok=200 <= resp.status_code < 300,
            status_code=int(resp.status_code),
            text=text,
            url=str(resp.url or url),
            headers={k.lower(): v for k, v in (resp.headers or {}).items()},
        )
    except ModuleNotFoundError:
        pass
    except Exception:
        return SimpleNamespace(ok=False, status_code=0, text="", url=url, headers={})

    # Stdlib fallback (zero extra pip dependencies)
    try:
        req = Request(url, headers=req_headers, method="GET")
        with urlopen(req, timeout=timeout) as resp:
            raw = resp.read(max_bytes)
            charset = resp.headers.get_content_charset() or "utf-8"
            status = int(getattr(resp, "status", 200) or 200)
            return SimpleNamespace(
                ok=200 <= status < 300,
                status_code=status,
                text=raw.decode(charset, errors="replace"),
                url=str(resp.geturl() or url),
                headers={k.lower(): v for k, v in resp.headers.items()},
            )
    except HTTPError as err:
        return SimpleNamespace(ok=False, status_code=int(err.code or 0), text="", url=str(err.geturl() or url), headers={})
    except (URLError, TimeoutError, OSError, ValueError):
        return SimpleNamespace(ok=False, status_code=0, text="", url=url, headers={})


def parse_date_iso(raw: str) -> Optional[str]:
    """Parse RFC 2822, ISO 8601, or YYYY-MM-DD timestamps into ISO YYYY-MM-DD (UTC)."""
    s = (raw or "").strip()
    if not s:
        return None
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", s)
    if m:
        try:
            dt = datetime.strptime(m.group(1), "%Y-%m-%d").replace(tzinfo=timezone.utc)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            pass
    try:
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")
    except Exception:
        return None


def extract_repo_name(url: str, fallback: str = "") -> str:
    """Return canonical GitHub 'owner/repo' if URL points to a GitHub repository."""
    if fallback and re.match(r"^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+$", fallback.strip()):
        return fallback.strip()
    try:
        parts = urlsplit(url or "")
        if (parts.hostname or "").lower() not in ("github.com", "www.github.com"):
            return ""
        segs = [p for p in parts.path.split("/") if p]
        if len(segs) >= 2 and segs[0] not in (
            "trending", "topics", "explore", "features", "enterprise", "pricing",
            "login", "signup", "search", "settings", "notifications", "orgs",
        ):
            repo = re.sub(r"\.git$", "", segs[1])
            return f"{segs[0]}/{repo}"
    except Exception:
        return ""
    return ""


def classify_content_pillar(text: str, url: str = "") -> str:
    """Classify a candidate into one of the 5 winning developer niches."""
    combined = f"{text or ''} {url or ''}"
    low_url = (url or "").lower()
    if "github.com/" in low_url and re.search(r"\b(?:ai|llm|ollama|llama|agent|model|rag|whisper|vllm|mcp|diffusion|hf|hugging)\b", combined, re.I):
        if re.search(r"\b(?:agent\w*|mcp|tool[- ]call|langgraph|autogen|crewai|openhands|claude code|codex)\b", combined, re.I):
            return "AI Agent Engineering"
        return "Open-Source AI Tools"
    scores: Dict[str, float] = {}
    for pillar, pat in CONTENT_PILLAR_PATTERNS.items():
        hits = len(re.findall(r"\b(?:" + pat + r")\b", combined, re.I))
        scores[pillar] = hits + CONTENT_PILLAR_WEIGHTS.get(pillar, 0.0) * 0.25
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] >= 1.0 else "Verified Dev News"


def _strip_html(raw: str, max_len: int = 2400) -> str:
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw or "", flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = _html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()[:max_len]


def is_vaporware_or_rumor(title: str, text: str = "", url: str = "") -> Optional[str]:
    """Reject unconfirmed rumors, vaporware teasers, and generic essays lacking proof."""
    t = (title or "").strip()
    if not t:
        return "empty_title"
    if _RUMOR_TITLE_RE.search(t):
        # Allow official changelogs/releases that literally mention fixing a leak (e.g. "memory leak")
        if re.search(r"\b(?:memory|resource|fd|file descriptor|data|token|key|secret|bgp|route)\s+leak", t, re.I):
            return None
        return "rumor_or_vaporware"
    if _HYPE_ESSAY_RE.search(t):
        return "clickbait_or_generic_essay"
    host = (urlsplit(url).hostname or "").lower() if url else ""
    if host in ("reddit.com", "www.reddit.com", "x.com", "twitter.com", "medium.com"):
        return "unverified_social_source"
    if re.search(r"\b(?:waitlist|coming soon|early access only)\b", (text or "")[:400], re.I):
        if not _COMMAND_PROOF_RE.search(text or "") and "github.com/" not in (url or "").lower():
            return "waitlist_vaporware"
    return None


def extract_concrete_proof(
    text: str,
    url: str = "",
    fallback_desc: str = "",
    license_name: str = "",
    stars: int = 0,
) -> Dict[str, Any]:
    """Extract verifiable technical proof (command, code, benchmark, release version, license)."""
    raw = text or ""
    plain = _strip_html(raw, max_len=4000) if "<" in raw and ">" in raw else re.sub(r"\s+", " ", raw).strip()[:4000]
    combined = f"{plain}\n{fallback_desc or ''}"

    # 1. CLI / install command
    cmd_match = _COMMAND_PROOF_RE.search(raw) or _COMMAND_PROOF_RE.search(plain)
    if cmd_match:
        cmd = re.sub(r"[`\"'<>]+", "", cmd_match.group(0)).strip().rstrip("\\").strip()[:140]
        return {
            "has_proof": True,
            "proof_kind": "command",
            "implementation_preview": cmd,
            "proof_snippet": cmd,
        }

    # 2. Explicit <code> block or fenced markdown snippet
    code_m = re.search(r"```(?:bash|sh|shell|zsh|python|py|ts|js|yaml|yml|json|toml|sql|go|rust)?\s*([^`]{8,160})```", raw, re.I | re.S)
    if code_m:
        snippet = re.sub(r"\s+", " ", code_m.group(1)).strip()[:140]
        if snippet and not snippet.startswith("http"):
            return {
                "has_proof": True,
                "proof_kind": "code",
                "implementation_preview": snippet,
                "proof_snippet": snippet,
            }

    # 3. Benchmark with unit/number
    bench_m = _BENCHMARK_PROOF_RE.search(combined)
    if bench_m and len(plain) >= 40:
        idx = combined.lower().find(bench_m.group(0).lower())
        start = max(0, idx - 35)
        snippet = re.sub(r"\s+", " ", combined[start:start + 130]).strip()
        return {
            "has_proof": True,
            "proof_kind": "benchmark",
            "implementation_preview": snippet[:140],
            "proof_snippet": snippet[:180],
        }

    # 4. License + repository capability (GitHub)
    repo_name = extract_repo_name(url)
    lic = (license_name or "").strip()
    if not lic:
        lm = _LICENSE_PROOF_RE.search(combined)
        lic = lm.group(0) if lm else ""
    if repo_name and (lic or stars > 0 or len(fallback_desc.strip()) >= 20):
        parts = []
        if lic:
            parts.append(lic)
        if stars > 0:
            parts.append(f"{stars:,} stars")
        preview = (fallback_desc.strip()[:100] or f"github.com/{repo_name}")
        if parts:
            preview = f"{preview} ({' · '.join(parts)})"
        return {
            "has_proof": True,
            "proof_kind": "repo_capability",
            "implementation_preview": preview[:140],
            "proof_snippet": preview[:180],
        }

    # 5. Official release version / changelog capability
    ver_m = _VERSION_PROOF_RE.search(combined)
    host = (urlsplit(url).hostname or "").lower() if url else ""
    is_auth = any(host == d or host.endswith("." + d) for d in AUTHORITATIVE_DOMAINS)
    if ver_m and (is_auth or len(fallback_desc.strip()) >= 35):
        preview = (fallback_desc.strip() or plain)[:135]
        return {
            "has_proof": True,
            "proof_kind": "release",
            "implementation_preview": preview,
            "proof_snippet": preview,
        }

    # 6. Authoritative docs/blog concrete technical sentence
    if is_auth and len(fallback_desc.strip()) >= 40 and re.search(r"\b(?:api|cli|sdk|model|runtime|kernel|container|deploy|server|query|config|flag|endpoint|protocol|security|patch|cve|release|update|open[- ]source)\b", combined, re.I):
        preview = fallback_desc.strip()[:135]
        return {
            "has_proof": True,
            "proof_kind": "official_doc",
            "implementation_preview": preview,
            "proof_snippet": preview,
        }

    return {
        "has_proof": False,
        "proof_kind": "none",
        "implementation_preview": "",
        "proof_snippet": "",
    }


def compute_freshness_score(
    freshness_date: Optional[str],
    *,
    evergreen: bool = False,
    has_command: bool = False,
) -> Tuple[float, str]:
    """Return (score in 0..1, label). Rejects stale/undated items unless evergreen official docs with commands."""
    iso = parse_date_iso(freshness_date or "")
    if iso:
        try:
            dt = datetime.strptime(iso, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            age_days = (datetime.now(timezone.utc) - dt).days
            if age_days <= 7:
                return 1.0, "last_7d"
            if age_days <= 14:
                return 0.88, "last_14d"
            if age_days <= 30:
                return 0.72, "last_30d"
            if age_days <= 90 and evergreen and has_command:
                return 0.55, "evergreen_doc"
            if evergreen and has_command:
                return 0.45, "evergreen_doc"
            return 0.0, f"stale_{age_days}d"
        except ValueError:
            pass
    if evergreen and has_command:
        return 0.45, "evergreen_doc"
    return 0.0, "undated"


def compute_proof_score(
    *,
    http_status: int,
    url: str,
    freshness_score: float,
    proof_kind: str,
    stars: int = 0,
    hn_points: int = 0,
) -> int:
    """Deterministic 0-100 proof-readiness score."""
    if http_status != 200:
        return 0
    score = 35.0
    host = (urlsplit(url or "").hostname or "").lower()
    if any(host == d or host.endswith("." + d) for d in AUTHORITATIVE_DOMAINS):
        score += 18.0
    elif host.startswith("docs.") or "/docs/" in (url or "").lower() or "/changelog" in (url or "").lower():
        score += 12.0
    score += max(0.0, min(1.0, freshness_score)) * 22.0
    kind_bonus = {
        "command": 18.0,
        "code": 16.0,
        "benchmark": 14.0,
        "repo_capability": 13.0,
        "release": 12.0,
        "official_doc": 10.0,
    }.get(proof_kind, 0.0)
    score += kind_bonus
    if stars >= 1000:
        score += 7.0
    elif stars >= 200:
        score += 4.0
    elif hn_points >= 150:
        score += 5.0
    elif hn_points >= 40:
        score += 3.0
    return max(0, min(100, round(score)))


def verify_primary_source(
    url: str,
    *,
    timeout: float = 5.0,
    http_fn=None,
    fallback_desc: str = "",
    stars: int = 0,
    license_name: str = "",
) -> Dict[str, Any]:
    """Verify primary source URL returns HTTP 200 and extract proof/date metadata."""
    clean_url = (url or "").strip()
    if not clean_url.startswith("https://"):
        return {"ok": False, "http_status": 0, "reason": "non_https_url", "url": clean_url}
    fetcher = http_fn or http_get
    resp = fetcher(clean_url, timeout=timeout)
    status = int(getattr(resp, "status_code", 0) or 0)
    if not getattr(resp, "ok", False) or status != 200:
        return {"ok": False, "http_status": status, "reason": f"http_{status}", "url": clean_url}
    body = str(getattr(resp, "text", "") or "")
    final_url = str(getattr(resp, "url", clean_url) or clean_url)
    low_final = final_url.lower()
    if any(tok in low_final for tok in ("/login", "/signin", "accounts.google.com", "consent.")):
        return {"ok": False, "http_status": status, "reason": "login_wall", "url": final_url}
    if len(body) < 120:
        return {"ok": False, "http_status": status, "reason": "empty_page", "url": final_url}
    date_m = re.search(
        r'(?:article:published_time|datePublished|dateModified|datetime)["\']?\s*[:=]\s*["\'](\d{4}-\d{2}-\d{2})',
        body,
        re.I,
    )
    fresh_date = parse_date_iso(date_m.group(1)) if date_m else None
    proof = extract_concrete_proof(body, url=final_url, fallback_desc=fallback_desc, license_name=license_name, stars=stars)
    return {
        "ok": True,
        "http_status": 200,
        "url": final_url,
        "repo_name": extract_repo_name(final_url),
        "freshness_date": fresh_date,
        **proof,
    }


def pillar_quota_targets(total: int) -> Dict[str, int]:
    """Convert CONTENT_PILLAR_WEIGHTS into integer slot targets summing to `total`."""
    if total <= 0:
        return {k: 0 for k in CONTENT_PILLAR_WEIGHTS}
    raw = {k: total * w for k, w in CONTENT_PILLAR_WEIGHTS.items()}
    targets = {k: int(v) for k, v in raw.items()}
    remainder = total - sum(targets.values())
    for k in sorted(raw, key=lambda name: -(raw[name] - targets[name])):
        if remainder <= 0:
            break
        targets[k] += 1
        remainder -= 1
    return targets


def allocate_by_pillar_weights(
    candidates: List[Dict[str, Any]],
    target: int = 8,
    score_key: str = "proof_score",
) -> List[Dict[str, Any]]:
    """Select up to `target` candidates aligned with winning-niche weights, backfilling by score."""
    if not candidates or target <= 0:
        return []
    ordered = sorted(
        candidates,
        key=lambda c: (
            int(c.get(score_key) or 0),
            int(c.get("watch_hour_score") or c.get("reach_score") or 0),
        ),
        reverse=True,
    )
    quotas = pillar_quota_targets(target)
    selected: List[Dict[str, Any]] = []
    used_indices: set[int] = set()
    counts: Dict[str, int] = defaultdict(int)

    # Pass 1: honor target pillar weights
    for idx, cand in enumerate(ordered):
        if len(selected) >= target:
            break
        pil = str(cand.get("pillar") or classify_content_pillar(
            str(cand.get("title") or cand.get("topic_title") or ""),
            str(cand.get("proof_source_url") or ""),
        ))
        cand_quota = quotas.get(pil, 1)
        if cand_quota > 0 and counts[pil] < cand_quota:
            selected.append(cand)
            used_indices.add(idx)
            counts[pil] += 1

    # Pass 2: backfill remaining slots by highest score regardless of pillar
    for idx, cand in enumerate(ordered):
        if len(selected) >= target:
            break
        if idx in used_indices:
            continue
        selected.append(cand)
        used_indices.add(idx)
    return selected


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
        response = http_get(url, timeout=5)
        ok = (
            response.ok
            and response.status_code == 200
            and urlsplit(response.url).hostname == urlsplit(url).hostname
            and terms_map.get(name, "") in response.text.lower()
        )
        return ok, response.text if ok else ""

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(available, GUIDES))

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for (name, url, title, brief), (ok, body) in zip(GUIDES, results):
        if not ok:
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
        proof = extract_concrete_proof(body, url=url, fallback_desc=brief)
        yield dict(
            topic_title=title,
            angle_brief=brief,
            source_urls=[url],
            proof_source_url=url,
            implementation_preview=proof.get("implementation_preview") or brief[:120],
            freshness_date=today,
            evergreen=True,
            pillar=classify_content_pillar(f"{name} {title} {brief}", url),
            reach_score=64,
            why_now="Evergreen developer workflow from official documentation.",
            hook_options=[title, *hooks[name]],
        )


# Direct official release notes, changelogs, and engineering blogs (zero Google News redirect slop)
OFFICIAL_DEV_FEEDS: Tuple[Tuple[str, str, str], ...] = (
    # Open-Source AI Tools (35%)
    ("Open-Source AI Tools", "Ollama Releases", "https://github.com/ollama/ollama/releases.atom"),
    ("Open-Source AI Tools", "Hugging Face Blog", "https://huggingface.co/blog/feed.xml"),
    ("Open-Source AI Tools", "Simon Willison", "https://simonwillison.net/atom/everything/"),
    # AI Agent Engineering (20%)
    ("AI Agent Engineering", "GitHub Changelog", "https://github.blog/changelog/feed/"),
    ("AI Agent Engineering", "OpenAI News", "https://openai.com/news/rss.xml"),
    # Cloud & DevOps (15%)
    ("Cloud & DevOps", "Cloudflare Blog", "https://blog.cloudflare.com/rss/"),
    ("Cloud & DevOps", "Kubernetes Blog", "https://kubernetes.io/feed.xml"),
    ("Cloud & DevOps", "Docker Blog", "https://www.docker.com/blog/feed/"),
    ("Cloud & DevOps", "Vercel Changelog", "https://vercel.com/atom"),
    # Practical Dev Tutorials / Runtimes (25%)
    ("Practical Dev Tutorials", "Python Releases", "https://www.python.org/downloads/feed.rss"),
    ("Practical Dev Tutorials", "Node.js Releases", "https://nodejs.org/en/feed/releases.xml"),
    ("Practical Dev Tutorials", "Rust Blog", "https://blog.rust-lang.org/feed.xml"),
    # Verified Dev News (5%)
    ("Verified Dev News", "The Hacker News", "https://feeds.feedburner.com/TheHackersNews"),
    ("Verified Dev News", "Ars Technica", "https://arstechnica.com/feed/"),
)


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _parse_feed_entries(xml_text: str, default_pillar: str, source_name: str, per_feed: int = 4) -> List[Dict[str, Any]]:
    """Parse both RSS (<item>) and Atom (<entry>) XML feeds cleanly."""
    import xml.etree.ElementTree as ET

    if not xml_text or "<" not in xml_text:
        return []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    parsed: List[Dict[str, Any]] = []
    # Collect both RSS items and Atom entries without namespace assumptions
    elements = [el for el in root.iter() if _local_tag(el.tag) in ("item", "entry")]
    for el in elements[: max(per_feed * 2, 8)]:
        if len(parsed) >= per_feed:
            break
        title = ""
        link = ""
        raw_desc = ""
        pub_raw = ""
        for child in el:
            cname = _local_tag(child.tag)
            if cname == "title" and not title:
                title = _strip_html(child.text or "", max_len=200)
            elif cname == "link":
                href = (child.attrib.get("href") or "").strip()
                rel = (child.attrib.get("rel") or "alternate").strip()
                if href and rel in ("alternate", ""):
                    link = href
                elif not link and (child.text or "").strip().startswith("http"):
                    link = (child.text or "").strip()
            elif cname in ("description", "summary", "content") and len(child.text or "") > len(raw_desc):
                raw_desc = child.text or ""
            elif cname in ("pubDate", "published", "updated") and not pub_raw:
                pub_raw = (child.text or "").strip()

        if not title or not link.startswith("https://"):
            continue
        if EXCLUDE.search(title):
            continue
        if is_vaporware_or_rumor(title, raw_desc, link):
            continue
        desc = _strip_html(raw_desc, max_len=260) or title
        freshness_date = parse_date_iso(pub_raw) or ""
        proof = extract_concrete_proof(raw_desc, url=link, fallback_desc=desc)
        pillar = classify_content_pillar(f"{title} {desc} {source_name}", link)
        if pillar == "Verified Dev News" and default_pillar != "Verified Dev News":
            pillar = default_pillar
        parsed.append({
            "title": title,
            "description": desc,
            "url": link,
            "proof_source_url": link,
            "repo_name": extract_repo_name(link),
            "pillar": pillar,
            "source_name": source_name,
            "source_type": "official_changelog" if "release" in source_name.lower() or "changelog" in source_name.lower() else "official_blog",
            "freshness_date": freshness_date,
            "implementation_preview": proof.get("implementation_preview") or "",
            "proof_kind": proof.get("proof_kind") or "none",
            "has_proof": bool(proof.get("has_proof")),
            "score": 85 if proof.get("has_proof") else 78,
        })
    return parsed


def fetch_general_tech_feeds(limit: int = 24, timeout: int = 6) -> List[Dict[str, Any]]:
    """Fetch official developer release notes, changelogs, and engineering blogs in parallel."""
    def _fetch_one(entry: Tuple[str, str, str]) -> List[Dict[str, Any]]:
        default_pillar, source_name, feed_url = entry
        try:
            resp = http_get(feed_url, timeout=timeout, max_bytes=200_000)
            if not resp.ok or resp.status_code != 200:
                return []
            return _parse_feed_entries(resp.text, default_pillar, source_name, per_feed=4)
        except Exception as exc:
            print(f"[AudienceFeeds] Feed warning ({source_name}): {str(exc)[:80]}")
            return []

    items_out: List[Dict[str, Any]] = []
    seen_urls: set[str] = set()
    with ThreadPoolExecutor(max_workers=8) as pool:
        batches = list(pool.map(_fetch_one, OFFICIAL_DEV_FEEDS))

    # Interleave across feeds so all 5 niches contribute before applying limit
    max_len = max((len(b) for b in batches), default=0)
    for idx in range(max_len):
        for batch in batches:
            if idx >= len(batch):
                continue
            item = batch[idx]
            u = item["url"]
            if u in seen_urls:
                continue
            seen_urls.add(u)
            items_out.append(item)
            if len(items_out) >= limit:
                return items_out
    return items_out


def discovery_queries(profile, day):
    """Balance search discovery across the winning developer engineering pillars."""
    queries = {
        "Open-Source AI Tools": "open source AI tool github ollama local llm release",
        "Practical Dev Tutorials": "developer debugging workflow docker git kubernetes tutorial",
        "AI Agent Engineering": "AI coding agent MCP tool calling workflow engineering",
        "Cloud & DevOps": "cloudflare kubernetes docker CI/CD devops outage postmortem",
        "Verified Dev News": "python nodejs rust github official release changelog",
    }
    def weight(key):
        return profile.get("signals", {}).get(key, {}).get("lift", 0) + CONTENT_PILLAR_WEIGHTS.get(key, 0.0)
    ordered = sorted(queries, key=weight, reverse=True)
    return [queries[key] for key in [*ordered[:3], ordered[3 + day % max(1, len(ordered) - 3)]]]
