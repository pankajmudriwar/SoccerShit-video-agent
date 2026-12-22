"""Read the first fifteen exports after monitoring begins. Keep observations private."""
from datetime import datetime,timezone
import os
import requests

SINCE = '2026-12-22T04:10:57Z'


def summarize(job, state, stats):
    board=job.get('storyboard_json') or {}
    plan=board.get('motion_plan') or {}
    meta=board.get('meta') or {}
    timings=meta.get('timings') or {}
    events=state.get('events') or []
    rendered=next((e['at'] for e in events[::-1] if e['state']=='video_rendered'),None)
    started=state.get('startedAt')
    duration=round((datetime.fromisoformat(rendered)-datetime.fromisoformat(started)).total_seconds(),2) if started and rendered and rendered>started else None
    signals=meta.get('model_telemetry') or {}
    return dict(job=job['id'],created=job['created_at'],topic=board.get('title') or job.get('yt_title'),
        video_status=job['status'],primary=plan.get('primary'),support=plan.get('support'),
        scenes=plan.get('layout'),plan_similarity=plan.get('similarity') if plan.get('window') else None,
        measured_match=plan.get('closestMatch'),comparison_count=plan.get('comparisonCount'),
        generation_seconds=duration,render_seconds=timings.get('render_sec'),render_scope=timings.get('render_scope','encode and mux'),
        validation=state.get('validation'),article=state.get('article'),wordpress=state.get('wordpress'),
        url=state.get('url'),revision=state.get('revision'),hold=state.get('error'),
        failures=[x for x in events if x.get('reason')],
        publication_retries=max(0,state.get('article_publishing_attempts',0)-1),
        generation_retries=max(0,state.get('topic_discovered_attempts',0)-1),
        model_usage=signals,voice=meta.get('tts_engine'),cost_usd=signals.get('actual_cost_usd'),
        analytics=dict(synced=stats.get('synced_at'),retention=stats.get('retention_curve') or None,
          average_view_sec=stats.get('avg_view_duration_sec') or None,
          average_view_pct=stats.get('avg_view_percentage') or None,
          viewed_vs_swiped=stats.get('viewed_vs_swiped'),views=stats.get('views'),likes=stats.get('likes'),
          comments=stats.get('comments_count'),shares=stats.get('shares') if stats.get('avg_view_duration_sec') else None))


def collect():
    url=os.environ['SUPABASE_URL'].rstrip('/')
    token=os.environ['SUPABASE_SERVICE_ROLE_KEY']
    headers={'apikey':token,'Authorization':'Bearer '+token,'Cache-Control':'no-cache'}
    def get(path,params=None):
        r=requests.get(url+path,params=params,headers=headers,timeout=25,allow_redirects=False)
        if r.status_code!=200:raise RuntimeError('Read failed: HTTP '+str(r.status_code))
        return r.json()
    jobs=get('/rest/v1/video_jobs',dict(select='id,created_at,status,yt_title,yt_video_id,storyboard_json',
          created_at='gt.'+SINCE,video_storage_path='not.is.null',order='created_at.asc,id.asc',limit=15))
    rows=[]
    for job in jobs:
        state=get('/storage/v1/object/authenticated/fetchup-editorial/'+job['id']+'/lifecycle.json')
        analytics=[]
        if job['yt_video_id']:
            analytics=get('/rest/v1/yt_video_insights',dict(youtube_video_id='eq.'+job['yt_video_id'],
                select='synced_at,retention_curve,avg_view_duration_sec,avg_view_percentage,views,likes,comments_count,shares'))
        rows.append(summarize(job,state,analytics[0] if analytics else {}))
    return dict(since=SINCE,as_of=datetime.now(timezone.utc).isoformat(),limit=15,records=rows)


if __name__=='__main__':
    from publication.monitor import persist
    report=collect()
    persist('production-15',report)
    print('Private production observation count',len(report['records']))
