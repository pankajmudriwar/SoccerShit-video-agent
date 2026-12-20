"""Private reviews. Only the signed-in Studio may authorize a specific immutable preview."""
import hashlib
import json
import re
import ast
import ipaddress
import socket
from urllib.parse import urlsplit, urljoin

import requests
from bs4 import BeautifulSoup

BUCKET = "fetchup-editorial"
SUFFIX = re.compile(r"complete setup guide|setup guide,? features|features (?:&|and) use cases", re.I)
CLAIM = re.compile(r"(?<!\w)(?:\d+(?:\.\d+)?\s*%|[$€£]\d[\d,.]*|v?\d+\.\d+(?:\.\d+)?\+?)", re.I)


def verify_link(url):
    """Only follow public HTTPS links. Never forward WordPress credentials."""
    for _ in range(4):
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname or parts.username or parts.port not in (443, None):
            raise ValueError("Expected a public HTTPS source")
        if not all(ipaddress.ip_address(x[4][0]).is_global for x in socket.getaddrinfo(parts.hostname, 443)):
            raise ValueError("Source is not public")
        with requests.get(url, timeout=10, stream=True, allow_redirects=False,
                          headers={"User-Agent": "FetchUp-Editorial/1.0"}) as response:
            if response.is_redirect:
                url = urljoin(url, response.headers["Location"])
                continue
            if response.status_code != 200:
                raise ValueError(f"Source returned HTTP {response.status_code}")
            return url
    raise ValueError("Excessive redirects in source")


def check_copy(draft, excerpt):
    doc = BeautifulSoup(draft.wp_content, "html.parser")
    body = doc.get_text(" ", strip=True)
    if SUFFIX.search(draft.wp_title) or "setup-guide-features-use-cases" in draft.wp_slug:
        raise ValueError("Use a problem-specific title and slug")
    if re.search(r"resourcedossier|@?openstack ?daily|100% private|zero.latency", body, re.I):
        raise ValueError("Remove internal labels, old branding or unsupported absolutes")
    seen = set()
    for node in doc.select("h2,h3,p,li"):
        for sentence in re.split(r"(?<=[.!?])\s+", node.get_text(" ", strip=True)):
            key = re.sub(r"^\d+[.)]?\s*", "", sentence.casefold()).strip()
            if len(key) < 12 and node.name not in ("h2", "h3"):
                continue
            if key in seen:
                raise ValueError("Repeated sentence or heading")
            seen.add(key)
    if len(doc.select("h2")) > 1:
        sections = set()
        for heading in doc.select("h2"):
            heading_text = re.sub(r"^\d+\W+", "", heading.get_text(" ", strip=True).lower())
            if heading_text in sections:
                raise ValueError("Repeated section")
            sections.add(heading_text)
    for code in doc.select("pre code.language-python"):
        ast.parse(code.get_text())
    if doc.pre and not re.search("illustrative|untested|not executed", body, re.I):
        raise ValueError("Label examples as illustrative and untested")
    prose = " ".join([draft.wp_title, draft.seo_description, body])
    for value in CLAIM.findall(prose):
        if not re.search(r"(?<![\w.])"+re.escape(value)+r"(?!\w)", excerpt, re.I):
            raise ValueError(f"Missing source evidence for {value}")
    for command in re.findall(r"(?:pip3? install|npm (?:i|install)|uv pip install)\s+[^\s;]+", prose):
        if command not in excerpt:
            raise ValueError("Installation command is not in the source")
    return sorted({a["href"] for a in doc.select("a[href]") if not a["href"].startswith("#")})


def storage(sb):
    buckets = sb.storage
    if not any(b.id == BUCKET for b in buckets.list_buckets()):
        buckets.create_bucket(BUCKET, options={"public": False})
    if buckets.get_bucket(BUCKET).public is not False:
        raise ValueError("Review bucket must be private")
    return buckets.from_(BUCKET)


def save_preview(sb, job_id, preview):
    raw = json.dumps(preview, ensure_ascii=False, sort_keys=True).encode()
    storage(sb).upload(f"{job_id}/preview.json", raw,
                       file_options={"content-type": "application/json", "upsert": "true", "cache-control": "0"})
    return hashlib.sha256(raw).hexdigest()


def approved_preview(sb, job_id, revision):
    if not re.fullmatch("[0-9a-f]{64}", revision):
        raise ValueError("Review the exact draft in Studio before publishing")
    bucket = storage(sb)
    raw = bucket.download(f"{job_id}/preview.json")
    if hashlib.sha256(raw).hexdigest() != revision:
        raise ValueError("Preview changed. Review the latest revision")
    receipt = json.loads(bucket.download(f"{job_id}/approved-{revision}.json"))
    if receipt.get("revision") != revision or receipt.get("job") != job_id:
        raise ValueError("Missing Studio approval")
    data = json.loads(raw)
    for link in data["links"]:
        if verify_link(link["url"]) != link["final"]:
            raise ValueError("Source destination changed. Regenerate and review")
    # Atomic create. On ambiguous network failure reconcile WordPress before unlocking.
    bucket.upload(f"{job_id}/publication.json", json.dumps(receipt).encode(),
                  file_options={"content-type": "application/json", "upsert": "false"})
    return data
