from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
from xml.etree import ElementTree as ET
import requests, re, json, hashlib, html
from worker.config import get_supabase_admin
from worker.companion import Companion,ROOT,API,read
from worker.wp_blog_publisher import _wp_credentials
id='643aa3cb-081c-44dc-9971-078e226774ef'
sha='c561ce5aeabde5859e4221d07e3537f5ee512da126e76f4c225b63f5cc20d3b3'
sb=get_supabase_admin()
j=sb.table("video_jobs").select("*").eq("id",id).single().execute().data
c=Companion(sb,j)
raw=c.bucket.download(id+'/preview.json')
assert hashlib.sha256(raw).hexdigest()==sha
review=json.loads(raw)
url=ROOT+'git-stash-untracked-files/'
_,headers,tls=_wp_credentials()
post=read(API+'posts/2704?context=edit',headers).json()
category=read(API+'categories?slug=technology').json()[0]
checks=dict(exact=post['content']['raw']==review['html']+'\n<!-- fetchup:'+id+':'+sha+' -->',category=category['id'] in post['categories'],live=post['link']==url and post['status']=='publish',social=j['yt_description'].count(url)==1)
print('CHECK WP',post['id'],post['date_gmt'],category['name'],category['id'],checks)
page=read(url)
doc=BeautifulSoup(page.content,'html.parser')
meta=lambda k:(doc.select_one('meta[name="'+k+'"], meta[property="'+k+'"]') or {}).get('content','')
title=doc.title.get_text(strip=True)
desc=meta('description')
norm=lambda s:re.sub(r'\W+','',html.unescape(s)).lower()
checks.update(http=page.status_code==200,canonical=[a['href'] for a in doc.select('link[rel=canonical]')]==[url],title=norm(review['draft']['wp_title']) in norm(title),description=norm(desc)==norm(review['draft']['seo_description']),robots='noindex' not in (meta('robots')+page.headers.get('X-Robots-Tag','')).lower(),og=meta('og:url') in ('',url))
print('CHECK SEO',title,desc,meta('og:url'),meta('robots'))
def loc(u):
    assert u.startswith(ROOT)
    return [x.text for x in ET.fromstring(read(u).content).findall('.//{*}loc')]
maps=loc(ROOT+'sitemap_index.xml')
found=[m for m in maps for u in loc(m) if u==url]
print('CHECK maps',maps,found)
checks['sitemap']=len(found)==1
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox'])
    for width in [360,390]:
        tab=browser.new_page(viewport={'width':width,'height':844},is_mobile=True,has_touch=True)
        tab.goto(url,wait_until='domcontentloaded',timeout=60000)
        tab.wait_for_timeout(2400)
        result=tab.evaluate("""()=>{let a=document.querySelector('.fetchup-article-container'),p=a.querySelector('p'),r=p.getBoundingClientRect(),s=getComputedStyle(p);return [document.documentElement.scrollWidth,innerWidth,parseFloat(s.fontSize),r.left,r.right,a.querySelectorAll('h2').length,a.querySelectorAll('pre').length,location.href]}""")
        print('CHECK viewport',result)
        checks['mobile'+str(width)]=result[0]<=result[1]+1 and result[2]>=16 and result[3]>=0 and result[4]<=result[1]+1 and result[5:]==[4,1,url]
        if width==390:
            tab.screenshot(path='mobile.png')
            tab.locator('.fetchup-article-container pre').evaluate('n=>n.scrollIntoView({block:"center"})')
            tab.wait_for_timeout(500)
            tab.screenshot(path='example.png')
    browser.close()
print('CHECK verdict',checks)
assert all(checks.values())
