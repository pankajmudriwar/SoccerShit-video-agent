#!/usr/bin/env python3
"""FetchUp Production SEO dry-run / deploy / rollback helper (pure WordPress REST API).

- Does NOT assume WP-CLI or nginx access.
- Defaults to strictly read-only `dry_run` mode.
- NEVER logs credentials, Authorization headers, IndexNow keys, or raw private backups.
- Requires explicit `--confirm-apply APPLY_FETCHUP_SEO` AND `BACKUP_PASSPHRASE` env var
  (to AES-256-PBKDF2 encrypt backups before any production write) for `apply` mode.
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

ROOT_DIR = Path(__file__).resolve().parent
PLAN_PATH = ROOT_DIR / "seo_content_plan.json"
COMPILE_PHP = ROOT_DIR / "compile.php"

CONFIRM_PHRASE = "APPLY_FETCHUP_SEO"

# Conservative redaction rules for sanitized artifacts uploaded from a public repo.
SECRET_PATTERNS = [
    (re.compile(r"(?i)(authorization\s*[:=]\s*basic\s+)[A-Za-z0-9+/=]+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{16,}"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(api[_-]?key|secret|password|token|passphrase)(\s*['\"]?\s*[:=]\s*['\"]?)([^'\"\s,;\}]{8,})"), r"\1\2[REDACTED]"),
    (re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"AIza[0-9A-Za-z\-_]{30,}"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"sk-[A-Za-z0-9\-_]{20,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"\b[0-9a-f]{32}\b"), "[REDACTED_HEX32]"),
    (re.compile(r"\b(?!admin@fetchup\.xyz\b)[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
]


def redact_text(text: str) -> str:
    """Scrub likely secrets/tokens/keys/private emails before writing any log or artifact."""
    out = text
    # Also redact exact runtime secret values if present in env.
    for env_key in ("WP_APP_PASSWORD", "WP_USERNAME", "BACKUP_PASSPHRASE"):
        val = os.environ.get(env_key, "")
        if val and len(val) >= 4:
            out = out.replace(val, f"[REDACTED_{env_key}]")
    for pat, repl in SECRET_PATTERNS:
        out = pat.sub(repl, out)
    return out


def canonical_wp_root(raw_url: str) -> str:
    url = (raw_url or "https://www.fetchup.xyz").strip().rstrip("/")
    parsed = urlparse(url)
    host = parsed.netloc or parsed.path
    if host == "fetchup.xyz":
        host = "www.fetchup.xyz"
    scheme = parsed.scheme if parsed.scheme in ("http", "https") else "https"
    if host == "www.fetchup.xyz":
        scheme = "https"
    return f"{scheme}://{host}"


def tls_verify() -> bool:
    return os.environ.get("WP_TLS_INSECURE", "").strip().lower() not in ("1", "true", "yes")


class WPRestClient:
    def __init__(self, root: str, username: str, app_password: str, verify: bool = True) -> None:
        self.root = root.rstrip("/")
        self.session = requests.Session()
        self.session.auth = (username, app_password)
        self.session.verify = verify
        self.session.headers.update({"User-Agent": "FetchUp-SEO-Deploy/1.0"})

    def get(self, path: str, params: dict[str, Any] | None = None) -> requests.Response:
        return self.session.get(f"{self.root}/{path.lstrip('/')}", params=params, timeout=30)

    def post(self, path: str, payload: dict[str, Any]) -> requests.Response:
        return self.session.post(f"{self.root}/{path.lstrip('/')}", json=payload, timeout=30)

    def put(self, path: str, payload: dict[str, Any]) -> requests.Response:
        return self.session.put(f"{self.root}/{path.lstrip('/')}", json=payload, timeout=30)


def extract_assets_php(snippet_code: str) -> str | None:
    """Extract the existing `$assets = array (...);` or `$assets = [...];` literal from active snippet."""
    m = re.search(r"function\s+od_asset\s*\([^)]*\)\s*\{\s*\$assets\s*=\s*(.*?);\s*return\s+\$assets", snippet_code, re.S)
    if m:
        return m.group(1).strip()
    return None


def compile_candidate_snippet(assets_expr: str | None) -> tuple[str, list[str]]:
    """Compile publication/fetchup via publication/compile.php and lint with php -l."""
    warnings: list[str] = []
    proc = subprocess.run(["php", str(COMPILE_PHP)], capture_output=True, text=True, check=True)
    compiled = proc.stdout
    if "__ASSETS__" in compiled:
        if assets_expr:
            compiled = compiled.replace("__ASSETS__", assets_expr, 1)
        else:
            warnings.append("Could not extract __ASSETS__ map from active snippet; used empty array placeholder for diff inspection.")
            compiled = compiled.replace("__ASSETS__", "[]", 1)
    # Strip opening <?php tag only for Code Snippets API comparison/import; lint WITH <?php first.
    with tempfile.NamedTemporaryFile("w", suffix=".php", delete=False, encoding="utf-8") as tmp:
        tmp.write(compiled)
        tmp_path = Path(tmp.name)
    try:
        lint = subprocess.run(["php", "-l", str(tmp_path)], capture_output=True, text=True)
        if lint.returncode != 0:
            raise RuntimeError(f"Compiled snippet failed php -l: {lint.stdout} {lint.stderr}")
    finally:
        tmp_path.unlink(missing_ok=True)
    body = re.sub(r"^\s*<\?php\s*", "", compiled, count=1)
    return body, warnings


def normalize_for_diff(code: str) -> list[str]:
    return [line.rstrip() + "\n" for line in code.replace("\r\n", "\n").splitlines()]


def summarize_snippet_match(snippets: list[dict[str, Any]]) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Locate active FetchUp edition snippet and any competing styling/profile snippets."""
    matches = []
    for s in snippets:
        code = str(s.get("code") or "")
        name = str(s.get("name") or "")
        if "od_render" in code or "fetchup-edition" in code or "od_graph" in code or "fetchup" in name.lower():
            matches.append(s)
    active_edition = None
    for s in matches:
        code = str(s.get("code") or "")
        if s.get("active") and "od_render" in code and "od_graph" in code:
            active_edition = s
            break
    if active_edition is None:
        for s in matches:
            if s.get("active") and "od_render" in str(s.get("code") or ""):
                active_edition = s
                break
    return active_edition, matches


