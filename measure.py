from worker.fetchup_motion import inspect_frames,structure
from worker.config import get_supabase_admin
import subprocess,requests,json,os
from pathlib import Path
sb=get_supabase_admin()
import time,hashlib
jobid='643aa3cb-081c-44dc-9971-078e226774ef'
for _ in range(120):
    current=sb.table('video_jobs').select('status,storyboard_json,generated_script').eq('id',jobid).single().execute().data
    if current['status']=='awaiting_review' and current['storyboard_json']['meta']['qa_report'].get('sha256')!='a19ab5efc8ebf823ce74a0a925819157df146e225755dcf0d80429a235db19ba':break
    time.sleep(5)
else:raise RuntimeError("Repair not ready")
past=[]
for id in ["d7b6552f-3054-4822-8b3b-9b9577eeec09","e34dbe45-8423-4b23-9654-e97f20ce692a","651aec25-f738-41f2-80a5-aa51e68b8c3e","643aa3cb-081c-44dc-9971-078e226774ef"]:
    j=sb.table('video_jobs').select('video_storage_path,storyboard_json').eq('id',id).single().execute().data
    if not j.get('video_storage_path'):continue
    b=j['storyboard_json']
    p=b.get('motion_plan')
    if not p:
        scenes=b['scenes']
        layout=[s['visual_grammar'] for s in scenes]
        p=dict(layout=layout,primary='context',opening=layout[0],transitions=[s['transition_type'] for s in scenes],shots=[dict(component=s['visual_grammar'],camera=s['camera_preset'],purpose=s['visual_grammar'],seed=0,**{'start':s['start_sec'],'duration':s['cut_sec']-s['start_sec'],'cue':.5}) for s in scenes])
    raw=sb.storage.from_('job-exports').download(j['video_storage_path'])
    Path('clip.mp4').write_bytes(raw)
    ok=inspect_frames('clip.mp4',{'motion_plan':p},past)
    print('CHECK original',id[:8],len(raw),ok,p.get('closestMatch'),p.get('frameSimilarity'))
    past.append(p)
    if id.startswith('643aa3cb'):
        meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json','clip.mp4']))
        for stream in meta['streams']:print('CHECK media',stream['codec_name'],stream.get('width'),stream.get('height'),stream.get('duration'),stream.get('r_frame_rate'))
        from PIL import Image
        import io,base64
        img=Image.new('RGB',(900,1280))
        for i in range(12):
            t=(i+.36)*float(meta['streams'][0]['duration'])/12
            out=subprocess.check_output(['ffmpeg','-loglevel','error','-ss',str(t),'-i','clip.mp4','-frames:v','1','-vf','scale=225:400','-f','image2pipe','-vcodec','png','-'])
            img.paste(Image.open(io.BytesIO(out)),(i%4*225,i//4*410))
        buf=io.BytesIO();img.save(buf,format='JPEG',quality=82)
        data=base64.b64encode(buf.getvalue()).decode()

        from worker.companion import Companion
        state=Companion(sb,dict(id=id))
        preview=state.bucket.download(id+'/preview.json')
        assert hashlib.sha256(preview).hexdigest()==state.state['revision']
        assert hashlib.sha256(current['generated_script'].encode()).hexdigest()==json.loads(preview)['script_hash']
        assert hashlib.sha256(raw).hexdigest()==b['meta']['qa_report']['sha256']
        table='fetchup_validation_643aa3cb'
        feedback=sb.table(table).select('feedback').eq('id',id).single().execute().data['feedback']
        audio=subprocess.check_output(['ffmpeg','-loglevel','error','-i','clip.mp4','-t','7','-ar','16000','-ac','1','-f','mp3','-b:a','48k','-'])
        feedback.update(grid=data,sound=base64.b64encode(audio).decode(),match=p.get('closestMatch'),exact=json.loads(preview)['html'],qa=state.state['qa'])
        sb.table(table).update(dict(feedback=feedback)).eq('id',id).execute()
        print("CHECK matched MP4, narration and draft digests",state.state['qa'])
