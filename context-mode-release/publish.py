"""One-off publication for the verified OpenStackDaily short and its FetchUp article.

Run with no arguments for the offline check. A release requires --publish and
uses the same environment bindings as the repository's GitHub Actions worker.
No keys or tokens are stored in this package. No user-controlled redirects.
"""
import base64
import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent
VIDEO = BASE / 'Context-Mode.mp4'
SHA = 'e20d05eb589788985b8a67967b72692d61d152a05b217e523d56e887079b0775'
META = json.loads((BASE / 'metadata.json').read_text())
GUIDE = (BASE / 'article.html').read_text()
YT = 'https://www.googleapis.com/youtube/v3/'
WP = 'https://www.fetchup.xyz/wp-json/wp/v2/'
HANDLE = 'openstackdaily'

class Stop(RuntimeError):
    pass

def need(ok, msg):
    if not ok:
        raise Stop(msg)

def offline():
    need(VIDEO.stat().st_size < 50_000_000, 'File over size limit.')
    need(hashlib.sha256(VIDEO.read_bytes()).hexdigest() == SHA, 'Video checksum mismatch.')
    need(GUIDE.count('<!-- VIDEO -->') == 1 and '{{' not in GUIDE, 'Article incomplete.')
    need(0 < len(META['title']) <= 100 and len(META['description']) < 5000, 'Bad metadata.')
    print('Verified MP4, metadata, and companion article.', flush=True)

def call(name, method, url, **kwargs):
    try:
        res = requests.request(method,url,allow_redirects=False,timeout=(15,150),**kwargs)
        if not res.ok or res.is_redirect:
            reason = ''
            try:
                obj=res.json()
                code=obj.get('code') or obj.get('error',{}).get('errors',[{}])[0].get('reason')
                if code and re.fullmatch('[a-zA-Z_]{1,50}',str(code)):
                    reason = ' '+str(code)
            except (ValueError,AttributeError,IndexError):
                pass
            raise Stop(f'{name} failed. HTTP {res.status_code}{reason}. Verify state before retrying.')
        return res.json()
    except (requests.RequestException,ValueError):
        raise Stop(f'{name} could not be confirmed. Verify state before retrying.') from None

def youtube():
    sb = os.environ['SUPABASE_URL'].rstrip('/')
    need(re.fullmatch(r'https://[a-z0-9-]+[.]supabase[.]co',sb),'Unexpected Supabase host.')
    admin = os.environ['SUPABASE_SERVICE_ROLE_KEY']
    rows=call('YouTube connection','GET',sb+'/rest/v1/youtube_credentials',
              params={'select':'channel_id,refresh_token','id':'eq.1','limit':'1'},
              headers={'apikey':admin,'Authorization':'Bearer '+admin})
    need(len(rows)==1,'Connect OpenStackDaily in the studio first.')
    access=call('YouTube OAuth refresh','POST','https://oauth2.googleapis.com/token',
                data={'grant_type':'refresh_token','client_id':os.environ['YOUTUBE_CLIENT_ID'],
                      'client_secret':os.environ['YOUTUBE_CLIENT_SECRET'],
                      'refresh_token':rows[0]['refresh_token']})['access_token']
    headers={'Authorization':'Bearer '+access}
    channels=call('Channel lookup','GET',YT+'channels',params={'part':'snippet,contentDetails','mine':'true'},headers=headers)['items']
    need(len(channels)==1,'Expected a single connected channel.')
    ch=channels[0]
    need(ch['snippet'].get('customUrl','').lower().strip('@')==HANDLE and ch['id']==rows[0]['channel_id'],
         'Connected channel ID or handle differs from @openstackdaily. No upload.')
    matches=[]
    params={'part':'snippet','playlistId':ch['contentDetails']['relatedPlaylists']['uploads'],'maxResults':50}
    while True:
        data=call('Existing uploads','GET',YT+'playlistItems',headers=headers,params=params)
        for item in data['items']:
            snippet=item['snippet']
            if snippet['title']==META['title']:
                need(snippet['description'].strip()==META['description'].strip(),'An upload with this title already exists. Review manually.')
                matches.append(snippet['resourceId']['videoId'])
        if not data.get('nextPageToken'):break
        params['pageToken']=data['nextPageToken']
    need(len(matches)<=1,'Multiple uploads with this title. Review manually.')
    return headers,ch['id'],matches

