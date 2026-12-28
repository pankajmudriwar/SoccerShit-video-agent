import unittest
from worker.longform_preflight import compact, safe_display


class DisplayContract(unittest.TestCase):
    def test_whitespace_and_technical_terms(self):
        self.assertEqual(compact('  Rust   API   ',14),'Rust API')
        self.assertEqual(compact('application programming interface',14),'API')
        self.assertEqual(compact('4.1 MiB',4),'4.1 MiB')
        self.assertEqual(compact('x'*80,43),'x'*80)

    def test_context_headline(self):
        self.assertEqual(safe_display('The hidden memory cost of a longer chat with local AI', '', ''),
                         'Memory Cost of Longer Local AI Chats')
        self.assertEqual(safe_display('Why longer chats consume more VRAM on local AI models','',''),
                         'Why Longer Chats Consume More VRAM')
