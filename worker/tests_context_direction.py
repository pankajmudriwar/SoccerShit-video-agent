import unittest
from unittest.mock import patch
from worker.context_director import direct, Plan, Shot, repair_illustrations


def timestamps(*lines):
    words = []
    for i, line in enumerate(lines):
        tokens = line.split()
        for j, token in enumerate(tokens):
            words.append(dict(word=token, start=i*4+4*j/len(tokens), end=i*4+4*(j+1)/len(tokens)))
    return dict(words=words, duration=len(lines)*4)


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.ts = timestamps("One checkout payment failed.", "Search the local database.", "The access key expired.")
        self.shot = Shot(kind="scan", top="Which", bottom="payment?", subject="Search", outcome="Failure",
                         chapter="Puzzle", trigger="payment")

    def test_data_driven_story(self):
        board = direct(None, 'Checkout', self.ts, 'Brand')
        self.assertEqual([s.visual_grammar for s in board.scenes], ['context_receipt','context_search','context_expired'])
        self.assertEqual(sum(s.html_content.count('data-at=') for s in board.scenes), len(self.ts['words']))
        self.assertTrue(all('cm-caption' in s.html_content and not s.needs_flux_image for s in board.scenes))

    def test_command_pair(self):
        ts = timestamps('Find the missing logs.', 'kubectl logs POD -c CONTAINER.',
                        'kubectl logs POD -c CONTAINER --previous.')
        board = direct(None, 'Logs', ts, '<Brand>')
        self.assertTrue(all('kubectl logs POD -c CONTAINER' in s.html_content for s in board.scenes[1:]))
        self.assertIn('--previous</text>', board.scenes[-1].html_content)
        self.assertIn('&lt;BRAND&gt;', board.scenes[0].html_content)

    @patch('worker.llm_router.call_with_fallback')
    def test_model_and_repair(self, model):
        model.return_value = Plan(shots=[self.shot, self.shot, self.shot.model_copy(update={'trigger':'key','top':'98%'})])
        board = direct(object(), 'Checkout', self.ts, 'Brand').model_dump()
        self.assertEqual([s['visual_grammar'] for s in board['scenes']], ['context_scan','context_search','context_expired'])
        before = board['scenes'][1].copy()
        model.return_value = self.shot.model_copy(update={'kind':'receipt'})
        self.assertTrue(repair_illustrations(object(), board, self.ts, {'scene1':['overflow']}))
        self.assertEqual(board['scenes'][0]['visual_grammar'], 'context_receipt')
        self.assertEqual(board['scenes'][1], before)
        self.assertEqual(board['scenes'][0]['cut_sec'], 4)

    @patch('worker.llm_router.call_with_fallback', side_effect=TimeoutError)
    def test_offline(self, model):
        self.assertEqual(direct(object(), 'Checkout', self.ts, 'Brand').visual_world, 'context_mode')

    def test_compiler_enters_first_frame_and_seeks(self):
        import json
        import os
        import tempfile
        from pathlib import Path
        if not os.getenv('GSAP_RUNTIME_PATH'):
            self.skipTest('Requires pinned GSAP runtime')
        from playwright.sync_api import sync_playwright
        from engine.compile_hyperframes import compile_composition
        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
            folder = Path(tmp)
            board = direct(None, 'Checkout', self.ts, 'Brand')
            (folder/'board.json').write_text(board.model_dump_json())
            (folder/'ts.json').write_text(json.dumps(self.ts))
            html = folder/'index.html'
            compile_composition(folder/'board.json', folder/'ts.json', out_html_path=html)
            browser = p.chromium.launch(args=['--no-sandbox'])
            page = browser.new_page(viewport={'width':1080, 'height':1920})
            page.route('https://**', lambda route: route.abort())
            page.goto(html.as_uri())
            for t, expected in [(0, 'scene1'), (8.5, 'scene3'), (5, 'scene2'), (0, 'scene1')]:
                ids = page.evaluate("""t=>{
                    window.__timelines.main.seek(t,false);
                    return [...document.querySelectorAll('.cm-caption')].filter(el =>
                        el.getBoundingClientRect().width && getComputedStyle(el).visibility==='visible'
                        && +getComputedStyle(el).opacity===1).map(el=>el.closest('.scene').id);
                }""", t)
                self.assertEqual(ids, [expected])
            browser.close()
