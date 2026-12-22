import os,subprocess,secrets
from playwright.sync_api import sync_playwright
pin=secrets.token_urlsafe()
env={**os.environ,'APP_ACCESS_PIN':pin,'SESSION_SECRET':secrets.token_urlsafe(),'NEXT_TELEMETRY_DISABLED':'1'}
server=subprocess.Popen(['npm','run','dev','--','-H','127.0.0.1'],cwd='web',env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
try:
    subprocess.run(['curl','--retry','20','--retry-connrefused','--retry-delay','1','-s','-o','/dev/null','http://127.0.0.1:3000/'],check=True)
    with sync_playwright() as pw:
        b=pw.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox'])
        p=b.new_page(base_url='http://127.0.0.1:3000',service_workers='block',viewport={'width':1300,'height':950})
        assert p.request.post('/api/auth/login',data={'pin':pin}).ok
        p.set_default_timeout(60000)
        assert p.request.get('/api/article-policy').json()['enabled']
        p.goto('/')
        switch=p.get_by_text('Disable Smart Auto immediately')
        switch.wait_for()
        label=switch.locator('..')
        assert label.locator('select').input_value()=='smart_auto'
        label.screenshot(path='default-mode.png')
        print('CHECK dashboard Smart Auto default and shutdown visible')
        p.goto('/jobs/643aa3cb-081c-44dc-9971-078e226774ef')
        el=p.get_by_text('FetchUp Technology Guide',exact=True).locator('../..')
        el.get_by_text('https://www.fetchup.xyz/git-stash-untracked-files/',exact=True).wait_for()
        el.screenshot(path='published-guide.png')
        p.set_viewport_size({'width':390,'height':950})
        el.screenshot(path='mobile-guide.png')
        print('CHECK dashboard shows exact live guide URL')
        b.close()
finally:server.terminate()
