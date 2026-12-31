"""
Unit & Integration Tests for FetchUp WordPress Publisher & Deep Reader
(`worker/tests_wp_fetchup_publisher.py`). All HTTP & Gemini calls are mocked.
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "worker") not in sys.path:
    sys.path.insert(0, str(ROOT / "worker"))

from worker.resource_deep_reader import ResourceDossier, fetch_github_dossier, fetch_website_dossier
from worker.wp_blog_publisher import (
    require_technology,
    TechArticleDraft,
    count_visible_body_words,
    generate_fetchup_tech_guide,
    load_world_class_blog_skill,
    publish_to_fetchup_wordpress,
    resolve_category_ids,
    sanitize_wp_content,
    upload_featured_image_to_wp,
)
from worker.youtube_uploader import post_cta_comment


class FetchUpBrandTests(unittest.TestCase):
    def test_retired_watermark(self):
        from worker.config import sanitize_watermark
        self.assertEqual(sanitize_watermark("@OpenStackDaily"), "FetchUp")
        self.assertEqual(sanitize_watermark("OpenStack"), "OpenStack")

    def test_no_unapproved_profile(self):
        from worker.wp_blog_publisher import _build_youtube_callout_html
        self.assertEqual(_build_youtube_callout_html("", ""), "")

    def test_exclude_lifestyle_even_with_tech_words(self):
        from worker.wp_blog_publisher import require_technology
        for subject in ("AI home decor", "Skincare AI guide", "Lifestyle apps"):
            with self.assertRaises(ValueError):
                require_technology(subject)
        require_technology("OpenStack cloud networking")


class MockResp:
    def __init__(self, ok=True, status_code=200, json_data=None, text="", content=b"", headers=None):
        self.ok = ok
        self.status_code = status_code
        self._json = json_data
        self.text = text
        self.content = content
        self.headers = headers or {}

    def json(self):
        return self._json


class TestWpFetchUpPublisher(unittest.TestCase):
    def setUp(self):
        budget = patch("worker.article_budget.storage")
        bucket = budget.start().return_value
        bucket.download.side_effect = ValueError("not found")
        client = patch("worker.config.get_supabase_admin", return_value=MagicMock())
        client.start()
        self.addCleanup(budget.stop)
        self.addCleanup(client.stop)
        os.environ["WP_URL"] = "https://fetchup.xyz"
        os.environ["WP_USERNAME"] = "testuser"
        os.environ["WP_APP_PASSWORD"] = "testpass"
        os.environ["WP_TLS_INSECURE"] = "true"

    def test_skill_files_and_checksums(self):
        skill = load_world_class_blog_skill(ROOT)
        self.assertEqual(skill["id"], "world-class-blog")
        self.assertEqual(len(skill["checksums"]), 5)
        for k, digest in skill["checksums"].items():
            self.assertEqual(len(digest), 64, f"Invalid sha256 for {k}")

    def test_github_readme_and_metadata_extraction(self):
        readme_md = """# CoolTool
