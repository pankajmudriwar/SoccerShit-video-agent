import json
import unittest
from types import SimpleNamespace as N
from unittest.mock import patch, MagicMock

from worker import editorial_review as review
from worker import wp_blog_publisher as wp


def draft(body, title="Check Kubernetes logs"):
    return wp.TechArticleDraft(wp_title=title, wp_slug="check-logs", tags=["CLI"],
        seo_description="Get previous container logs", primary_keyword="logs",
        featured_image_alt="Terminal", wp_content=f'<div class="fetchup-article-container"><h2>Check logs</h2><p>{body}</p></div>')


class EditorialReview(unittest.TestCase):
    def test_reject_claims_filler_suffix_and_unlisted_commands(self):
        for article in [draft("Over 70% of delays are rotation."), draft("Use this API. "*20),
                        draft("Docs","Cloud: Complete Setup Guide, Features & Use Cases"),
                        draft("pip install openai-astra-sdk"),draft("Use v9.2.1")]:
            with self.subTest(article.wp_title), self.assertRaises(ValueError):
                review.check_copy(article,"CLI reference")
        review.check_copy(draft("See the previous container."),"CLI reference")

    def test_refuse_unread_summary(self):
        with self.assertRaises(ValueError):
            wp.generate_fetchup_tech_guide({"topic":"Kubernetes"},
                wp.ResourceDossier(official_url="https://example.org",raw_excerpt="unverified summary"))

    def test_http_error(self):
        with patch.object(review.socket,"getaddrinfo",return_value=[(0,0,0,0,("8.8.8.8",443))]), \
             patch.object(review.requests,"get") as get:
            get.return_value.__enter__.return_value=N(status_code=404,is_redirect=False)
            with self.assertRaises(ValueError):
                review.verify_link("https://example.invalid/missing")

    def test_preview_never_writes_wordpress(self):
        with patch.object(wp,"build_resource_dossier",return_value=wp.ResourceDossier(tool_name="CLI",evidence_url="https://example.org")), \
             patch.object(wp,"generate_fetchup_tech_guide",return_value=draft('A short <a href="https://example.org">example</a>')), \
             patch.object(wp,"verify_link",side_effect=lambda u:u),patch.object(wp,"save_preview",return_value="revision"),patch.object(wp,"update_job_status"), \
             patch.object(wp,"publish_to_fetchup_wordpress") as post,patch.object(wp,"upload_featured_image_to_wp") as media:
            self.assertEqual(wp.publish_short_resource_to_fetchup(MagicMock(),{"id":"test"})["wp_post_status"],"preview")
            post.assert_not_called()
            media.assert_not_called()

    def test_revision_approval_and_claim(self):
        files={}
        def upload(key,raw,file_options):
            if key in files and file_options["upsert"]=="false":
                raise ValueError("Already claimed")
            files[key]=raw
        with patch.object(review,"storage",return_value=N(upload=upload,download=files.__getitem__)):
            rev=review.save_preview(None,"job",{"links":[]})
            with self.assertRaises(ValueError):
                review.approved_preview(None,"job","0"*64)
            with self.assertRaises(KeyError):
                review.approved_preview(None,"job",rev)
            files[f"job/approved-{rev}.json"]=json.dumps(dict(job="job",revision=rev)).encode()
            self.assertEqual(review.approved_preview(None,"job",rev),{"links":[]})
            with self.assertRaisesRegex(ValueError,"Already claimed"):
                review.approved_preview(None,"job",rev)
