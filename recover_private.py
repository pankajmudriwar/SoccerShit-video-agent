import os,json,contextlib,io
from worker.config import get_supabase_admin
from worker.companion import Companion,read,API
sb=get_supabase_admin()
sources=[
('https://docs.pytest.org/en/stable/how-to/parametrize.html','Python developer testing: turn agent guesses into pytest input cases. Do not claim speed or race detection.'),
('https://docs.cloud.google.com/spanner/docs/graph/overview','Google Cloud Spanner Graph for AI developer tools: model code dependencies without claiming automatic indexing or savings.'),
('https://code.claude.com/docs/en/costs','AI developer guide to Claude Code cost diagnostics and context usage. Focus on measuring cost, not predicted savings.'),
('https://code.claude.com/docs/en/best-practices','Claude Code AI developer workflow: when to clear context and how to write a short handoff between tasks.')]
ids=["d7b6552f-3054-4822-8b3b-9b9577eeec09","e34dbe45-8423-4b23-9654-e97f20ce692a","2b2dd680-2d95-40a8-be14-72047447ad68","651aec25-f738-41f2-80a5-aa51e68b8c3e"]
for i,id in enumerate(ids+['643aa3cb-081c-44dc-9971-078e226774ef']):
    try:
        j=sb.table('video_jobs').select('*').eq('id',id).single().execute().data
        c=Companion(sb,j)
        if i<4 and not c.state['events'] and os.getenv('RECOVER')=='yes':
            assert c.state['mode']=='manual' and not c.get('preview.json') and not c.get('publication.json')
            board=j['storyboard_json']
            assert not board['meta'].get('fetchup_article') and j['video_storage_path']
            script=j.get('generated_script') or ' '.join(w['w'] for w in board['words'])
            assert len(script)>100
            url,angle=sources[i]
            j.update(raw_text=url,yt_title=angle)
            c.put('recovery.json',dict(script=script,angle=angle,source=url,mode='manual'),new=True)
            with contextlib.redirect_stdout(io.StringIO()):
                c.begin(url)
                c.prepare(script)
                q=board['meta']['qa_report']
                c.rendered(q.get('passed',q.get('pass')) is True)
        s=c.state
        print('CHECK',id[:8],s.get('validation'),s.get('revision','') or '-',str(s.get('error','')).split(':')[0][:65],bool(c.get('candidate.json')))
        if i==4:print('CHECK timing',[(x['state'],x['at'][11:23]) for x in s['events']])
    except Exception as e:print('CHECK failure',id[:8],type(e).__name__)
