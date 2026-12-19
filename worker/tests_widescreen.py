import unittest
from worker.longform_illustrations import illustrated_shots, repeated_lines, grounded
from worker.longform_director import _convert_to_editorial_archetype


class Widescreen(unittest.TestCase):
    def test_no_fake_metrics(self):
        for kind in ('economics_chart','clash_scorecard','timeline_escalation','mechanism_flow'):
            beat = dict(headline='Connection failed', spoken_text='The connection dropped the reply.')
            _convert_to_editorial_archetype(beat,kind)
            self.assertFalse(any(beat.get(k) for k in ('series','rows','nodes','milestones')))

    def test_illustrations(self):
        board = dict(words=[dict(w='record',start=3)],chapters=[dict(chapter_title='Timeout',beats=[
            dict(start_sec=0,end_sec=6,spoken_text='Check the payment record.',subject_label='payment',
                 result_label='record',headline='50% faster'),
            dict(start_sec=6,end_sec=11,spoken_text='A second refund would duplicate it.',headline='Another refund')
        ])])
        a,b = illustrated_shots(board)
        self.assertEqual(a['reveal'],3)
        self.assertEqual(a['kind'],'receipt')
        self.assertNotEqual(a['kind'],b['kind'])
        self.assertIn('payment',a['svg'])
        self.assertNotIn('50%',str(a))
        self.assertFalse(grounded('pay','payment'))

    def test_repeat(self):
        beats=[dict(spoken_text='The customer returns one of four jackets for a refund.')]
        self.assertTrue(repeated_lines(beats,beats))
        self.assertFalse(repeated_lines(beats,[]))

    def test_full_phrase_before_fuzzy_match(self):
        from worker.longform_director import _match_phrase_in_words
        words = [dict(w=w) for w in 'Your support agent checks. Your AI agent calls.'.split()]
        self.assertEqual(_match_phrase_in_words('Your AI agent calls', words, 0), 4)

    def test_subtitle_timestamps(self):
        from worker.youtube_captions import srt
        groups=[dict(start_sec=59.994,end_sec=60.3,words=[{'w':'Retry?'}]),
                dict(start_sec=60.32,end_sec=61,words=[{'w':'Check.'}])]
        self.assertIn('00:00:59,994 --> 00:01:00,320',srt(groups))

    def test_existing_upload_is_not_sent_twice(self):
        from worker.youtube_uploader import upload_job_to_youtube
        job=dict(id="job",yt_video_id="existing")
        self.assertEqual(upload_job_to_youtube(None,job,None)['yt_video_id'],'existing')

    def test_contradictory_qa_response_blocks_upload(self):
        from worker.longform_qa import parse_vision_qa_response
        self.assertFalse(parse_vision_qa_response('{"pass":true,"issues":["unrelated costs"]}')["pass"])
