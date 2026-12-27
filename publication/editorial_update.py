#!/usr/bin/env python3
"""Approved FetchUp editorial consolidation, title/H1/SEO sync, and author bio update.

- Pure WordPress REST API (no WP-CLI / nginx assumptions).
- Strictly enforces TLS verification (--force-tls-verify).
- Encrypts & decrypt-verifies an AES-256-PBKDF2 backup BEFORE any write.
- Auto-rolls back on ANY error or failed QA assertion.
- Never logs credentials, tokens, or plaintext private backups.
- Keeps permalinks/slugs, Snippet 20, SureCookie, AdSense, bauval.org,
  Yinh9zFijwo / Q-c7lwc2G6U (pending separate owner decision), and all
  unrelated settings completely untouched.
"""

from __future__ import annotations

import argparse
import html as _html
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

CONFIRM_PHRASE = "APPLY_FETCHUP_EDITORIAL"

APPROVED_POST_TITLES: dict[int, str] = {
    2639: "Build an AI Swarm with AgentJam",
    2661: "Meta Code Proof: Setup & Use Cases",
    2667: "Build a Private Local AI Telegram Bot",
    2680: "Debug Long Logs with Context Mode",
    2683: "Prevent Duplicate AI Refunds with Idempotency",
    2684: "Find Missing Kubernetes Logs After a Crash",
}

APPROVED_AUTHOR_BIO = (
    "FetchUp publishes clear, source-linked technical guides on AI agents, software debugging, "
    "cloud infrastructure, Kubernetes, local LLMs, and modern web engineering. Articles link "
    "primary documentation and official repositories so readers can verify setup steps and "
    "trade-offs directly."
)

# --- Deterministic consolidated HTML blocks (approved in fetchup_editorial_adstxt_review.md) ---

TOC_2644 = """<nav class="toc" aria-label="Table of Contents">
<h4>Table of Contents</h4>
<ul>
<li><a href="#s1">01. What Vigilo Is &amp; Why Developers Use It</a></li>
<li><a href="#s2">02. Key Features &amp; Architecture Overview</a></li>
<li><a href="#s3">03. Step-by-Step Installation &amp; Setup</a></li>
<li><a href="#s4">04. Practical Real-World Use Cases</a></li>
<li><a href="#s5">05. Comparison vs. Paid Alternatives</a></li>
<li><a href="#s6">06. Pros, Limitations &amp; Target Audience</a></li>
<li><a href="#s7">07. Frequently Asked Questions</a></li>
</ul>
</nav>"""

FAQ_2644 = """<div class="section-block" id="s7">
<h2>07. Frequently Asked Questions</h2>
<div class="faq-item">
<h3>Is Vigilo safe to run against production environments?</h3>
<p>Yes, provided you configure your scan intensity appropriately. Vigilo aims to assess surface availability and configurations, but scanning sensitive legacy endpoints should be scheduled during off-peak maintenance windows.</p>
</div>
<div class="faq-item">
<h3>Who develops and maintains Vigilo?</h3>
<p>Vigilo is published and maintained by CERT-EU, the institutional cybersecurity team responsible for protecting the infrastructure of European Union institutions, under their official GitHub organization (<code>certeu</code>).</p>
</div>
<div class="faq-item">
<h3>What is the official source location for Vigilo?</h3>
<p>The official source code for Vigilo is hosted on GitHub at <a href="https://github.com/certeu/vigilo" target="_blank" rel="noopener"><code>https://github.com/certeu/vigilo</code></a> (EUPL-1.2 license). This repository is the primary distribution channel for the tool.</p>
</div>
<div class="faq-item">
<h3>How should organizations verify the authenticity of Vigilo distributions?</h3>
<p>Clone and audit the codebase strictly from the official CERT-EU repository at <code>https://github.com/certeu/vigilo</code>, and review upstream changes, commits, and security advisories regularly before running updates in downstream environments to avoid unauthorized third-party modifications.</p>
</div>
<div class="faq-item">
<h3>Can Vigilo replace third-party penetration testing entirely?</h3>
<p>No. While Vigilo replaces superficial discovery scans, it does not substitute human-led adversarial penetration tests that probe complex business logic, authorization flaws, or multi-stage social engineering vulnerabilities.</p>
</div>
</div>
"""

