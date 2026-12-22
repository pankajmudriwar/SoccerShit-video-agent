import json,os,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from worker.fetchup_motion import LIB,plan,stage
from engine.compile_hyperframes import compile_composition
scenes=[dict(headline=title,spoken_text=title,start_sec=i*2,end_sec=2*i+2,cut_sec=2*i+2,
             cues={'c2':2*i+.83},html_content='<script>throw 4</script>',gsap_script='window.unsafe=1')
        for i,title in enumerate(['Cloud agent API','GitHub repository','Phone camera'])]
data={'words':[dict(word=w,start=2*i+k*.55,end=2*i+(k+1)*.55)
               for i,s in enumerate(scenes) for k,w in enumerate(s['headline'].split())]}
board=dict(title='Cloud API',scenes=scenes,theme_id='swiss_studio',render_style='swiss_studio',
           motion_plan=plan('demo','Cloud API',scenes))
stage(board)
with tempfile.TemporaryDirectory() as d,sync_playwright() as pw:
    root=Path(d)
    for k,v in [('board',board),('timestamps',data)]:
        (root/k).write_text(json.dumps(v))
    os.environ['GSAP_RUNTIME_PATH']=str(Path('/tmp/animation/node_modules/gsap/dist/gsap.min.js').absolute())
    compile_composition(root/'board',root/'timestamps',out_html_path=root/'index.html')
    b=pw.chromium.launch(executable_path='/usr/bin/google-chrome')
    page=b.new_page(viewport={'width':1080,'height':1920})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto((root/'index.html').as_uri(),wait_until='domcontentloaded',timeout=12000)
    print('CHECK JS',errors)
    assert not errors and not page.evaluate('window.unsafe')
    for i in [0,2,1,0]:
        print('CHECK seeking',i)
        page.evaluate('t=>{window.__timelines.main.seek(t,false)}',2*i+.7)
        assert page.locator('#fu'+str(i)+' svg .motion-headline').is_visible()
        assert page.locator('#fu'+str(i)+'cap0').is_visible()
        colors=page.locator('#fu'+str(i)+'cap0 span').evaluate_all("nodes=>nodes.map(el=>getComputedStyle(el).color)")
        assert colors[0]=='rgb(255, 255, 255)' and colors[1]=='rgb(108, 228, 255)',colors
        if len(colors)>2:assert colors[2]=='rgb(226, 232, 240)',colors
    from worker.fetchup_motion import compact_heading
    assert compact_heading("A plain git stash saved the","A plain git stash saved the edit but left config behind.")=="A plain git stash saved the edit"
    assert compact_heading("Check git status and verify","Check git status and verify the files before you drop anything.")=="Check git status"
    git=plan('git','Git CLI',[dict(headline='Save',spoken_text='run git stash push dash u')],facts=dict(source='https://git-scm.com/docs/git-stash',excerpt='git stash push -u'))
    assert git['shots'][0]['code']=='git stash push -u'
    assert git['shots'][0]['component'] in ('dev/terminal','dev/editor')
    print('CHECK seek, visible SVG headlines, Git flags and aligned captions')
    runtime=Path('remotion/src/fetchup.js').read_text().replace('export function','function')
    page.set_content('<body style="margin:0"><script>'+runtime+'</script></body>')
    spec=board['motion_plan']['shots'][0]
    spec.update(metrics=[dict(label='All',display='136 ms',value=136),dict(label='Filtered',display='23 ms',value=23)],source='FetchUp lab')
    print('CHECK library')
    for family,variants in LIB.items():
        print('CHECK family',family)
        for variant in variants.split():
            spec.update(component=family+'/'+variant)
            assert page.evaluate("""s=>[true,false].every(w=>[.1,.51,.92].every(t=>{
             const v=paint(s,t,w); document.body.innerHTML=v;
             return !v.includes("NaN") && !!document.querySelector('svg text') &&
              [...document.querySelectorAll('svg text')].every(n=>n.getComputedTextLength()>0)
            }))""",spec),variant
    print('CHECK 35 components, 2 ratios, 3 timestamps')
    b.close()
