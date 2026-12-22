import time,json,os
from pathlib import Path
from worker.config import get_supabase_admin,get_genai_client,update_job_status
from worker.director_agent import ViralScriptOutput,pass2_direct_storyboard,extract_word_timestamps,synthesize_and_clean_audio
from worker.render_pipeline import compile_qa_and_render
from worker.youtube_strategist import generate_youtube_strategy
from worker.companion import Companion,description
sb=get_supabase_admin()
id='643aa3cb-081c-44dc-9971-078e226774ef'
job=sb.table('video_jobs').select('*').eq('id',id).single().execute().data
assert not job.get('yt_video_id') and job['publish_mode']=='review_before_upload'
c=Companion(sb,job)
assert not c.get('publication.json') and c.state['mode']=='manual'
import subprocess,hashlib
folder=Path('.temp/jobs')/id
folder.mkdir(parents=True,exist_ok=True)
board=job['storyboard_json']
prev=board['meta']['qa_report']
assert prev['sha256']=='a19ab5efc8ebf823ce74a0a925819157df146e225755dcf0d80429a235db19ba'
raw=sb.storage.from_('job-exports').download(job['video_storage_path'])
assert hashlib.sha256(raw).hexdigest()==prev['sha256']
(folder/'original.mp4').write_bytes(raw)
audio=folder/'mix.mp3'
subprocess.run(['ffmpeg','-v','error','-i',str(folder/'original.mp4'),'-vn','-b:a','256k',str(audio)],check=True)
(folder/'tts_engine.txt').write_text(prev['tts_engine'])
ts=folder/'timestamps.json'
t=time.monotonic()
extract_word_timestamps(audio,ts,canonical_script=job['generated_script'])
stage={'realign_sec':round(time.monotonic()-t,2)}
p=board['motion_plan']
c.put('pre-heading-repair.json',board)
for shot in p['shots']:
    if shot.get('code')=='git stash show':
        shot['code']='git stash show -u --name-only'
    if shot['headline']=='Check git status and verify':
        shot['code']='git status'
        shot['component']='dev/terminal'
    if shot['headline']=='A plain git stash saved the':
        shot.update(code='git stash',component='dev/terminal')
p['layout']=[x['component'] for x in p['shots']]
from worker.fetchup_motion import seed
p['signature']=seed((p['layout'],p['transitions']))
out=compile_qa_and_render(sb,get_genai_client(),id,board,ts,audio,'FetchUp',folder,stage,job,resume_visuals=True)
qa=out['qa_report']
print('CHECK QA',qa['passed'],qa['score'],qa['size_bytes'])
c.rendered(qa['passed'] is True)
update_job_status(sb,id,status='awaiting_review',progress_percent=90,step_log='Review the corrected export and companion',extra=dict(video_public_url=out['video_public_url'],video_storage_path=out['video_storage_path'],thumbnail_public_url=out['thumbnail_public_url']))
