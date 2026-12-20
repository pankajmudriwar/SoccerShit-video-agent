"""Read-only FetchUp checks. Only private monitoring objects are written."""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlsplit, urldefrag
from xml.etree import ElementTree as ET

import requests
from bs4 import BeautifulSoup

ROOT = "https://www.fetchup.xyz/"
TARGETS = json.loads(Path(__file__).with_name("monitor-targets.json").read_text())
NOW = datetime.now(timezone.utc)
STAMP = NOW.strftime("%Y-%m-%dT%H-%M-%SZ")
GSC = ROOT+"wp-json/surerank/v1/google-search-console/"


def fetch(url, auth=None):
    try:
        r = requests.get(url, auth=auth, allow_redirects=False, timeout=25)
        return r.status_code, r.content
    except requests.RequestException:
        return 0, b""


def many(urls):
    with ThreadPoolExecutor(3) as pool:
        return dict(zip(urls, pool.map(fetch, urls)))


def read_json(url, auth=None):
    status, body = fetch(url, auth)
    if status == 200:
        try:
            return json.loads(body)
        except ValueError:
            pass
    return None


def google(path):
    return read_json(GSC+path, (os.environ["WP_USERNAME"], os.environ["WP_APP_PASSWORD"])) or {}


def sitemap(url, expected):
    status, data = fetch(url)
    if status != 200:
        raise ValueError("Sitemap unavailable")
    xml = ET.fromstring(data)
    if xml.tag != "{http://www.sitemaps.org/schemas/sitemap/0.9}"+expected:
        raise ValueError("Unexpected XML")
    urls = [n.text for n in xml.findall("./*/{*}loc")]
    if not urls or not all(u and u.startswith(ROOT) for u in urls):
        raise ValueError("Empty or noncanonical sitemap")
    return urls


def daily(report):
    if os.getenv("GH_TOKEN"):
        check = requests.get("https://api.github.com/repos/"+os.environ["GITHUB_REPOSITORY"]+
                             "/actions/workflows/render-job.yml/runs?branch=main&per_page=100",
                             headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"]},
                             timeout=20, allow_redirects=False)
        if check.status_code == 200:
            report["failedPipelineRuns"] = [x["id"] for x in check.json()["workflow_runs"]
                if x["conclusion"] in ("failure","timed_out") and
                datetime.fromisoformat(x["updated_at"].replace("Z","+00:00")) > NOW-timedelta(days=1)]
            if report["failedPipelineRuns"]:
                report["alerts"].append("Check failed render or publishing runs")
        else:
            report["alerts"].append("Pipeline history unavailable")
    maps = sitemap(ROOT+"sitemap_index.xml", "sitemapindex")
    entries = [url for m in maps for url in sitemap(m, "urlset")]
    required = {ROOT, ROOT+"contact/", ROOT+"about/", *TARGETS["articles"].values()}
    report["missing"] = sorted(required-set(entries))
    report["children"] = maps
    report["duplicates"] = len(entries)-len(set(entries))
    pages = many(sorted(set(entries)|required))
    internal = set()
    report["pages"] = {}
    for url, (status, body) in pages.items():
        doc = BeautifulSoup(body, "html.parser")
        canonical = [el.get("href") for el in doc.select("link[rel=canonical]")]
        robots = [el.get("content","").lower() for el in doc.select("meta[name=robots]")]
        ok = status==200 and canonical==[url] and "noindex" not in " ".join(robots)
        report["pages"][url] = dict(http=status, canonical=canonical, robots=robots, ok=ok)
        if not ok:
            report["alerts"].append(url)
        for el in doc.select("header a[href], main a[href], footer a[href]"):
            link = urldefrag(urljoin(url, el["href"]))[0]
            if link.startswith(ROOT) and not urlsplit(link).query:
                internal.add(link)
    for held in TARGETS["held"]:
        status, _ = fetch(held)
        if held in pages or held in internal or status not in (404,410):
            report["alerts"].append("Unpublished article exposed or linked")
    extra = many(sorted(internal-set(pages)))
    report["criticalLinks"] = len(internal)
    report["alerts"].extend(u for u,(status,_) in extra.items() if status!=200)
    if report["missing"] or report["duplicates"]:
        report["alerts"].append("Sitemap membership")


def browser():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        page = b.new_page(viewport={"width":390,"height":844},is_mobile=True,has_touch=True)
        page.add_init_script("""window.m={lcp:0,cls:0};new PerformanceObserver(l=>m.lcp=l.getEntries().at(-1).startTime).observe({type:'largest-contentful-paint',buffered:true});new PerformanceObserver(l=>l.getEntries().forEach(e=>{if(!e.hadRecentInput)m.cls+=e.value})).observe({type:'layout-shift',buffered:true})""")
        result = {}
        for url in [ROOT,TARGETS["articles"]["2680"]]:
            client = page.context.new_cdp_session(page)
            client.send("Performance.enable")
            page.goto(url, wait_until="domcontentloaded",timeout=55000)
            page.wait_for_timeout(4500)
            result[url] = page.evaluate("({...m,overflow:document.documentElement.scrollWidth-innerWidth,ttfb:performance.getEntriesByType('navigation')[0].responseStart})")
            metrics = client.send("Performance.getMetrics")["metrics"]
            result[url]["scriptMs"] = round(1000*next(x["value"] for x in metrics if x["name"]=="ScriptDuration"))
            result[url]["adHostsBeforeChoice"] = page.evaluate("""[...new Set(performance.getEntriesByType('resource').map(x=>new URL(x.name).hostname).filter(h=>/googlesyndication|doubleclick|n6wxm|bauval|nap5k|rtmark|jhnwr/.test(h)))]""")
            client.detach()
        b.close()
        return result