def propose_minimal_content_patch(post_id: int, raw: str) -> tuple[str, list[str]]:
    """Apply ONLY safe, surgical, idempotent content repairs to a post's raw HTML."""
    updated = raw
    notes: list[str] = []

    if post_id == 2639:
        new_val, n = re.subn(r"<div>\s*(?:&nbsp;|\s)*\|\s*(?:&nbsp;|\s)*(<a\b)", r"<div>\1", updated, flags=re.I)
        if n:
            updated = new_val
            notes.append(f"Removed {n} dangling leading '|' separator(s) in fetchup-youtube-callout.")

    if post_id == 2680:
        new_val, n = re.subn(
            r"(<a[^>]+fetchup\.xyz/category/technology/[^>]*>FetchUp Technology</a>)\s+and more short walkthroughs on\s+(?:<a[^>]+@openstackdaily[^>]*>.*?</a>\s*)?\.",
            r"\1.",
            updated,
            flags=re.I | re.S,
        )
        if n:
            updated = new_val
            notes.append(f"Fixed {n} dangling former-profile walkthrough sentence(s).")

    if post_id == 2683:
        new_val, n = re.subn(r"\bThe ResourceDossier recommends\b", "The Stripe documentation recommends", updated)
        if n:
            updated = new_val
            notes.append(f"Replaced {n} leaked 'ResourceDossier' internal phrase(s).")
        new_val, n = re.subn(
            r',\s*"contentUrl"\s*:\s*"https://www\.youtube\.com/[^"]*"',
            "",
            updated,
        )
        if n:
            updated = new_val
            notes.append(f"Omitted {n} non-direct YouTube contentUrl field(s) from inline VideoObject (kept embedUrl).")
        new_val, n = re.subn(
            r"https://www\.youtube\.com/shorts/LPiW8tW2vN8",
            "https://www.youtube.com/watch?v=LPiW8tW2vN8",
            updated,
        )
        if n:
            updated = new_val
            notes.append(f"Normalized {n} shorts/LPiW8tW2vN8 URL(s) to watch?v=LPiW8tW2vN8.")
        if "watch-ai-agent-refund-idempotency" not in updated:
            link_html = (
                '<p class="fetchup-watch-link"><strong>Video walkthrough:</strong> '
                'Watch the chaptered 6-minute sandbox demo on our '
                '<a href="https://www.fetchup.xyz/watch-ai-agent-refund-idempotency/">'
                'Prevent Duplicate AI Refunds video page</a>.</p>'
            )
            m = re.search(r'(<div\b[^>]*class="[^"]*fetchup-youtube-callout[^"]*"[^>]*>.*?</div>\s*</div>)', updated, re.I | re.S)
            if m:
                updated = updated[: m.end()] + "\n" + link_html + updated[m.end() :]
                notes.append("Inserted contextual link to /watch-ai-agent-refund-idempotency/ after video callout.")
            else:
                notes.append("SKIPPED watch-page link insert: expected callout anchor not found (manual placement needed).")

    if post_id in (2667, 2678, 2684):
        new_val, n = re.subn(
            r'<div\b[^>]*class=["\'][^"\']*fetchup-youtube-callout[^"\']*["\'][^>]*>(?:(?!<a\b).)*?</div>\s*</div>',
            "",
            updated,
            flags=re.I | re.S,
        )
        if n:
            updated = new_val
            notes.append(f"Removed {n} empty 'Watch the Visual Breakdown' callout box(es) with zero links.")

    return updated, notes