TOC_2661 = """<nav class="toc" aria-label="Table of Contents">
<h4>Table of Contents</h4>
<ul>
<li><a href="#s1">01. What is Meta Code Proof?</a></li>
<li><a href="#s2">02. Core Features &amp; Architecture</a></li>
<li><a href="#s3">03. Implementation &amp; Integration</a></li>
<li><a href="#s4">04. Practical Real-World Use Cases</a></li>
<li><a href="#s5">05. Comparison vs. Traditional Security Audits</a></li>
<li><a href="#s6">06. Limitations &amp; Best Practices</a></li>
<li><a href="#s7">07. Frequently Asked Questions</a></li>
<li><a href="#s8">08. Deep Implementation Details</a></li>
<li><a href="#s9">09. Troubleshooting Steps</a></li>
<li><a href="#s10">10. Advanced Technical FAQ</a></li>
</ul>
</nav>"""

CONSOLIDATED_2661 = """<div class="section-block" id="s8">
<h2>08. Deep Implementation Details</h2>
<p>Meta Code Proof shifts verification from probabilistic AI guessing to deterministic mathematical logic checking. Instead of relying solely on heuristic pattern matching or traditional testing, the workflow analyzes ASTs, encodes requirements into formal specifications, and maps them to verification theorems so execution paths can be checked against defined security invariants.</p>
<p>In practice, developers embed verification annotations alongside critical-path code so the proof engine can verify that modeled execution states satisfy the specified invariants.</p>
</div>
<div class="section-block" id="s9">
<h2>09. Troubleshooting Steps</h2>
<p>When integrating formal verification into existing pipelines, developers commonly encounter strict specification mismatches, unresolvable proof states, or timeout errors during complex checks:</p>
<ul>
<li><strong>Verify contracts first:</strong> Confirm preconditions and postconditions are explicitly defined, and ensure external dependencies expose formal interface contracts before running the proof engine.</li>
<li><strong>Inspect loops and recursion:</strong> Check loop invariants and recursive termination bounds; complex data structures often require explicit lemma declarations to guide the theorem prover.</li>
<li><strong>Narrow false positives:</strong> If a check flags a false positive, isolate the specific function scope and add tighter precondition assertions to restrict the evaluated state space.</li>
</ul>
</div>
<div class="section-block" id="s10">
<h2>10. Advanced Technical FAQ</h2>
<p><strong>Q: How does formal verification compare to a manual security audit?</strong><br />A: Automated mathematical logic checking evaluates every modeled execution path against written invariants, reducing human oversight gaps on formally specified properties. It works best alongside manual audits and QA for business logic and design review (note: verify the latest licensing, pricing, and benchmark claims directly against Meta&#8217;s official release documentation before relying on them in procurement).</p>
<p><strong>Q: What licensing model applies?</strong><br />A: Meta released the <code>code-proof</code> toolkit in December 2026; check the official project documentation for current license terms and supported languages before adopting it in production workflows.</p>
</div>
"""

TOC_2683 = """<nav class="toc" aria-label="Table of Contents">
<div class="toc-title">Table of Contents</div>
<ul>
<li><a href="#s1">01. The Mystery of the $50 Double Refund</a></li>
<li><a href="#s2">02. Understanding Outcome Uncertainty</a></li>
<li><a href="#s3">03. Deep Implementation: StripeClient, StripeObject &amp; Idempotency</a></li>
<li><a href="#s4">04. Testing and Troubleshooting the AI Pipeline</a></li>
<li><a href="#s5">05. Advanced FAQ: Data Serialization &amp; SDK Configuration</a></li>
</ul>
</nav>"""

