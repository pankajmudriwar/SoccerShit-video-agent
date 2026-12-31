"""Shared fail-closed publication budget; no video-generation dependency."""
import json
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from urllib.parse import urlsplit
from worker.editorial_review import storage
POLICY = "policy/articles.json"
LOCK = "articles/publication-lock.json"
IST = ZoneInfo("Asia/Kolkata")

class PublicationHold(ValueError):
    pass

def load(bucket, key):
    try:
        return json.loads(bucket.download(key))
    except Exception as exc:
        if str(getattr(exc, "status", "")) == "404" or any(x in str(exc).lower() for x in ("not found", "nosuchkey")):
            return None
        raise

def save(bucket, key, value, new=False):
    bucket.upload(key, json.dumps(value, ensure_ascii=False).encode(),
        file_options={"content-type":"application/json","cache-control":"0","upsert":"false" if new else "true"})

def inventory(headers):
    from worker.companion import API, read
    result = []
    for page in range(1, 101):
        response = read(API+"posts?context=edit&status=publish,future,draft,pending,private&per_page=100&page="+str(page), headers)
        batch = response.json()
        if not isinstance(batch, list):
            raise PublicationHold("WordPress inventory unavailable.")
        result.extend(batch)
        pages = int(response.headers.get("X-WP-TotalPages", "0"))
        if (pages and page >= pages) or len(batch)<100:
            return result
    raise PublicationHold("Inventory pagination incomplete.")

def day(value):
    parsed = datetime.fromisoformat(value.replace("Z","+00:00"))
    if parsed.tzinfo is None: parsed=parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(IST).date().isoformat()

def counts(posts, category, at=None):
    today = (at or datetime.now(IST)).astimezone(IST).date().isoformat()
    live = {p["id"] for p in posts if p["status"]=="publish" and category in p.get("categories",[])}
    today_posts = {p["id"] for p in posts if p["status"] in ("publish","future") and day(p["date_gmt"])==today}
    future = {p["id"] for p in posts if p["status"]=="future" and category in p.get("categories",[])}
    return len(live),len(today_posts),len(future)

def enforce(posts, policy, at=None):
    live, daily, future = counts(posts, int(policy["category_id"]), at)
    if live+future >= 50: raise PublicationHold("Target reached or reserved by scheduled articles.")
    if daily >= 2: raise PublicationHold("Daily limit reached, including companion and scheduled articles.")
    return live, daily

def guarded_post(url, payload, headers, perform):
    """Lost responses retain a lock for reconciliation, never a blind retry."""
    if not isinstance(payload, dict) or payload.get("status")!="publish":
        return perform()
    from worker.config import get_supabase_admin
    bucket = storage(get_supabase_admin())
    policy = load(bucket,POLICY)
    if not policy or not policy.get("enforce"): return perform()
    if not policy.get("enabled"):
        raise PublicationHold("Autonomous publication is disabled; new articles remain private.")
    token=str(uuid.uuid4())
    try:
        save(bucket,LOCK,{"token":token,"at":datetime.now(timezone.utc).isoformat(),"path":urlsplit(url).path},new=True)
    except Exception:
        raise PublicationHold("Another publication is running or requires reconciliation.") from None
    uncertain=False
    try:
        posts=inventory(headers)
        tail=urlsplit(url).path.rstrip("/").split("/")[-1]
        if tail.isdigit() and any(p["id"]==int(tail) and p["status"]=="publish" for p in posts):
            return perform()
        enforce(posts,policy)
        # Publication timestamps also count backdated drafts published today.
        receipts=bucket.list("articles/receipts",{"limit":1000})
        if len(receipts)>=1000: raise PublicationHold("Publication history incomplete.")
        today=datetime.now(IST).date().isoformat()
        counted={p["id"] for p in posts if p["status"] in ("publish","future") and day(p["date_gmt"])==today}
        for item in receipts:
            if not item.get("name","").endswith(".json"): continue
            receipt=load(bucket,"articles/receipts/"+item["name"])
            if receipt and day(receipt["at"])==today: counted.add(receipt["post_id"])
        if len(counted)>=2: raise PublicationHold("Daily publication history limit reached.")
        fresh=load(bucket,POLICY)
        if not fresh or not fresh.get("enabled") or fresh!=policy:
            raise PublicationHold("Publication policy changed. Retry after review.")
        uncertain=True
        response=perform()
        if response.status_code in (200,201):
            post=response.json()
            if post.get("status")!="publish" or not isinstance(post.get("id"),int):
                raise PublicationHold("Ambiguous WordPress response; reconcile lock.")
            save(bucket,"articles/receipts/"+str(post["id"])+".json",
                 {"post_id":post["id"],"url":post.get("link"),"at":datetime.now(timezone.utc).isoformat(),"token":token})
            uncertain=False
        elif response.status_code in (400,401,403,404,422):
            uncertain=False
        return response
    finally:
        if not uncertain:
            current=load(bucket,LOCK)
            if current and current.get("token")==token: bucket.remove([LOCK])