def inspect_public_page(root: str, path: str, verify: bool) -> dict[str, Any]:
    url = f"{root}{path}"
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0 FetchUpSEOCheck/1.0"}, allow_redirects=False, timeout=25, verify=verify)
    html = r.text
    titles = [t.strip() for t in re.findall(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)]
    descs = re.findall(r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']*)["\']', html, re.I)
    if not descs:
        descs = re.findall(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+name=["\']description["\']', html, re.I)
    canon = re.findall(r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']*)["\']', html, re.I)
    robots = re.findall(r'<meta[^>]+name=["\']robots["\'][^>]+content=["\']([^"\']*)["\']', html, re.I)
    h1s = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h)).strip() for h in re.findall(r"<h1[^>]*>(.*?)</h1>", html, re.I | re.S)]
    imgs = re.findall(r"<img\b[^>]*>", html, re.I)
    missing_alt = sum(1 for im in imgs if not re.search(r"\balt\s*=", im, re.I))
    empty_alt = sum(1 for im in imgs if re.search(r'\balt\s*=\s*["\']\s*["\']', im, re.I))
    nonempty_alt = len(imgs) - missing_alt - empty_alt
    lds = re.findall(r'<script[^>]+ld\+json[^>]*>(.*?)</script>', html, re.I | re.S)
    video_objs = []
    for ld in lds:
        try:
            obj = json.loads(ld)
            nodes = obj.get("@graph", [obj]) if isinstance(obj, dict) else []
            for n in nodes:
                if isinstance(n, dict) and n.get("@type") == "VideoObject":
                    video_objs.append(n)
        except Exception:
            pass
    has_video_schema = len(video_objs) > 0
    video_embed_ok = any(v.get("embedUrl") == "https://www.youtube.com/embed/LPiW8tW2vN8" for v in video_objs)
    video_has_content_url = any("contentUrl" in v for v in video_objs)
    video_clip_count = sum(len(v.get("hasPart") or []) for v in video_objs)
    return {
        "url": url,
        "http": r.status_code,
        "title_count": len(titles),
        "title": titles[0] if titles else "",
        "desc_count": len(descs),
        "desc": descs[0] if descs else "",
        "canonical": canon[0] if canon else "",
        "robots": robots[0] if robots else "",
        "h1_count": len(h1s),
        "h1": h1s[0] if h1s else "",
        "img_total": len(imgs),
        "img_missing_alt": missing_alt,
        "img_empty_alt": empty_alt,
        "img_nonempty_alt": nonempty_alt,
        "has_surecookie": "surecookie" in html.lower(),
        "has_react": "react-dom" in html.lower(),
        "has_adsense": "ca-pub-3962228097046772" in html,
        "has_bauval": "bauval.org" in html,
        "has_video_schema": has_video_schema,
        "video_obj_count": len(video_objs),
        "video_embed_ok": video_embed_ok,
        "video_has_content_url": video_has_content_url,
        "video_clip_count": video_clip_count,
        "has_dangling_pipe": "<div> &nbsp;|&nbsp;" in html,
        "has_dangling_walkthrough": "short walkthroughs on ." in html,
        "has_resourcedossier_leak": "ResourceDossier" in html,
    }


