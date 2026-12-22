import os,re,subprocess,requests
from bs4 import BeautifulSoup
from pathlib import Path
def inventory():
    url='https://www.fetchup.xyz/wp-json/wp/v2/posts'
    auth=(os.environ['WP_USERNAME'],os.environ['WP_APP_PASSWORD'])
    tags=['git stash','spanner','code graph','claude code','pytest','testing agent','boundary test','session history']
    hits={t:0 for t in tags}
    for page in range(1,11):
        r=requests.get(url,params={'status':'any','context':'edit','_fields':'title,slug','per_page':100,'page':page},auth=auth,timeout=20,allow_redirects=False)
        assert r.status_code==200,r.status_code
        for row in r.json():
            title=(row['title']['raw']+' '+row['slug']).replace('-',' ').casefold()
            for t in tags:hits[t]+=int(t in title)
        if page>=int(r.headers['X-WP-TotalPages']):break
    print('CHECK inventory',r.headers['X-WP-Total'],hits)
inventory()
