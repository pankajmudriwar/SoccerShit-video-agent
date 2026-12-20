"""Stage an individually approved existing-post update for the release operator."""
import hashlib
import json
import os
import re

import requests


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def eligible(bucket, job, revision, live):
    if not re.fullmatch(r"wp-(2639|2644|2661|2667|2678|2680|2683|2684)", job):
        raise ValueError("Existing post required")
    raw = bucket.download(job+"/preview.json")
    guide = json.loads(raw)
    if digest(raw) != revision or job != "wp-"+str(guide["post"]):
        raise ValueError("Preview changed")
    decision = json.loads(bucket.download(f"{job}/decision-{revision}.json"))
    if (decision["action"] != "approve" or decision["revision"] != revision
            or decision["post"] != guide["post"]):
        raise ValueError("Exact approval required")
    if (live["id"] != guide["post"] or live["status"] != "publish"
            or live["link"] != guide["url"]
            or digest(live["content"]["raw"].encode()) != decision["originalHash"]):
        raise ValueError("Live article changed. Review again.")
    return {"guide":guide,"approval":decision,"modified":live["modified_gmt"]}


def main():
    from worker.config import get_supabase_admin
    from worker.editorial_review import storage, verify_link
    job = os.environ["GUIDE_JOB_ID"]
    if not re.fullmatch(r"wp-\d+", job):
        raise ValueError("Invalid ID")
    bucket = storage(get_supabase_admin())
    revision = os.environ["WP_REVISION"]
    res = requests.get("https://www.fetchup.xyz/wp-json/wp/v2/posts/"+job[3:]+"?context=edit",
                       auth=(os.environ["WP_USERNAME"], os.environ["WP_APP_PASSWORD"]),
                       timeout=30, allow_redirects=False)
    res.raise_for_status()
    packet = eligible(bucket, job, revision, res.json())
    for url in packet["guide"]["links"]:
        verify_link(url)
    bucket.upload(f"{job}/eligible-{revision}.json", json.dumps(packet).encode(),
                  file_options={"content-type":"application/json","upsert":"true"})
    print("Existing article staged for release. No WordPress changes.")


if __name__ == "__main__":
    main()