def encrypt_json(data: dict[str, Any], out_path: Path, passphrase: str) -> None:
    """Encrypt backup JSON with AES-256-CBC + PBKDF2; never writes plaintext backup to disk."""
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
        raise RuntimeError("Failed to decrypt private backup with openssl (check BACKUP_PASSPHRASE).")
    return json.loads(proc.stdout.decode("utf-8"))


def run_dry_run(client: WPRestClient, plan: dict[str, Any], out_dir: Path, verify: bool) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    report: list[str] = [
        "# FetchUp Production SEO — Read-Only Dry Run Report",
        f"- Generated: {datetime.now(timezone.utc).isoformat()}",
        f"- Target: `{client.root}`",
        "- Mode: **`dry_run` (ZERO production writes performed)**",
        "",
        "## 1. REST API Permissions Check",
    ]

    me_r = client.get("wp-json/wp/v2/users/me", params={"context": "edit"})
    if me_r.status_code != 200:
        report.append(f"- `wp/v2/users/me`: HTTP `{me_r.status_code}` (AUTH FAILED — aborting further authenticated checks)")
        (out_dir / "dry_run_report.md").write_text(redact_text("\n".join(report)) + "\n", encoding="utf-8")
        print(f"ERROR: wp/v2/users/me returned HTTP {me_r.status_code}", file=sys.stderr)
        return 1
    me = me_r.json()
    caps = me.get("capabilities") or {}
    needed_caps = ["edit_posts", "edit_published_posts", "edit_pages", "manage_categories", "manage_options"]
    cap_status = {c: bool(caps.get(c)) for c in needed_caps}
    report.append(f"- `wp/v2/users/me`: HTTP `200`, capabilities: `{json.dumps(cap_status)}`")

    # Code Snippets check
    sn_r = client.get("wp-json/code-snippets/v1/snippets")
    report.append(f"- `code-snippets/v1/snippets`: HTTP `{sn_r.status_code}`")
    active_snippet = None
    all_related = []
    if sn_r.status_code == 200:
        snippets = sn_r.json()
        if isinstance(snippets, list):
            active_snippet, all_related = summarize_snippet_match(snippets)
            report.append(f"  - Total snippets: `{len(snippets)}`; FetchUp-related: `{len(all_related)}`")
            for s in all_related:
                is_active_ed = active_snippet is not None and s.get("id") == active_snippet.get("id")
                label = str(s.get("name") or "") if is_active_ed else "[non-edition-snippet]"
                report.append(
                    f"  - Snippet ID `{s.get('id')}` | active=`{s.get('active')}` | scope=`{s.get('scope')}` | name=`{label}` | bytes=`{len(str(s.get('code') or ''))}`"
                )
    else:
        report.append("  - WARNING: Code Snippets REST endpoint unavailable or forbidden; snippet diff cannot run.")

    # SureRank & IndexNow read-only probes (never read or log IndexNow apiKey!)
    sr_r = client.get("wp-json/surerank/v1/post/settings", params={"post_id": 2639})
    report.append(f"- `surerank/v1/post/settings?post_id=2639`: HTTP `{sr_r.status_code}`")
    idx_r = client.get("wp-json/indexnow/v_1.0.4/getStats")
    report.append(f"- `indexnow/v_1.0.4/getStats`: HTTP `{idx_r.status_code}` (apiKey intentionally NOT requested)")

    # Compile & diff snippet
    report.append("\n## 2. Active Code Snippet vs `publication/fetchup/` Diff")
    snippet_diff_text = ""
    if active_snippet:
        live_code = str(active_snippet.get("code") or "")
        assets_expr = extract_assets_php(live_code)
        candidate_code, warnings = compile_candidate_snippet(assets_expr)
        for w in warnings:
            report.append(f"- WARNING: {w}")
        diff_lines = list(
            difflib.unified_diff(
                normalize_for_diff(live_code),
                normalize_for_diff(candidate_code),
                fromfile=f"live-snippet-{active_snippet.get('id')}.php",
                tofile="compiled-publication-fetchup.php",
                n=3,
            )
        )
        snippet_diff_text = "".join(diff_lines)
        added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
        removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
        report.append(f"- Active snippet ID: `{active_snippet.get('id')}` (`{active_snippet.get('name')}`)")
        report.append(f"- `__ASSETS__` map extracted: `{assets_expr is not None}`")
        report.append(f"- Diff size: `+{added}` / `-{removed}` lines (saved to `snippet_diff.patch`, redacted).")
        if not diff_lines:
            report.append("- Live snippet matches compiled candidate identically (no changes needed).")
    else:
        report.append("- WARNING: No active `od_render` snippet located.")

    (out_dir / "snippet_diff.patch").write_text(redact_text(snippet_diff_text), encoding="utf-8")

    # Inspect live post/page raw content & build minimal content diff
    report.append("\n## 3. Minimal Content Repairs Diff (Read-Only)")
    content_diffs: list[str] = []
    for pid_str, actions in sorted(plan.get("minimal_content_repairs", {}).items(), key=lambda kv: int(kv[0])):
        pid = int(pid_str)
        pr = client.get(f"wp-json/wp/v2/posts/{pid}", params={"context": "edit"})
        if pr.status_code != 200:
            report.append(f"- Post `{pid}`: HTTP `{pr.status_code}` (could not fetch raw content)")
            continue
        raw = str((pr.json().get("content") or {}).get("raw") or "")
        proposed, notes = propose_minimal_content_patch(pid, raw)
        if proposed != raw:
            dlines = list(
                difflib.unified_diff(
                    normalize_for_diff(raw),
                    normalize_for_diff(proposed),
                    fromfile=f"post-{pid}-live.html",
                    tofile=f"post-{pid}-proposed.html",
                    n=2,
                )
            )
            content_diffs.append("".join(dlines))
            report.append(f"- Post `{pid}`: **PROPOSED PATCH** — " + "; ".join(notes))
        else:
            desc = "; ".join(a["description"] for a in actions)
            report.append(f"- Post `{pid}`: **NO AUTO-PATCH** — {desc}")

    (out_dir / "content_diff.patch").write_text(redact_text("\n".join(content_diffs)), encoding="utf-8")

    # Public 14-URL check
    report.append("\n## 4. Public 14-URL Baseline Snapshot")
    report.append("| Path | HTTP | Title (#) | Desc (#) | H1 (#) | IMG (miss/empty/alt) | SC | React | AdS | Bauval | VidLD | Defects |")
    report.append("|---|---:|---|---|---|---|---|---|---|---|---|---|")
    for item in plan["urls"]:
        info = inspect_public_page(client.root, item["path"], verify=verify)
        defects = []
        if info["has_dangling_pipe"]:
            defects.append("dangling-pipe")
        if info["has_dangling_walkthrough"]:
            defects.append("dangling-walkthrough")
        if info["has_resourcedossier_leak"]:
            defects.append("ResourceDossier")
        report.append(
            f"| `{item['path']}` | {info['http']} | {info['title_count']} ({len(info['title'])}c) | "
            f"{info['desc_count']} ({len(info['desc'])}c) | {info['h1_count']} | "
            f"{info['img_missing_alt']}/{info['img_empty_alt']}/{info['img_nonempty_alt']} | "
            f"{int(info['has_surecookie'])} | {int(info['has_react'])} | {int(info['has_adsense'])} | "
            f"{int(info['has_bauval'])} | {int(info['has_video_schema'])} | {','.join(defects) or '-'} |"
        )

    # Rollback plan
    rollback = [
        "# Rollback Plan — FetchUp Production SEO Deploy",
        "",
        "1. **Snippet Rollback (automatic on smoke/QA failure, or manual):**",
        f"   - Previous active snippet ID: `{active_snippet.get('id') if active_snippet else 'TBD'}`",
        "   - Decrypt the private AES-256-PBKDF2 backup created immediately before `apply` using `BACKUP_PASSPHRASE`.",
        "   - Run `.github/workflows/fetchup-seo-deploy.yml` with `mode: rollback` and the backup artifact (or POST previous snippet `code` to `wp-json/code-snippets/v1/snippets/{id}` and ensure prior active state).",
        "2. **Content Rollback:**",
        "   - Restore each modified post's `content.raw` from the encrypted snapshot (or WordPress Revisions by post ID).",
        "3. **Post-Rollback Verification:**",
        "   - Confirm HTTP `200`, canonicals, `index, follow`, SureCookie banner + React, AdSense, `bauval.org`, YouTube embeds, and single `<title>`/`<meta name=\"description\">` on all 14 URLs.",
        "4. **Security:**",
        "   - Credentials and unredacted backups are NEVER written to logs or unencrypted public artifacts.",
    ]
    (out_dir / "rollback_plan.md").write_text(redact_text("\n".join(rollback)) + "\n", encoding="utf-8")
    (out_dir / "dry_run_report.md").write_text(redact_text("\n".join(report)) + "\n", encoding="utf-8")
    print(f"Dry run complete. Sanitized outputs written to {out_dir}")
    return 0