def wp_access():
    pair=os.environ['WP_USERNAME']+':'+os.environ['WP_APP_PASSWORD']
    headers={'Authorization':'Basic '+base64.b64encode(pair.encode()).decode()}
    me=call('FetchUp account','GET',WP+'users/me',headers=headers,params={'context':'edit','_fields':'capabilities'})
    need(me.get('capabilities',{}).get('publish_posts'),'FetchUp publishing permission missing.')
    cats=call('Technology category','GET',WP+'categories',headers=headers,params={'slug':'technology','_fields':'id'})
    need(len(cats)==1,'Technology category not found.')
    posts=call('Existing article','GET',WP+'posts',headers=headers,params={'slug':META['slug'],'status':'any','context':'edit','_fields':'id,content,status,link'})
    need(len(posts)<=1,'Duplicate FetchUp slug. Review manually.')
    return headers,cats[0]['id'],posts

def upload(headers):
    body={'snippet':{k:META[k] for k in ['title','description','tags','categoryId']},
          'status':{'privacyStatus':'public','selfDeclaredMadeForKids':False}}
    sep=b'OpenStackDailyContextModee20d05eb'
    payload=(b'--'+sep+b'\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n'+json.dumps(body).encode()+
             b'\r\n--'+sep+b'\r\nContent-Type: video/mp4\r\n\r\n'+VIDEO.read_bytes()+b'\r\n--'+sep+b'--\r\n')
    res=call('YouTube upload','POST','https://www.googleapis.com/upload/youtube/v3/videos',
             params={'part':'snippet,status','uploadType':'multipart','notifySubscribers':'false'},
             data=payload,headers={**headers,'Content-Type':'multipart/related; boundary='+sep.decode()})
    return res['id']

def release():
    for key in ['SUPABASE_URL','SUPABASE_SERVICE_ROLE_KEY','YOUTUBE_CLIENT_ID','YOUTUBE_CLIENT_SECRET','WP_USERNAME','WP_APP_PASSWORD']:
        need(os.getenv(key),'Missing '+key)
    yh,channel,matches=youtube()
    wh,cat,posts=wp_access()
    need(not posts or matches,'An article already exists with this slug. Review manually.')
    vid=matches[0] if matches else upload(yh)
    need(re.fullmatch('[a-zA-Z0-9_-]{11}',vid),'Unexpected upload response.')
    for _ in range(30):
        items=call('Video verification','GET',YT+'videos',headers=yh,params={'part':'snippet,status','id':vid})['items']
        if items:
            video=items[0]
            need(video['snippet']['channelId']==channel,'Unexpected upload channel.')
            state=video['status']['uploadStatus']
            need(state not in ('failed','rejected','deleted'),'YouTube processing stopped. Review upload.')
            if state=='processed' and video['status']['privacyStatus']=='public':break
        time.sleep(10)
    else:raise Stop('Upload not yet confirmed public. Article held for review. Check YouTube Studio.')
    url='https://www.youtube.com/shorts/'+vid
    print('::notice title=YouTube verified::'+url,flush=True)
    if posts:
        post=posts[0]
        need(post['status']=='publish' and vid in post['content']['raw'],'Existing article requires manual review.')
    else:
        video_html='<p><a href="'+url+'">Watch the checkout puzzle on OpenStackDaily</a></p>'
        post=call('FetchUp article','POST',WP+'posts',headers=wh,json={
            'slug':META['slug'],'title':META['article_title'],'excerpt':META['excerpt'],
            'content':GUIDE.replace('<!-- VIDEO -->',video_html),'categories':[cat],'status':'publish'})
    view=call('Public article verification','GET',WP+'posts/'+str(int(post['id'])),params={'_fields':'link,status,content,slug'})
    need(view['status']=='publish' and view['slug']==META['slug'] and vid in view['content']['rendered'],'Review live post.')
    link=view['link']
    need(re.fullmatch(r'https://www[.]fetchup[.]xyz/[A-Za-z0-9/_-]+',link),'Verify canonical post address manually.')
    print('::notice title=FetchUp verified::'+link,flush=True)

if __name__=='__main__':
    try:
        offline()
        if sys.argv[1:]==['--publish']:release()
        elif sys.argv[1:]:raise Stop('Use no arguments for offline checks, or --publish to publish.')
    except Stop as exc:
        print('::error::'+str(exc))
        sys.exit(1)
    except Exception as exc:
        print('::error::Publication could not be confirmed. Check live state. '+type(exc).__name__)
        sys.exit(1)
