import json,os,subprocess,time,shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
from PIL import Image,ImageDraw
from worker.fetchup_motion import LIB,plan,inspect_frames
from imageio_ffmpeg import get_ffmpeg_exe

out=Path('samples')
out.mkdir(exist_ok=True)
os.symlink(get_ffmpeg_exe(),out/'ffmpeg')
os.environ["PATH"]=str(out.absolute())+':'+os.environ['PATH']
# FetchUp browser measurement, 20 Dec 2026. Three samples in each condition.
facts=dict(source='FetchUp  /  mobile lab  •  Dec 2026',excerpt='All tags 136 ms   Filtered 23 ms',
    metrics=[dict(label='All tags',value=136,display='136 ms',unit='ms'),dict(label='Filtered',value=23,display='23 ms',unit='ms')])
topics=[
 ('AI model access','AI model inference security','Token access check','Scan the signal','hud'),
 ('Smartphone camera','Smartphone camera lens hardware','Inside the lens','Phone profile','product'),
 ('Stop the double refund','Stop wrong refund twice','One approval','Two retries','type'),
 ('Cloud agent pipeline','Agent API queue pipeline','Agent calls API','Route the request','iso'),
 ('Mobile benchmark','Median benchmark data 136 ms and 23 ms','Script time','Filter the tags','data'),
 ('GitHub repo navigation','GitHub repository files code','Find the README','Read the source','dev'),
 ('Industry timeline','Industry news company history','A policy shift','Market reaction','documentary'),
 ('Cloud agent queue','Agent queue API pipeline','Branch the flow','Return a result','iso'),
 ('Python counter','Python code file function','Define the function','Check the boundary','dev')]
def scenes(t):
    title,body,a,b,_=t
    return [dict(headline=x,spoken_text=body,start_sec=i*2,end_sec=i*2+2) for i,x in enumerate([title,a,b])]
runtime=Path('remotion/src/fetchup.js').read_text().replace('export function','function')
past=[]
sheet=Image.new('RGB',(3*320,3*569))
start=time.monotonic()
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox'])
    p=b.new_page(viewport={'width':540,'height':960})
    p.set_content('<body style="margin:0"><script>'+runtime+'</script></body>')
    for n,topic in enumerate(topics):
        title=topic[0]
        sample=plan(str(n),title,scenes(topic),past,facts=facts if n==4 else None)
        assert sample['primary']==topic[-1],sample
        assert sample==plan(str(n),title,scenes(topic),past,facts=facts if n==4 else None)
        assert not any(old['layout']==sample['layout'] for old in past)
        demoLabels=[
          [['Gate','Access','Token'],['Token','Check','Scope'],['Input','Signal','Drift']],
          [['Lens','Focus','Sensor'],['Light','Optics','Frame'],['Lens','Detail','Edge']],
          [['One approval','One key','One refund'],['Same','Approval','ID'],['Retry safely','Check','First']],
          [['Agent','API','Queue'],['Router','Tool A','Tool B'],['Tool A','Tool B','Result']],
          [['Before','After','Latency']]*3,
          [['Repo','README','License'],['Repo','Docs','README'],['Usage','Example','Setup']],
          [['Proposal','Review','Decision'],['Draft','Release','Policy'],['Old rule','New rule','Scope']],
          [['Agent','Queue','Worker'],['Queue','Worker A','Worker B'],['Worker','Retry','Queue']],
          [['Input','Limit','Output'],['n','min','99'],['98','99','100']]]
        for k,shot in enumerate(sample['shots']):
            shot['labels']=demoLabels[n][k]
            if n==8:shot['code']='return min(n + 1, 99)'
        fn=out/f'{n+1}-{topic[-1]}.mp4'
        ff=subprocess.Popen(['ffmpeg','-v','error','-y','-f','image2pipe','-framerate','24','-i','-','-c:v','libx264','-preset','veryfast','-crf','19','-pix_fmt','yuv420p',str(fn)],stdin=subprocess.PIPE)
        for i,shot in enumerate(sample['shots']):
            for j in range(48):
                p.evaluate('([s,t])=>document.body.innerHTML=paint(s,t)',[shot,j/48])
                raw=p.screenshot(type='jpeg',quality=91)
                ff.stdin.write(raw)
                if i==0 and j==34:
                    import io
                    sheet.paste(Image.open(io.BytesIO(raw)).resize((320,569)),(320*(n%3),569*(n//3)))
        ff.stdin.close()
        assert ff.wait()==0
        assert inspect_frames(fn,{'motion_plan':sample},past)
        print('CHECK similarity',n,sample.get('closestMatch'))
        past.insert(0,sample)
        print('CHECK clip',n,sample['layout'],sample['frameSimilarity'],fn.stat().st_size,flush=True)
        sheet.save(out/'grid.jpg',quality=92)
        (out/'directions.json').write_text(json.dumps(past,indent=2))
    # Negative control: same renderer and choreography, different content and colors.
    from copy import deepcopy
    clone=deepcopy(past[0])
    for s in clone['shots']:
        s.update(headline='Other technology',labels=['Foo','Bar','Baz'])
    fn=out/'control.mp4'
    ff=subprocess.Popen(['ffmpeg','-v','error','-y','-f','image2pipe','-framerate','24','-i','-','-c:v','libx264','-preset','veryfast','-crf','19','-pix_fmt','yuv420p',str(fn)],stdin=subprocess.PIPE)
    p.evaluate("document.body.style.filter='hue-rotate(120deg)'")
    for s in clone['shots']:
        for j in range(48):
            p.evaluate('([s,t])=>document.body.innerHTML=paint(s,t)',[s,j/48])
            ff.stdin.write(p.screenshot(type='jpeg',quality=91))
    ff.stdin.close()
    assert ff.wait()==0
    assert not inspect_frames(fn,{'motion_plan':clone},past)
    print('CHECK control',clone['closestMatch'])
    fn.unlink()
    b.close()
import base64,io
buf=io.BytesIO()
sheet.resize((738,1312)).save(buf,format='JPEG',quality=78)
encoded=base64.b64encode(buf.getvalue()).decode()
for j in range(0,len(encoded),5000):print('GRIDJPEG',encoded[j:j+5000])
print('CHECK seconds',round(time.monotonic()-start,1))