def run_qa_gate(root: str, plan: dict[str, Any], verify: bool, out_dir: Path | None = None) -> tuple[bool, list[str], list[dict[str, Any]]]:
    """Run strict live HTTP + metadata + VideoObject + dependency checks across all 14 URLs after apply."""
    import html as _html

    failures: list[str] = []
    rows: list[dict[str, Any]] = []
    for item in plan["urls"]:
        info = inspect_public_page(root, item["path"], verify=verify)
        rows.append(info)
        p = item["path"]
        got_title = _html.unescape(info["title"]).strip()
        got_desc = _html.unescape(info["desc"]).strip()
        got_h1 = _html.unescape(info["h1"]).strip()
        if info["http"] != 200:
            failures.append(f"{p}: HTTP {info['http']}")
        if info["title_count"] != 1:
            failures.append(f"{p}: title count={info['title_count']}")
        if got_title != item["target_title"]:
            failures.append(f"{p}: title mismatch got={got_title!r} expected={item['target_title']!r}")
        if got_title.count("FetchUp") != 1:
            failures.append(f"{p}: brand count != 1 in title {got_title!r}")
        if info["desc_count"] != 1:
            failures.append(f"{p}: meta description count={info['desc_count']}")
        if got_desc != item["target_description"]:
            failures.append(f"{p}: desc mismatch got={got_desc!r} expected={item['target_description']!r}")
        if info["h1_count"] != 1:
            failures.append(f"{p}: H1 count={info['h1_count']}")
        if p == "/" and got_h1 != item.get("expected_h1"):
            failures.append(f"{p}: homepage H1 mismatch got={got_h1!r}")
        if info["img_missing_alt"] != 0:
            failures.append(f"{p}: {info['img_missing_alt']} img(s) missing alt attr")
        if item.get("wp_type") == "post" and info["img_nonempty_alt"] < 1:
            failures.append(f"{p}: expected >=1 informative img with descriptive alt")
        if not info["has_surecookie"]:
            failures.append(f"{p}: SureCookie missing")
        if not info["has_react"]:
            failures.append(f"{p}: React dependency missing")
        if not info["has_adsense"]:
            failures.append(f"{p}: AdSense tag missing")
        if not info["has_bauval"]:
            failures.append(f"{p}: bauval.org script missing")
        if info["has_dangling_pipe"] or info["has_dangling_walkthrough"] or info["has_resourcedossier_leak"]:
            failures.append(f"{p}: lingering content defect pipe={info['has_dangling_pipe']} walk={info['has_dangling_walkthrough']} rd={info['has_resourcedossier_leak']}")
        if p == "/watch-ai-agent-refund-idempotency/":
            if info["video_obj_count"] != 1:
                failures.append(f"{p}: expected 1 VideoObject, got {info['video_obj_count']}")
            if not info["video_embed_ok"]:
                failures.append(f"{p}: VideoObject missing expected YouTube embedUrl")
            if info["video_has_content_url"]:
                failures.append(f"{p}: VideoObject must omit non-direct contentUrl")
            if info["video_clip_count"] != 6:
                failures.append(f"{p}: expected 6 VideoObject Clips, got {info['video_clip_count']}")
    if out_dir is not None:
        (out_dir / "after_qa.json").write_text(redact_text(json.dumps(rows, ensure_ascii=False, indent=2)) + "\n", encoding="utf-8")
    return (len(failures) == 0), failures, rows