def weekly(report):
    retired = many(TARGETS["retired"])
    report["retired410"] = sum(x[0]==410 for x in retired.values())
    report["alerts"].extend(u for u,(s,_) in retired.items() if s!=410)
    sources = TARGETS["sources"]
    found = many(sorted(set(sources.values())))
    report["sources"] = {k:found[url][0] for k,url in sources.items()}
    report["alerts"].extend("Source unavailable: "+k for k,code in report["sources"].items() if code >= 400 or code==0)
    report["index"] = {}
    if "fetchup.xyz" not in str(google("site").get("site","")):
        report["alerts"].append("Search Console connection")
    else:
        for item in articles():
            data = google("url-inspection?post_id="+str(item["id"]))
            report["index"][item["link"]] = {k:data.get(k) for k in ["coverageState","lastCrawlTime","checked_at"]}
            if not data.get("coverageState"):
                report["alerts"].append("Inspection unavailable "+str(item["id"]))
    report["mobile"] = browser()
    if any(r["overflow"] or r["lcp"]>4000 or not r["lcp"] or r["cls"]>.1 for r in report["mobile"].values()):
        report["alerts"].append("Mobile regression")


def articles():
    items = read_json(ROOT+"wp-json/wp/v2/posts?per_page=100&_fields=id,link,modified_gmt,title,content")
    if not isinstance(items,list) or not items:
        raise ValueError("Post inventory unavailable")
    return items


def monthly(report):
    report["review"] = {}
    for item in articles():
        soup = BeautifulSoup(item["content"]["rendered"],"html.parser")
        text = soup.get_text(" ",strip=True)
        headings = [re.sub(r"^\d+\W+","",n.get_text(strip=True).lower()) for n in soup.select("h2,h3")]
        age = (NOW.date()-datetime.fromisoformat(item["modified_gmt"]).date()).days
        refs = [a["href"] for a in soup.select("a[href]") if a["href"].startswith("https://") and not a["href"].startswith(ROOT) and "youtube.com" not in a["href"]]
        report["review"][item["link"]] = dict(ageDays=age, reviewVersion=age>=90, externalCitations=len(set(refs)),
            repeatedHeadings=len(headings)-len(set(headings)), oldTemplate="Complete Setup Guide" in item["title"]["rendered"],
            verifyClaims=sorted(set(re.findall(r"\b\d+(?:\.\d+)?%|\$\d[\d,]*|\bv?\d+\.\d+\.\d+",text)))[:16],
            oldBrand=bool(re.search("openstack ?daily",text,re.I)))
    report["adsReadiness"] = {}
    for path in ["","ads.txt","privacy-policy-2/","contact/","about/","disclaimer/"]:
        status, data = fetch(ROOT+path)
        report["adsReadiness"][path or "home"] = status
        if not path:
            report["adsReadiness"]["signals"] = {k:k.encode() in data.lower() for k in ["surecookie","googlesyndication","bauval.org","vignette"]}
        if path=="ads.txt":
            report["adsReadiness"]["googleSellerLine"] = bool(re.search(rb"(?im)^google\.com,\s*pub-\d+,",data))
    report["search"] = []
    for offset in (4,32):
        end = NOW.date()-timedelta(days=offset)
        start = end-timedelta(days=27)
        data = google(f"site-traffic?startDate={start}&endDate={end}").get("data")
        if isinstance(data,list) and data:
            clicks = sum(r.get("clicks",0) for r in data)
            impr = sum(r.get("impressions",0) for r in data)
            report["search"].append(dict(start=str(start),end=str(end),clicks=clicks,impressions=impr,ctr=clicks/impr if impr else None))
        else:
            report["alerts"].append("Traffic unavailable "+str(start))
    if len(report["search"])==2:
        report["change"] = {k:report["search"][0][k]-report["search"][1][k] for k in ["clicks","impressions"]}


def persist(level, data):
    base = os.environ["SUPABASE_URL"].rstrip("/")+"/storage/v1"
    token = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {"apikey":token,"Authorization":"Bearer "+token,"x-upsert":"true","Cache-Control":"no-store"}
    info = requests.get(base+"/bucket/fetchup-editorial",headers=headers,timeout=20,allow_redirects=False)
    if not info.ok or info.json().get("public") is not False:
        raise RuntimeError("Private storage required")
    for path in [level+"-"+STAMP,level]:
        res = requests.post(base+"/object/fetchup-editorial/monitor/"+path+".json",json=data,headers=headers,timeout=30,allow_redirects=False)
        if res.status_code not in [200,201]:
            raise RuntimeError("Private report upload failed")


if __name__=="__main__":
    failures = 0
    for level, scan in [("daily",daily),("weekly",weekly),("monthly",monthly)]:
        if os.environ["LEVEL"] not in (level,"all"):
            continue
        report = dict(level=level,utc=STAMP,alerts=[])
        try:
            scan(report)
        except Exception as e:
            report["alerts"].append(type(e).__name__)
        persist(level,report)
        print("CHECK",level,"alerts",len(report["alerts"]),flush=True)
        failures += len(report["alerts"])
    raise SystemExit(int(bool(failures)))