CONSOLIDATED_2683 = """<div class="section-block" id="s3">
<h2>03. Deep Implementation: StripeClient, StripeObject &amp; Idempotency</h2>
<p>To prevent an AI agent from executing a double refund, transition from legacy global configuration (<code>stripe.api_key</code>) to the thread-safe <code>StripeClient</code> architecture in modern <code>stripe-python</code>: initialize an isolated client with <code>client = StripeClient("sk_test_...")</code>. When the agent triggers a refund, pass a stable UUID <code>idempotency_key</code> in the request options. If a network timeout causes a retry, Stripe recognizes the repeated key and returns the existing refund object instead of creating a second $50 refund—even if the agent loop fires again.</p>
<p>Every API resource returned by the SDK is a <code>StripeObject</code> subclass—purposely <strong>not</strong> a plain Python <code>dict</code>—so API field names such as <code>items</code> do not collide with native dictionary methods (e.g., <code>subscription.items</code>). Objects support attribute access (<code>customer.email</code>), subscript access (<code>customer["email"]</code>), and membership checks (<code>"email" in customer</code>). For preview or optional fields, use <code>getattr(customer, "field_name", None)</code> to tolerate absent attributes without raising <code>AttributeError</code>.</p>
<p>When passing refund state to logs or JSON-based agent tools, call <code>obj.to_dict()</code> for a recursive deep copy of native Python types, <code>obj.to_dict(for_json=True)</code> so types such as <code>Decimal</code> serialize cleanly to strings (preventing serialization errors that trigger unnecessary retries), or <code>obj.to_dict(recursive=False)</code> when you only need to inspect top-level fields.</p>
</div>
<div class="section-block" id="s4">
<h2>04. Testing and Troubleshooting the AI Pipeline</h2>
<p>Integration testing is the most reliable way to catch duplicate-refund bugs before production. The Stripe documentation recommends installing the local mock server with <code>go install github.com/stripe/stripe-mock@latest</code> to simulate API responses, response latency, and <code>StripeObject</code> transformations without touching live payment data or incurring financial risk.</p>
<p>Verify SDK versioning as well: the Stripe Python library requires <strong>Python 3.9+</strong> (Python 2.7 support was deprecated/dropped across SDK v5.5.0–v6.0.0). Keep dependencies current with <code>pip install --upgrade stripe</code> so dynamic initialization fixes are included. If an API response includes preview or undocumented fields missing from static SDK definitions, access them via subscript notation or <code>getattr</code> and verify them explicitly in tests.</p>
</div>
<div class="section-block" id="s5">
<h2>05. Advanced FAQ: Data Serialization &amp; SDK Configuration</h2>
<p><strong>Q: Why does my AI agent fail to parse a Stripe response as a dictionary?</strong><br />A: Every API resource is a <code>StripeObject</code> subclass, not a <code>dict</code>, preventing collisions with built-in methods like <code>subscription.items</code>. Call <code>obj.to_dict()</code> for a standard dictionary or <code>obj.to_dict(for_json=True)</code> for JSON-safe output (converting <code>Decimal</code> values to strings).</p>
<p><strong>Q: How do I handle preview or undocumented fields that appear in the Stripe Dashboard?</strong><br />A: The SDK initializes fields dynamically from API responses. Access them via subscript notation (e.g., <code>customer["new_preview_field"]</code>) or <code>getattr(customer, "field_name", None)</code> so agents do not crash with <code>AttributeError</code> if a field is absent.</p>
<p><strong>Q: What is the best way to verify an AI agent&#8217;s refund logic?</strong><br />A: Combine local <code>stripe-mock</code> tests with ledger inspection via <code>StripeClient</code> to verify the exact refund object ID. Use <code>obj.to_dict(recursive=False)</code> when you only need to confirm top-level refund status without crawling nested metadata.</p>
<p><strong>Q: Can I mutate a dictionary returned by <code>to_dict()</code> to update a Stripe resource?</strong><br />A: No. <code>.to_dict()</code> returns a deep copy; mutating it never alters the underlying <code>StripeObject</code> or calls the Stripe API. Always invoke the explicit update methods on <code>StripeClient</code>.</p>
<p><strong>Q: Why use <code>StripeClient</code> instead of global <code>stripe.api_key</code>?</strong><br />A: <code>StripeClient</code> (e.g., <code>client = StripeClient("sk_test_...")</code>) isolates credentials and configuration per instance for thread safety—essential when an AI agent handles multiple user sessions or accounts concurrently.</p>
</div>
"""