def run_apply(
    client: WPRestClient,
    plan: dict[str, Any],
    out_dir: Path,
    confirm_apply: str,
    apply_content: bool,
    notify_indexnow: bool,
    verify: bool,
    write_changed_urls: bool = False,
) -> int:
    if confirm_apply != CONFIRM_PHRASE:
        print(f"REFUSING apply: pass --confirm-apply {CONFIRM_PHRASE}", file=sys.stderr)
        return 2
    passphrase = os.environ.get("BACKUP_PASSPHRASE", "")
    if len(passphrase) < 12:
        print("REFUSING apply: BACKUP_PASSPHRASE (>=12 chars) is required to encrypt the private backup.", file=sys.stderr)
        return 2

    out_dir.mkdir(parents=True, exist_ok=True)
    sn_r = client.get("wp-json/code-snippets/v1/snippets")
    if sn_r.status_code != 200 or not isinstance(sn_r.json(), list):
        print(f"ERROR: Could not read code-snippets/v1/snippets (HTTP {sn_r.status_code})", file=sys.stderr)
        return 1
    active_snippet, _ = summarize_snippet_match(sn_r.json())
    if not active_snippet:
        print("ERROR: Could not locate active od_render snippet.", file=sys.stderr)
        return 1

    sid = int(active_snippet["id"])
    old_code = str(active_snippet.get("code") or "")
    assets_expr = extract_assets_php(old_code)
    if not assets_expr:
        print("ERROR: Could not extract __ASSETS__ map from active snippet; aborting safely.", file=sys.stderr)
        return 1
    new_code, _ = compile_candidate_snippet(assets_expr)

    # Encrypted private backup BEFORE any write (approved scope: Snippet 20 + Posts 2680 & 2683 ONLY).
    backup: dict[str, Any] = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "root": client.root,
        "snippet": {"id": sid, "name": active_snippet.get("name"), "active": active_snippet.get("active"), "code": old_code},
        "posts": {},
    }
    post_updates: dict[int, str] = {}
    if apply_content:
        for pid_str in ("2680", "2683"):
            pid = int(pid_str)
            pr = client.get(f"wp-json/wp/v2/posts/{pid}", params={"context": "edit"})
            if pr.status_code != 200:
                print(f"ERROR: Failed to back up post {pid} (HTTP {pr.status_code})", file=sys.stderr)
                return 1
            raw = str((pr.json().get("content") or {}).get("raw") or "")
            backup["posts"][pid_str] = {"content_raw": raw}
            proposed, notes = propose_minimal_content_patch(pid, raw)
            if proposed != raw:
                post_updates[pid] = proposed
                print(f"Prepared minimal patch for post {pid}: " + "; ".join(notes))

    enc_path = out_dir / "fetchup_backup.json.enc"
    encrypt_json(backup, enc_path, passphrase)
    # Verify backup decrypts cleanly BEFORE touching production.
    roundtrip = decrypt_json(enc_path, passphrase)
    if int(roundtrip["snippet"]["id"]) != sid or len(roundtrip["snippet"]["code"]) != len(old_code):
        raise RuntimeError("Encrypted backup round-trip verification failed — aborting safely!")
    print(f"Encrypted private backup created & verified: {enc_path.name} ({enc_path.stat().st_size} bytes)")

    changed_urls: list[str] = []
    snippet_changed = normalize_for_diff(old_code) != normalize_for_diff(new_code)
    try:
        if snippet_changed:
            ur = client.put(f"wp-json/code-snippets/v1/snippets/{sid}", {"code": new_code, "active": True})
            if ur.status_code not in (200, 201):
                raise RuntimeError(f"Snippet update failed: HTTP {ur.status_code}")
            print(f"Updated & activated snippet ID {sid}.")
            changed_urls.extend([f"{client.root}{it['path']}" for it in plan["urls"]])

        for pid, new_html in post_updates.items():
            pr = client.post(f"wp-json/wp/v2/posts/{pid}", {"content": new_html})
            if pr.status_code not in (200, 201):
                raise RuntimeError(f"Post {pid} update failed: HTTP {pr.status_code}")
            print(f"Updated minimal safe markup on post {pid}.")
            match = next((it["path"] for it in plan["urls"] if it.get("wp_id") == pid), None)
            if match:
                changed_urls.append(f"{client.root}{match}")

        ok, failures, _ = run_qa_gate(client.root, plan, verify=verify, out_dir=out_dir)
        if not ok:
            raise RuntimeError("Post-apply QA gate failed: " + " | ".join(failures))
    except Exception as exc:
        print(f"ERROR during apply ({exc}) — rolling back automatically!", file=sys.stderr)
        if snippet_changed:
            client.put(f"wp-json/code-snippets/v1/snippets/{sid}", {"code": old_code, "active": bool(active_snippet.get("active"))})
        for pid_str, pdata in backup["posts"].items():
            if int(pid_str) in post_updates:
                client.post(f"wp-json/wp/v2/posts/{pid_str}", {"content": pdata["content_raw"]})
        print("Rollback executed.", file=sys.stderr)
        return 1

    unique_changed = sorted(set(changed_urls))
    if write_changed_urls:
        (out_dir / "changed_urls.json").write_text(json.dumps(unique_changed, indent=2) + "\n", encoding="utf-8")
    if notify_indexnow and unique_changed:
        run_indexnow(client, unique_changed)
    print(f"Apply + HTTP QA gate PASSED. Changed canonical URLs: {len(unique_changed)}")
    return 0


