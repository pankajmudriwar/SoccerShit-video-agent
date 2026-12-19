"""Build a selectable caption track from the studio's word-aligned groups."""
from pathlib import Path


def stamp(seconds):
    ms = round(seconds * 1000)
    minutes, remainder = divmod(ms, 60_000)
    hours, minutes = divmod(minutes, 60)
    seconds, ms = divmod(remainder, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def srt(groups):
    cues = []
    for i, group in enumerate(groups):
        start = max(0, float(group['start_sec']))
        end = float(group['end_sec']) + .12
        if i + 1 < len(groups):
            end = min(end, float(groups[i+1]['start_sec']))
        text = ' '.join(w['w'].strip() for w in group['words']).strip()
        if end > start and text:
            cues.append(f"{len(cues)+1}\n{stamp(start)} --> {stamp(end)}\n{text}\n")
    return '\n'.join(cues)


def upload_english_track(youtube, video_id, groups, folder: Path):
    try:
        from googleapiclient.http import MediaFileUpload
        content = srt(groups)
        if not content:
            return False
        path = folder / 'English.srt'
        path.write_text(content, encoding='utf-8')
        youtube.captions().insert(
            part='snippet',
            body={'snippet': {'videoId': video_id, 'language': 'en',
                              'name': 'English', 'isDraft': False}},
            media_body=MediaFileUpload(str(path), mimetype='application/octet-stream'),
        ).execute()
        return True
    except Exception as exc:
        print('[YouTube] Subtitle upload unavailable:', type(exc).__name__)
        return False