def transform_post_2644(raw: str) -> tuple[str, list[str]]:
    out = raw
    notes: list[str] = []
    # 1. Fix confirmed 404 GitHub org slug CERT-EU/vigilo -> certeu/vigilo
    out, n_repo = re.subn(r"https://github\.com/CERT-EU/vigilo", "https://github.com/certeu/vigilo", out, flags=re.I)
    if n_repo:
        notes.append(f"Fixed {n_repo} GitHub URL(s): CERT-EU/vigilo -> certeu/vigilo")
    # 2. Replace ToC with 7-section ToC
    out, n_toc = re.subn(r'<nav\s+class=["\']toc["\'][^>]*>.*?</nav>', TOC_2644, out, count=1, flags=re.I | re.S)
    assert n_toc == 1, "Post 2644 ToC block not found!"
    # 3. Replace sections 07, 08, 09 with single consolidated FAQ 07 (preserving bottom callout & Yinh9zFijwo pending decision)
    pat_s7_end = re.compile(
        r'<div\s+class=["\']section-block["\']\s+id=["\']s7["\']>.*?(?=<div\s+class=["\']fetchup-youtube-callout["\']\s+data-yt-pos=["\']bottom["\'])',
        re.I | re.S,
    )
    out, n_s7 = pat_s7_end.subn(FAQ_2644, out, count=1)
    assert n_s7 == 1, "Post 2644 sections 07-09 block not found!"
    notes.append("Consolidated sections 07, 08, and 09 into one 5-question FAQ 07")
    # 4. Clean stray duplicate closing </p> tags safely
    out, n_s1 = re.subn(r"(</p>)\s*</p>\s*(</div>)", r"\1\2", out, flags=re.I)
    out, n_s2 = re.subn(r"(</strong>)\s*</p>(\s*<p>)", r"\1\2", out, flags=re.I)
    if n_s1 or n_s2:
        notes.append(f"Cleaned {n_s1 + n_s2} stray closing </p> tag(s)")
    # 5. Remove corrupted inline FAQPage JSON-LD (preserve inline VideoObject pending Yinh9zFijwo decision)
    def _strip_faq_ld(m: re.Match[str]) -> str:
        return "" if '"FAQPage"' in m.group(0) else m.group(0)

    out, n_ld = re.subn(r'<script\b[^>]*type=["\']application/ld\+json["\'][^>]*>.*?</script>', _strip_faq_ld, out, flags=re.I | re.S)
    # Verify assertions
    assert "CERT-EU/vigilo" not in out
    assert "https://github.com/certeu/vigilo.git" in out
    assert "09. Frequently Asked Questions" not in out
    assert "08. Repository Architecture" not in out
    assert '"FAQPage"' not in out
    assert "Yinh9zFijwo" in out  # preserved pending separate owner decision
    assert "comparison-table" in out
    return out, notes