def run_indexnow(client: WPRestClient, urls: list[str]) -> int:
    ok_all = True
    for u in urls:
        if not u.startswith(client.root + "/"):
            print(f"SKIPPING non-canonical URL: {u}", file=sys.stderr)
            continue
        ir = client.post("wp-json/indexnow/v_1.0.4/submitUrl", {"url": u})
        print(f"IndexNow submit {u}: HTTP {ir.status_code}")
        if ir.status_code not in (200, 201, 202, 204):
            ok_all = False
    return 0 if ok_all else 1


def run_rollback(client: WPRestClient, backup_file: Path) -> int:
    passphrase = os.environ.get("BACKUP_PASSPHRASE", "")
    if not passphrase:
        print("ERROR: BACKUP_PASSPHRASE required for rollback.", file=sys.stderr)
        return 2
    backup = decrypt_json(backup_file, passphrase)
    sn = backup["snippet"]
    r = client.put(f"wp-json/code-snippets/v1/snippets/{sn['id']}", {"code": sn["code"], "active": bool(sn["active"])})
    print(f"Restored snippet ID {sn['id']}: HTTP {r.status_code}")
    for pid_str, pdata in (backup.get("posts") or {}).items():
        pr = client.post(f"wp-json/wp/v2/posts/{pid_str}", {"content": pdata["content_raw"]})
        print(f"Restored post {pid_str}: HTTP {pr.status_code}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["dry_run", "apply", "rollback", "indexnow"], default="dry_run")
    parser.add_argument("--out-dir", default="seo_out")
    parser.add_argument("--confirm-apply", default="")
    parser.add_argument("--apply-content", action="store_true")
    parser.add_argument("--notify-indexnow", action="store_true")
    parser.add_argument("--write-changed-urls", action="store_true")
    parser.add_argument("--changed-urls-file", default="")
    parser.add_argument("--backup-file", default="")
    parser.add_argument("--force-tls-verify", action="store_true")
    args = parser.parse_args()

    root = canonical_wp_root(os.environ.get("WP_URL", "https://www.fetchup.xyz"))
    username = os.environ.get("WP_USERNAME", "")
    app_password = os.environ.get("WP_APP_PASSWORD", "")
    if not username or not app_password:
        print("ERROR: WP_USERNAME and WP_APP_PASSWORD env vars are required.", file=sys.stderr)
        return 2

    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    verify = True if args.force_tls_verify else tls_verify()
    client = WPRestClient(root, username, app_password, verify=verify)
    out_dir = Path(args.out_dir)

    if args.mode == "dry_run":
        return run_dry_run(client, plan, out_dir, verify=verify)
    if args.mode == "apply":
        return run_apply(
            client,
            plan,
            out_dir,
            confirm_apply=args.confirm_apply,
            apply_content=args.apply_content,
            notify_indexnow=args.notify_indexnow,
            verify=verify,
            write_changed_urls=args.write_changed_urls,
        )
    if args.mode == "indexnow":
        if not args.changed_urls_file or not Path(args.changed_urls_file).exists():
            print("ERROR: --changed-urls-file required for indexnow mode.", file=sys.stderr)
            return 2
        urls = json.loads(Path(args.changed_urls_file).read_text(encoding="utf-8"))
        return run_indexnow(client, list(urls))
    if not args.backup_file:
        print("ERROR: --backup-file is required for rollback.", file=sys.stderr)
        return 2
    return run_rollback(client, Path(args.backup_file))


if __name__ == "__main__":
    raise SystemExit(main())
