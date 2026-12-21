import os,subprocess,secrets
from playwright.sync_api import sync_playwright
pin=secrets.token_urlsafe()
env={**os.environ,'APP_ACCESS_PIN':pin,'SESSION_SECRET':secrets.token_urlsafe(),'NEXT_TELEMETRY_DISABLED':'1'}
server=subprocess.Popen(['npm','run','dev','--','-H','127.0.0.1'],cwd='web',env=env)
try:
    subprocess.run(['curl','--retry','20','--retry-connrefused','--retry-delay','1','-s','-o','/dev/null','http://127.0.0.1:3000/'],check=True)
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox'])
        p=b.new_page(service_workers='block',base_url='http://127.0.0.1:3000')
        assert p.request.post('/api/auth/login',data={'pin':pin}).ok
        p.set_default_timeout(60000)
        id='00000000-0000-0000-0000-000000000001'
        job=dict(id=id,status='awaiting_review',progress_percent=90,source_type='text',raw_text='Sample job',yt_title='Sample job',render_style='swiss_studio',created_at='2026-12-21T10:00:00Z',storyboard_json=dict(meta={},motion_plan=dict(primary='dev',support='iso',window=3,similarity=.42,reuse='Illustrative data • isolated UI test',shots=[dict(component='dev/terminal',purpose='code')])))
        p.route('**/api/jobs/**',lambda r:r.fulfill(json=dict(mode='manual',validation='hold',article='held',error='Sample hold • verify command against the source') if 'publish-wp' in r.request.url else dict(job=job)))
        p.goto('/jobs/'+id)
        el=p.get_by_text('FetchUp Technology Guide',exact=True).locator('../..')
        el.get_by_text('Sample hold',exact=False).first.wait_for()
        for n,w in [('desktop',1320),('mobile',390)]:
            p.set_viewport_size({'width':w,'height':960})
            el.screenshot(path=n+'.png')
        p.route('**/api/article-policy',lambda r:r.fulfill(json={'enabled':r.request.method=='GET'}))
        p.goto('/')
        switch=p.get_by_text('Disable Smart Auto immediately')
        switch.wait_for()
        switch.locator('..').screenshot(path='disable.png')
        switch.click()
        switch.wait_for(state='hidden')
        print('CHECK dashboard fixture passed')
        b.close()
finally:server.terminate()