def transform_post_2661(raw: str) -> tuple[str, list[str]]:
    out = raw
    notes: list[str] = []
    # 1. Extract misplaced <footer> between 07 and 08 so we can move it to the bottom after 10
    m_foot = re.search(r"<footer\b[^>]*>.*?</footer>", out, flags=re.I | re.S)
    assert m_foot is not None, "Post 2661 footer not found!"
    footer_html = m_foot.group(0)
    out = out[: m_foot.start()] + out[m_foot.end() :]
    notes.append("Moved misplaced <footer> to end of article body")
    # 2. Replace ToC with 10-section ToC
    out, n_toc = re.subn(r'<nav\s+class=["\']toc["\'][^>]*>.*?</nav>', TOC_2661, out, count=1, flags=re.I | re.S)
    assert n_toc == 1, "Post 2661 ToC not found!"
    # 3. Replace duplicate triplets 08-10 + 11-13 with consolidated 08, 09, 10 + footer
    pat_s8_end = re.compile(
        r'<div\s+class=["\']section-block["\'][^>]*>\s*<h2[^>]*>08\.\s*Deep Implementation Details</h2>.*?(?=<div\s+class=["\']fetchup-youtube-callout["\']\s+data-yt-pos=["\']bottom["\'])',
        re.I | re.S,
    )
    out, n_dup = pat_s8_end.subn(CONSOLIDATED_2661 + footer_html + "\n", out, count=1)
    assert n_dup == 1, "Post 2661 duplicate triplets 08-13 not found!"
    notes.append("Consolidated duplicate H2 triplets (08-10 + 11-13) into sections 08, 09, and 10")
    # Verify assertions
    assert "11. Deep Implementation Details" not in out
    assert "12. Troubleshooting Steps" not in out
    assert "13. Advanced FAQ" not in out
    assert out.find("10. Advanced Technical FAQ") < out.find("<footer")
    assert "Q-c7lwc2G6U" in out  # preserved pending separate owner decision
    assert "@meta/code-proof" in out  # not silently rewritten pending fact-check choice
    return out, notes


def transform_post_2683(raw: str) -> tuple[str, list[str]]:
    out = raw
    notes: list[str] = []
    # 1. Replace ToC with 5-section ToC
    out, n_toc = re.subn(r'<nav\s+class=["\']toc["\'][^>]*>.*?</nav>', TOC_2683, out, count=1, flags=re.I | re.S)
    assert n_toc == 1, "Post 2683 ToC not found!"
    # 2. Replace overlapping 03-05 + 06-08 with consolidated 03, 04, 05
    pat_s3_end = re.compile(
        r'<div\s+class=["\']section-block["\'][^>]*>\s*<h2[^>]*>03\.\s*Deep Implementation:.*?(?=<div\s+class=["\']fetchup-youtube-callout["\']\s+data-yt-pos=["\']bottom["\'])',
        re.I | re.S,
    )
    out, n_cons = pat_s3_end.subn(CONSOLIDATED_2683, out, count=1)
    assert n_cons == 1, "Post 2683 sections 03-08 not found!"
    notes.append("Consolidated overlapping sections 03-05 + 06-08 into sections 03, 04, and 05")
    # 3. Align anchor label to match rendered label for the 6-minute video
    out, n_lbl = re.subn(
        r"Watch the 40-Second Short Breakdown on YouTube &rarr;",
        "Watch the walkthrough on YouTube &rarr;",
        out,
    )
    if n_lbl:
        notes.append(f"Updated {n_lbl} video link label(s) from '40-Second Short' to 'walkthrough'")
    # Verify assertions (zero lost commands/facts!)
    for required in (
        'client = StripeClient("sk_test_...")',
        "idempotency_key",
        "subscription.items",
        'customer["email"]',
        '"email" in customer',
        "obj.to_dict(for_json=True)",
        "obj.to_dict(recursive=False)",
        "go install github.com/stripe/stripe-mock@latest",
        "pip install --upgrade stripe",
        "Python 3.9+",
        "watch-ai-agent-refund-idempotency",
        "https://www.youtube.com/watch?v=LPiW8tW2vN8",
        "https://www.youtube.com/embed/LPiW8tW2vN8",
    ):
        assert required in out, f"Missing required fact/command in 2683: {required}"
    assert "06. Deep Implementation" not in out
    assert "contentUrl" not in out
    assert "ResourceDossier" not in out
    return out, notes


def canonical_wp_root(raw_url: str) -> str:
    url = (raw_url or "https://www.fetchup.xyz").strip().rstrip("/")
    parsed = urlparse(url)
    host = parsed.netloc or parsed.path
    if host == "fetchup.xyz":
        host = "www.fetchup.xyz"
    return f"https://{host}"


def encrypt_json(data: dict[str, Any], out_path: Path, passphrase: str) -> None:
    raw = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    env = os.environ.copy()
    env["__BACKUP_PASS"] = passphrase
    proc = subprocess.run(
        ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-salt", "-pass", "env:__BACKUP_PASS", "-out", str(out_path)],
        input=raw,
        env=env,
        capture_output=True,
    )
    if proc.returncode != 0:
        raise RuntimeError("Failed to encrypt private backup with openssl.")


