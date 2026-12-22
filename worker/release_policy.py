"""Read-only Actions preflight. Only a validated, newer Smart job may receive publishing credentials."""
from datetime import datetime
import json
import os

APPROVED = 'c561ce5aeabde5859e4221d07e3537f5ee512da126e76f4c225b63f5cc20d3b3'


def eligible(policy, created, mode):
    try:
        return (mode == 'smart_auto' and policy.get('enabled') is True
                and policy.get('revision') == APPROVED and policy.get('post') == 2704
                and datetime.fromisoformat(created) > datetime.fromisoformat(policy['validatedAt']))
    except (KeyError, TypeError, ValueError, AttributeError):
        return False


def preflight(sb, job_id):
    from worker.companion import Companion
    job = sb.table('video_jobs').select('id,created_at,storyboard_json').eq('id',job_id).single().execute().data
    c = Companion(sb, job)
    policy = json.loads(c.bucket.download('policy/smart.json'))
    return (eligible(policy, job['created_at'], c.state['mode'])
            and not c.get('recovery.json') and not c.state.get('url')
            and not c.get('publication.json'))


if __name__ == '__main__':
    from worker.config import get_supabase_admin
    try:
        permit = preflight(get_supabase_admin(), os.environ['TARGET_JOB'])
    except Exception as exc:
        print("Publication locked for this job.", type(exc).__name__)
        permit = False
    with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
        print('approved=' + ('owner-enabled' if permit else 'locked'), file=out)