[![License](https://img.shields.io/badge/license-MIT-blue.svg)]()

Fast open-source remote desktop & automation CLI for Linux, macOS, and Windows.

## Installation
```bash
pip install cooltool-cli
docker run -d ghcr.io/acme/cooltool:latest
```

## Quick Start
- Run `cooltool init` to create a config file.
- Connect nodes securely over peer-to-peer WireGuard tunnels.
"""
        with patch("worker.resource_deep_reader.requests.get") as mock_get:
            mock_get.side_effect = [
                MockResp(
                    ok=True,
                    json_data={
                        "name": "cooltool",
                        "description": "Fast remote desktop CLI",
                        "stargazers_count": 4200,
                        "license": {"spdx_id": "MIT"},
                        "language": "Python",
                        "homepage": "https://cooltool.dev",
                        "topics": ["cli", "automation"],
                    },
                ),
                MockResp(ok=True, text=readme_md),
            ]
            dossier = fetch_github_dossier("https://github.com/acme/cooltool")
            self.assertEqual(dossier.stars, 4200)
            self.assertEqual(dossier.license, "MIT")
            self.assertEqual(dossier.official_url, "https://cooltool.dev")
            self.assertIn("pip install cooltool-cli", dossier.install_commands)
            self.assertIn("Linux", dossier.platforms)
            self.assertGreater(len(dossier.usage_steps), 0)
            self.assertNotIn("shields.io", dossier.raw_excerpt)

    def test_website_dossier_extraction(self):
        html = """<html><body><nav>Home Pricing</nav><main><h1>AppName</h1>
        <p>Available on Windows, macOS, and Web. Free tier includes 100 runs; Pro pricing starts at $9/mo.</p>
        </main><footer>Copyright</footer></body></html>"""
        with patch("worker.resource_deep_reader.requests.get", return_value=MockResp(ok=True, text=html, headers={"Content-Type": "text/html"})):
            dossier = fetch_website_dossier("https://exampletool.io", fallback_name="AppName")
            self.assertIn("Windows", dossier.platforms)
            self.assertIn("Freemium", dossier.pricing_tier)
            self.assertNotIn("Copyright", dossier.raw_excerpt)

    def test_resolve_category_ids_existing_and_autocreate(self):
        with patch("worker.wp_blog_publisher.requests.get") as m_get, patch("worker.wp_blog_publisher.requests.post") as m_post:
            # Existing match
            m_get.return_value = MockResp(ok=True, json_data=[{"id": 9, "name": "Technology", "slug": "technology"}])
            ids = resolve_category_ids(["Technology"])
            self.assertEqual(ids, [9])
            m_post.assert_not_called()

            # Missing -> auto-create
            m_get.return_value = MockResp(ok=True, json_data=[{"id": 1, "name": "Uncategorized", "slug": "uncategorized"}])
            m_post.return_value = MockResp(ok=True, json_data={"id": 42, "name": "Technology", "slug": "technology"})
            ids2 = resolve_category_ids(["Technology"])
            self.assertEqual(ids2, [42])
            m_post.assert_called_once()
            self.assertEqual(m_post.call_args.kwargs["json"], {"name": "Technology", "slug": "technology"})

    def test_sourced_concise_guide_needs_no_padding(self):
        short_html = (
            "<style>.toc{color:red}</style>"
            "<nav class='toc'><a href='#s1'>One two three four five six seven</a></nav>"
            "<div class='fetchup-article-container'><p>" + ("word " * 150) + "</p></div>"
        )
        self.assertEqual(count_visible_body_words(short_html), 150)

        dossier = ResourceDossier(tool_name="DemoTool", official_url="https://example.org/docs",
                                  raw_excerpt="The CLI prints a summary.", evidence_url="https://example.org/docs", topics=["CLI"])

        initial = TechArticleDraft(
            wp_title="DemoTool Guide",
            wp_slug="demotool-guide",
            seo_description="DemoTool complete developer guide.",
            primary_keyword="DemoTool",
            tags=["DemoTool"],
            featured_image_alt="DemoTool screenshot",
            wp_content="<div class='fetchup-article-container'><h2>CLI</h2><p><a href='https://example.org/docs'>Docs</a></p></div>",
        )
        with patch("worker.wp_blog_publisher.call_with_fallback", return_value=initial) as m_llm:
            out = generate_fetchup_tech_guide({"topic": "DemoTool CLI"}, dossier)
            self.assertEqual(m_llm.call_count, 1)
            self.assertEqual(out, initial)
            initial.wp_content = initial.wp_content.replace("example.org", "invented.invalid")
            with self.assertRaises(ValueError):
                generate_fetchup_tech_guide({"topic": "DemoTool CLI"}, dossier)

    def test_off_topic_rejected(self):
        for title in ["AI skincare", "Fashion software", "Home decor", "Grooming", "Travel outfits"]:
            with self.assertRaises(ValueError):
                require_technology(title)
        require_technology("Debug a Kubernetes restart")

    def test_sanitize_wp_content(self):
        raw = (
            "<!DOCTYPE html><html><head><title>Bad</title><meta name='x' content='y'>"
            "<link rel='canonical' href='https://x.com'></head>"
            "<body><style>.fetchup-article-container{color:#111}</style>"
            "<div class='fetchup-article-container'><h2>Ok</h2></div></body></html>"
        )
        cleaned = sanitize_wp_content(raw)
        self.assertNotIn("<!DOCTYPE", cleaned)
        self.assertNotIn("<head>", cleaned)
        self.assertNotIn("<title>", cleaned)
        self.assertNotIn("canonical", cleaned)
        self.assertIn("<style>.fetchup-article-container{color:#111}</style>", cleaned)
        self.assertIn("<div class='fetchup-article-container'><h2>Ok</h2></div>", cleaned)

    def test_slug_collision_tls_insecure_and_graceful_media_failure(self):
        # Media failure returns None cleanly
        with patch("worker.wp_blog_publisher.requests.get", side_effect=RuntimeError("network down")):
            self.assertIsNone(upload_featured_image_to_wp("https://example.com/a.jpg", "slug", "alt", "cap"))

        # Slug collision + WP_TLS_INSECURE=true -> verify=False + suffix
        with patch("worker.wp_blog_publisher.requests.get") as m_get, patch("worker.wp_blog_publisher.requests.post") as m_post:
            m_get.side_effect = [
                MockResp(ok=True, json_data=[{"id": 99, "slug": "cool-tool"}]),  # slug exists
                MockResp(ok=True, json_data=[{"id": 9, "name": "Technology", "slug": "technology"}]),  # categories
                MockResp(ok=True, json_data=[{"id": 15, "name": "Python"}]),  # tag search
            ]
            m_post.return_value = MockResp(
                ok=True,
                json_data={"id": 500, "link": "https://fetchup.xyz/cool-tool-1234/", "slug": "cool-tool-1234", "status": "draft"},
            )
            with self.assertRaisesRegex(ValueError, "Slug already exists"):
                publish_to_fetchup_wordpress(title="Cool Tool", content="<p>Body</p>",
                    excerpt="Desc", slug="cool-tool", status="draft", tags=["Python"])
            m_post.assert_not_called()

    def test_youtube_cta_prefers_fetchup_url(self):
        yt = MagicMock()
        post_cta_comment(
            yt,
            "vid123",
            "What do you think?",
            job_id="job-1",
            resource_bundle={"items": [{"name": "CoolTool"}]},
            fetchup_url="https://fetchup.xyz/cool-tool-guide/",
        )
        sent_text = yt.commentThreads().insert.call_args.kwargs["body"]["snippet"]["topLevelComment"]["snippet"]["textOriginal"]
        self.assertIn("https://fetchup.xyz/cool-tool-guide/", sent_text)
        self.assertNotIn("/r/job-1", sent_text)

    def test_refuse_unrelated_redirect(self):
        from worker.wp_blog_publisher import _wp_post
        with patch("worker.wp_blog_publisher.requests.post") as post:
            post.return_value.status_code = 301
            post.return_value.headers = {"Location": "https://unrelated.invalid/"}
            with self.assertRaises(RuntimeError):
                _wp_post("https://www.fetchup.xyz/wp-json/", {"Authorization": "mock"})
            self.assertEqual(post.call_count, 1)

    def test_301_redirect_resolves_canonical_host_and_preserves_post_auth(self):
        from unittest.mock import MagicMock, patch
        import os
        from worker.wp_blog_publisher import publish_to_fetchup_wordpress

        post_calls = []

        def fake_get(url, **kwargs):
            resp = MagicMock()
            resp.ok = True
            resp.status_code = 200
            if url.endswith("/wp-json/"):
                resp.url = "https://www.fetchup.xyz/wp-json/"
                resp.json.return_value = {"name": "FetchUp"}
            elif "/categories" in url:
                resp.url = url
                resp.json.return_value = [{"id": 7, "name": "Technology", "slug": "technology"}]
            else:
                resp.url = url
                resp.json.return_value = []
            return resp

        def fake_post(url, **kwargs):
            post_calls.append((url, dict(kwargs.get("headers") or {}), kwargs.get("allow_redirects")))
            if len(post_calls) == 1:
                r301 = MagicMock()
                r301.ok = False
                r301.status_code = 301
                r301.url = url
                r301.headers = {"Location": "https://www.fetchup.xyz/wp-json/wp/v2/posts"}
                r301.text = ""
                return r301
            r201 = MagicMock()
            r201.ok = True
            r201.status_code = 201
            r201.url = url
            r201.headers = {}
            r201.text = '{"id": 999}'
            r201.json.return_value = {
                "id": 999,
                "link": "https://www.fetchup.xyz/cool-tool/",
                "status": "publish",
                "slug": "cool-tool",
            }
            return r201

        with patch.dict(os.environ, {
            "WP_URL": "https://fetchup.xyz",
            "WP_USERNAME": "bot",
            "WP_APP_PASSWORD": "secret",
        }), patch("worker.wp_blog_publisher.requests.get", side_effect=fake_get), \
             patch("worker.wp_blog_publisher.requests.post", side_effect=fake_post):
            out = publish_to_fetchup_wordpress(
                title="Cool Tool Guide",
                content="<div class='fetchup-article-container'><p>Guide</p></div>",
                excerpt="Short excerpt",
                slug="cool-tool",
                status="publish",
                category_names=["Technology"],
            )

        self.assertEqual(out["wp_post_id"], 999)
        self.assertEqual(len(post_calls), 2)
        self.assertFalse(post_calls[0][2])
        self.assertFalse(post_calls[1][2])
        self.assertIn("Basic ", post_calls[1][1].get("Authorization", ""))
        self.assertTrue(post_calls[1][0].startswith("https://www.fetchup.xyz/"))

    def test_main_publish_wp_imports_cleanly_without_edge_tts(self):
        import importlib
        import sys
        from unittest.mock import patch

        with patch.dict(sys.modules, {"edge_tts": None}):
            sys.modules.pop("worker.main", None)
            sys.modules.pop("engine", None)
            sys.modules.pop("engine.themes", None)
            import engine.themes  # noqa: F401
            wmain = importlib.import_module("worker.main")
            with patch.object(wmain, "process_wp_publish_job") as mock_wp, \
                 patch.object(sys, "argv", ["worker/main.py", "--job-id", "job-123", "--action", "publish-wp"]):
                rc = wmain.main()
            self.assertEqual(rc, 0)
            mock_wp.assert_called_once_with("job-123", wp_status=None)

    def test_sanitize_wp_content_strips_markdown_and_syncs_toc(self):
        from worker.wp_blog_publisher import sanitize_wp_content

        raw = (
            '<div class="fetchup-article-container">'
            '<nav class="toc"><ul><li><a href="#s1">- Old Mismatch</a></li></ul></nav>'
            '<p>This brings **resilience** and **Orchestration cost** savings, plus *fast* setup.</p>'
            '<pre><code>**keep_inside_code**</code></pre>'
            '<div class="section-block" id="s1"><h2>What is AgentJam?</h2><p>Details.</p></div>'
            '<div class="section-block" id="s2"><h2>4. Step-by-Step Setup</h2><p>Steps.</p></div>'
            '</div>'
        )
        cleaned = sanitize_wp_content(raw)
        self.assertIn("<strong>resilience</strong>", cleaned)
        self.assertIn("<strong>Orchestration cost</strong>", cleaned)
        self.assertIn("<em>fast</em>", cleaned)
        self.assertIn("**keep_inside_code**", cleaned)
        self.assertNotIn("**resilience**", cleaned)
        self.assertIn('<a href="#s1">01. What is AgentJam?</a>', cleaned)
        self.assertIn('<a href="#s2">02. Step-by-Step Setup</a>', cleaned)
        self.assertIn('<div class="section-block" id="s1"><h2>01. What is AgentJam?</h2>', cleaned)
        self.assertIn('<div class="section-block" id="s2"><h2>02. Step-by-Step Setup</h2>', cleaned)

    def test_youtube_channel_short_and_schemas_embedded(self):
        from worker.wp_blog_publisher import inject_youtube_and_schemas

        html_in = (
            '<div class="fetchup-article-container">'
            '<nav class="toc"><ul><li><a href="#s1">01. Overview</a></li></ul></nav>'
            '<div class="section-block" id="s1"><h2 id="s1">01. Overview</h2><p>Intro.</p></div>'
            '<div class="section-block" id="s2"><h2 id="s2">02. FAQ</h2>'
            '<h3>Is AgentJam free?</h3><p>Yes, open source.</p></div>'
            '</div>'
        )
        out = inject_youtube_and_schemas(
            html_in,
            short_url="https://www.youtube.com/shorts/abc123XYZ00",
            channel_url="https://www.youtube.com/@openstackdaily",
            title="AgentJam: Complete Setup Guide",
            description="Setup guide for AgentJam.",
        )
        self.assertNotIn("@openstackdaily", out)
        self.assertIn("https://www.youtube.com/shorts/abc123XYZ00", out)
        self.assertIn('"VideoObject"', out)
        self.assertIn('"FAQPage"', out)
        self.assertIn("https://www.youtube.com/embed/abc123XYZ00", out)

    def test_post_blog_link_comment_on_short_and_idempotency(self):
        from worker.youtube_uploader import post_blog_link_comment_on_short
        from worker.wp_blog_publisher import TechArticleDraft, publish_short_resource_to_fetchup
        from worker.resource_deep_reader import ResourceDossier

        mock_yt = MagicMock()
        mock_yt.commentThreads.return_value.insert.return_value.execute.return_value = {"id": "cmt_999"}
        cid = post_blog_link_comment_on_short(
            "vid_abc123",
            "https://www.fetchup.xyz/agentjam-setup-guide/",
            "AgentJam",
            youtube=mock_yt,
        )
        self.assertEqual(cid, "cmt_999")
        call_kw = mock_yt.commentThreads.return_value.insert.call_args.kwargs
        self.assertEqual(call_kw["body"]["snippet"]["videoId"], "vid_abc123")
        self.assertIn(
            "https://www.fetchup.xyz/agentjam-setup-guide/",
            call_kw["body"]["snippet"]["topLevelComment"]["snippet"]["textOriginal"],
        )

        # Idempotency: if blog_comment_id already exists, publish_short_resource_to_fetchup skips commenting
        mock_sb = MagicMock()
        mock_dossier = ResourceDossier(tool_name="AgentJam", raw_excerpt="Docs")
        mock_draft = TechArticleDraft(
            wp_title="AgentJam: Setup Guide",
            wp_slug="agentjam-setup-guide",
            seo_description="Guide",
            primary_keyword="AgentJam",
            tags=["AI"],
            featured_image_alt="AgentJam",
            wp_content="<div class='fetchup-article-container'><p>Body</p></div>",
        )
        job_already_commented = {
            "id": "job-1",
            "yt_video_id": "vid_abc123",
            "storyboard_json": {
                "meta": {
                    "fetchup_article": {"blog_comment_id": "cmt_existing"},
                }
            },
        }
        reviewed = dict(draft=mock_draft.model_dump(), html=mock_draft.wp_content,
                        video="vid_abc123", image="", tool=mock_dossier.tool_name)
        with patch("worker.wp_blog_publisher.approved_preview", return_value=reviewed), \
             patch("worker.wp_blog_publisher.upload_featured_image_to_wp", return_value=None), \
             patch("worker.wp_blog_publisher.publish_to_fetchup_wordpress", return_value={
                 "wp_post_id": 10,
                 "wp_post_url": "https://www.fetchup.xyz/agentjam-setup-guide/",
                 "wp_post_status": "publish",
                 "wp_slug": "agentjam-setup-guide",
                 "word_count": 1300,
             }), \
             patch("worker.youtube_uploader.post_blog_link_comment_on_short") as mock_post_cmt:
            meta = publish_short_resource_to_fetchup(mock_sb, job_already_commented, status_override="publish")
        mock_post_cmt.assert_not_called()
        self.assertEqual(meta["blog_comment_id"], "cmt_existing")

    def test_resource_deep_reader_github_search_fallback_on_timeout(self):
        import requests as _req
        from worker.resource_deep_reader import build_resource_dossier

        def fake_get(url, **kwargs):
            if "agentjam.ai" in url:
                raise _req.Timeout("timed out")
            resp = MagicMock()
            resp.ok = True
            if "api.github.com/search/repositories" in url:
                resp.json.return_value = {
                    "items": [{"html_url": "https://github.com/agentjam/agentjam"}]
                }
                return resp
            if url.endswith("/repos/agentjam/agentjam"):
                resp.json.return_value = {
                    "description": "AgentJam swarm framework",
                    "stargazers_count": 4200,
                    "license": {"spdx_id": "MIT"},
                    "language": "Python",
                    "topics": ["ai", "agents"],
                }
                return resp
            if url.endswith("/readme"):
                resp.text = "# AgentJam\n\n```bash\npip install agentjam\n```\n\nRun local swarms fast."
                return resp
            resp.ok = False
            return resp

        job = {
            "yt_title": "AgentJam",
            "storyboard_json": {
                "meta": {
                    "resource_bundle": {
                        "items": [{"name": "AgentJam", "official_url": "https://agentjam.ai"}]
                    }
                }
            },
        }
        with patch("worker.resource_deep_reader.requests.get", side_effect=fake_get):
            dossier = build_resource_dossier(job)

        self.assertEqual(dossier.github_url, "https://github.com/agentjam/agentjam")
        self.assertEqual(dossier.stars, 4200)
        self.assertIn("pip install agentjam", dossier.install_commands)


if __name__ == "__main__":
    unittest.main()
