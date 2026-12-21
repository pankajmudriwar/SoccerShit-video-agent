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
script=sb.table('fetchup_validation_643aa3cb').select('candidate').eq('id',id).single().execute().data['candidate'][-1]
assert script.startswith('You ran git stash.')
client=get_genai_client()
folder=Path('.temp/jobs')/id
folder.mkdir(parents=True,exist_ok=True)
c.put('first-render.json',dict(script=job['generated_script'],board=job['storyboard_json']),new=True)
t=time.monotonic()
audio=synthesize_and_clean_audio(script,folder,voice_preset='charon_storyteller')
stage={'tts_sec':round(time.monotonic()-t,2)}
t=time.monotonic()
ts=folder/'timestamps.json'
data=extract_word_timestamps(audio,ts,canonical_script=script)
brief=ViralScriptOutput(title='Why git stash leaves new files behind',spoken_narration=script,theme_recommendation='swiss_brutalist')
board=pass2_direct_storyboard(client,brief,data,job['instructions']+' Show commands as literal flags. Keep headings complete and short. Use the untracked file named config throughout.', 'FetchUp',render_style='swiss_studio',work_dir=folder)
stage['alignment_direction_sec']=round(time.monotonic()-t,2)
update_job_status(sb,id,status='directing',progress_percent=55,step_log='Repairing Git demonstration and caption spacing',extra={'generated_script':script})
job['generated_script']=script
out=compile_qa_and_render(sb,client,id,board,ts,audio,'FetchUp',folder,stage,job)
qa=out['qa_report']
print('CHECK QA',qa['passed'],qa['score'],qa['size_bytes'])
c=Companion(sb,job)
c.rendered(qa['passed'] is True)
meta=generate_youtube_strategy(client,script,job['instructions'])
update_job_status(sb,id,status='awaiting_review',progress_percent=90,step_log='Manual review required',extra=dict(yt_title=meta.title,yt_description=description(meta.description),yt_tags=meta.tags,yt_pinned_comment=meta.pinned_comment,video_public_url=out['video_public_url'],video_storage_path=out['video_storage_path'],thumbnail_public_url=out['thumbnail_public_url']))