def decrypt_json(in_path: Path, passphrase: str) -> dict[str, Any]:
    env = os.environ.copy()
    env["__BACKUP_PASS"] = passphrase
    proc = subprocess.run(
        ["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-pass", "env:__BACKUP_PASS", "-in", str(in_path)],
        env=env,
        capture_output=True,
    )
    if proc.returncode != 0:
        raise RuntimeError("Failed to decrypt private backup.")
    return json.loads(proc.stdout.decode("utf-8"))


class WPRest:
    def __init__(self, root: str, user: str, pwd: str) -> None:
        self.root = root.rstrip("/")
        self.s = requests.Session()
        self.s.auth = (user, pwd)
        self.s.verify = True  # Strictly enforce TLS verification.
        self.s.headers.update({"User-Agent": "FetchUp-Editorial-Update/1.0"})

    def get(self, path: str, params: dict[str, Any] | None = None) -> requests.Response:
        return self.s.get(f"{self.root}/{path.lstrip('/')}", params=params, timeout=30)

    def post(self, path: str, payload: dict[str, Any]) -> requests.Response:
        return self.s.post(f"{self.root}/{path.lstrip('/')}", json=payload, timeout=30)


def check_live(root: str, path: str) -> dict[str, Any]:
    r = requests.get(f"{root}{path}", headers={"User-Agent": "Mozilla/5.0 FetchUpEditorialQA/1.0"}, timeout=25)
    body = r.text
    titles = [_html.unescape(t).strip() for t in re.findall(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)]
    descs = [_html.unescape(d).strip() for d in re.findall(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)["\']', body, re.I)]
    h1s = [_html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h))).strip() for h in re.findall(r"<h1[^>]*>(.*?)</h1>", body, re.I | re.S)]
    h2s = [_html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h))).strip() for h in re.findall(r"<h2[^>]*>(.*?)</h2>", body, re.I | re.S)]
    return {
        "path": path,
        "http": r.status_code,
        "title_count": len(titles),
        "title": titles[0] if titles else "",
        "desc_count": len(descs),
        "h1_count": len(h1s),
        "h1": h1s[0] if h1s else "",
        "h2s": h2s,
        "has_surecookie": "surecookie" in body.lower(),
        "has_adsense": "ca-pub-3962228097046772" in body,
        "has_bauval": "bauval.org" in body,
        "raw_html": body,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["apply", "rollback", "indexnow"], required=True)
    ap.add_argument("--confirm-apply", default="")
    ap.add_argument("--out-dir", default="editorial_out")
    ap.add_argument("--backup-file", default="")
    ap.add_argument("--changed-urls-file", default="")
    args = ap.parse_args()

    root = canonical_wp_root(os.environ.get("WP_URL", "https://www.fetchup.xyz"))
    user = os.environ.get("WP_USERNAME", "")
    pwd = os.environ.get("WP_APP_PASSWORD", "")
    passphrase = os.environ.get("BACKUP_PASSPHRASE", "")
    if not user or not pwd:
        print("ERROR: WP_USERNAME and WP_APP_PASSWORD required.", file=sys.stderr)
        return 2
    client = WPRest(root, user, pwd)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.mode == "indexnow":
        urls = json.loads(Path(args.changed_urls_file).read_text(encoding="utf-8"))
        ok = True
        for u in urls:
            if not u.startswith(root + "/"):
                continue
            r = client.post("wp-json/indexnow/v_1.0.4/submitUrl", {"url": u})
            print(f"IndexNow submit {u}: HTTP {r.status_code}")
            if r.status_code not in (200, 201, 202, 204):
                ok = False
        return 0 if ok else 1

    if args.mode == "rollback":
        if not passphrase or not args.backup_file:
            print("ERROR: BACKUP_PASSPHRASE and --backup-file required.", file=sys.stderr)
            return 2
        b = decrypt_json(Path(args.backup_file), passphrase)
        if "user_1" in b:
            r = client.post("wp-json/wp/v2/users/1", {"description": b["user_1"]["description"]})
            print(f"Restored user 1 bio: HTTP {r.status_code}")
        for pid_str, pdata in (b.get("posts") or {}).items():
            r = client.post(f"wp-json/wp/v2/posts/{pid_str}", {"title": pdata["title_raw"], "content": pdata["content_raw"]})
            print(f"Restored post {pid_str}: HTTP {r.status_code}")
        return 0

    if args.confirm_apply != CONFIRM_PHRASE:
        print(f"REFUSING apply: pass --confirm-apply {CONFIRM_PHRASE}", file=sys.stderr)
        return 2
    if len(passphrase) < 12:
        print("REFUSING apply: BACKUP_PASSPHRASE (>=12 chars) required.", file=sys.stderr)
        return 2

    target_ids = sorted(set(APPROVED_POST_TITLES.keys()) | {2644})
    backup: dict[str, Any] = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "root": root,
        "user_1": {},
        "posts": {},
    }
    updates: dict[int, dict[str, Any]] = {}
    changed_urls: list[str] = []

    # 1. Read & back up User 1
    ur = client.get("wp-json/wp/v2/users/1", params={"context": "edit"})
    if ur.status_code != 200:
        print(f"ERROR: Could not read user 1 (HTTP {ur.status_code})", file=sys.stderr)
        return 1
    u1 = ur.json()
    old_bio = str(u1.get("description") or "")
    backup["user_1"] = {"name": u1.get("name"), "slug": u1.get("slug"), "description": old_bio}
    bio_needs_update = old_bio.strip() != APPROVED_AUTHOR_BIO.strip()

    # 2. Read, back up, and transform each target post
    transformers = {
        2644: transform_post_2644,
        2661: transform_post_2661,
        2683: transform_post_2683,
    }
    for pid in target_ids:
        pr = client.get(f"wp-json/wp/v2/posts/{pid}", params={"context": "edit"})
        if pr.status_code != 200:
            print(f"ERROR: Could not read post {pid} (HTTP {pr.status_code})", file=sys.stderr)
            return 1
        pj = pr.json()
        old_title = str((pj.get("title") or {}).get("raw") or "")
        old_content = str((pj.get("content") or {}).get("raw") or "")
        link = str(pj.get("link") or "")
        backup["posts"][str(pid)] = {"slug": pj.get("slug"), "link": link, "title_raw": old_title, "content_raw": old_content}

        payload: dict[str, Any] = {}
        notes: list[str] = []
        if pid in APPROVED_POST_TITLES and old_title != APPROVED_POST_TITLES[pid]:
            payload["title"] = APPROVED_POST_TITLES[pid]
            notes.append(f"title: {old_title!r} -> {APPROVED_POST_TITLES[pid]!r}")
        if pid in transformers:
            new_content, tnotes = transformers[pid](old_content)
            if new_content != old_content:
                payload["content"] = new_content
                notes.extend(tnotes)
        if payload:
            updates[pid] = {"payload": payload, "link": link, "notes": notes}
            print(f"Prepared post {pid}: " + "; ".join(notes))

    # 3. Encrypt & round-trip verify private backup BEFORE any write!
    enc_path = out_dir / "fetchup_editorial_backup.json.enc"
    encrypt_json(backup, enc_path, passphrase)
    rt = decrypt_json(enc_path, passphrase)
    assert set(rt["posts"].keys()) == set(backup["posts"].keys())
    assert rt["user_1"]["description"] == old_bio
    print(f"Encrypted private backup verified: {enc_path.name} ({enc_path.stat().st_size} bytes)")

    # 4. Apply approved writes with auto-rollback on ANY error or QA failure
    applied_posts: list[int] = []
    bio_applied = False
    try:
        if bio_needs_update:
            r = client.post("wp-json/wp/v2/users/1", {"description": APPROVED_AUTHOR_BIO})
            if r.status_code not in (200, 201):
                raise RuntimeError(f"User 1 bio update failed: HTTP {r.status_code}")
            bio_applied = True
            print("Updated User 1 (FetchUp) author bio.")

        for pid, entry in updates.items():
            r = client.post(f"wp-json/wp/v2/posts/{pid}", entry["payload"])
            if r.status_code not in (200, 201):
                raise RuntimeError(f"Post {pid} update failed: HTTP {r.status_code}")
            applied_posts.append(pid)
            changed_urls.append(entry["link"])
            print(f"Updated post {pid} ({entry['link']}).")

        # 5. Live HTTP QA verification across changed posts + / + /author/pankaj/
        qa_rows = []
        failures = []
        for pid in target_ids:
            link = backup["posts"][str(pid)]["link"]
            path = urlparse(link).path
            info = check_live(root, path)
            qa_rows.append({k: v for k, v in info.items() if k != "raw_html"})
            expected_h1 = APPROVED_POST_TITLES.get(pid)
            if info["http"] != 200 or info["title_count"] != 1 or info["desc_count"] != 1 or info["h1_count"] != 1:
                failures.append(f"{path}: HTTP={info['http']} t={info['title_count']} d={info['desc_count']} h1={info['h1_count']}")
            if expected_h1 and info["h1"] != expected_h1:
                failures.append(f"{path}: H1 mismatch got={info['h1']!r} exp={expected_h1!r}")
            if not (info["has_surecookie"] and info["has_adsense"] and info["has_bauval"]):
                failures.append(f"{path}: missing SC/AdS/Bauval")
            if pid == 2644:
                if "CERT-EU/vigilo" in info["raw_html"] or "https://github.com/certeu/vigilo" not in info["raw_html"]:
                    failures.append(f"{path}: certeu/vigilo link fix failed")
                if any("09. Frequently Asked Questions" in h for h in info["h2s"]):
                    failures.append(f"{path}: duplicate FAQ 09 still present")
            if pid == 2661:
                if any(h.startswith(("11.", "12.", "13.")) for h in info["h2s"]):
                    failures.append(f"{path}: duplicate triplet 11-13 still present")
            if pid == 2683:
                if any(h.startswith("06.") for h in info["h2s"]):
                    failures.append(f"{path}: overlapping section 06 still present")
                if "watch-ai-agent-refund-idempotency" not in info["raw_html"]:
                    failures.append(f"{path}: watch-page link lost")
                if "watch?v=LPiW8tW2vN8" not in info["raw_html"]:
                    failures.append(f"{path}: watch?v=LPiW8tW2vN8 lost")

        # Check homepage + author bio
        home = check_live(root, "/")
        if home["http"] != 200 or home["h1_count"] != 1:
            failures.append("/: homepage check failed")
        if bio_needs_update:
            # Verify via REST public users/1 (author archive template may not show bio)
            pu = requests.get(f"{root}/wp-json/wp/v2/users/1", timeout=20).json()
            if APPROVED_AUTHOR_BIO[:40] not in str(pu.get("description") or ""):
                failures.append("users/1: updated bio not reflected")

        (out_dir / "editorial_qa.json").write_text(json.dumps(qa_rows, indent=2) + "\n", encoding="utf-8")
        if failures:
            raise RuntimeError("Editorial QA gate failed: " + " | ".join(failures))
    except Exception as exc:
        print(f"ERROR ({exc}) — rolling back automatically!", file=sys.stderr)
        if bio_applied:
            client.post("wp-json/wp/v2/users/1", {"description": old_bio})
        for pid in applied_posts:
            pdata = backup["posts"][str(pid)]
            client.post(f"wp-json/wp/v2/posts/{pid}", {"title": pdata["title_raw"], "content": pdata["content_raw"]})
        print("Rollback executed.", file=sys.stderr)
        return 1

    unique_changed = sorted(set(changed_urls))
    (out_dir / "changed_urls.json").write_text(json.dumps(unique_changed, indent=2) + "\n", encoding="utf-8")
    print(f"Editorial apply + HTTP QA PASSED. Changed canonical post URLs: {len(unique_changed)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
