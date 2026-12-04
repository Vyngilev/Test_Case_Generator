"""ado_images: поиск картинок в work item / Wiki, безопасность токена и распознавание файлов — без сети."""
import struct, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'scripts'))
import ado_images as ai  # noqa: E402

ATT = 'https://dev.azure.com/valetax/74f77112-47f5-4b78-bd0c-c6dfb6d4dba5/_apis/wit/attachments/'
G1, G2, G3 = ('91eadf2c-2196-4311-878f-c3eee3523d1e', '0b1dcc07-a2ec-4e8b-bec6-371834d7eeb2',
              'c8db0631-5bb4-4cdf-b3ce-0b4878a3eafa')
PNG = b'\x89PNG\r\n\x1a\n' + b'\x00\x00\x00\rIHDR' + struct.pack('>II', 640, 480) + b'\x08\x06\x00\x00\x00'


class TestCollect(unittest.TestCase):
    def test_work_item_fields_comments_attachments(self):
        item = {'fields': {
            'System.Title': 'no images',
            'Custom.Designlinks': f'<div><img src="{ATT}{G1}?fileName=image.png" alt=Image></div>'
                                  f"<img alt='Second' src='{ATT}{G2}?fileName=image.png'>",
            'Microsoft.VSTS.Common.AcceptanceCriteria': f'<img src="{ATT}{G1.upper()}?fileName=dup.png">',
        }, 'relations': [
            {'rel': 'AttachedFile', 'url': ATT + G3, 'attributes': {'name': 'mockup.PNG'}},
            {'rel': 'AttachedFile', 'url': ATT + 'x', 'attributes': {'name': 'spec.pdf'}},
            {'rel': 'System.LinkTypes.Related', 'url': 'https://dev.azure.com/valetax/_apis/wit/workItems/1'},
        ]}
        comments = [{'id': 7, 'text': '<p>see <img src="blob:https://dev.azure.com/abc"></p>'}]
        found = ai.collect_wi(item, comments)
        self.assertEqual([f['where'] for f in found], ['Designlinks', 'Designlinks', 'comment7', 'attachments'])
        self.assertEqual(found[0]['guid'], G1)  # дубль того же GUID в AC не скачивается второй раз
        self.assertEqual(found[1]['alt'], 'Second')
        self.assertEqual(found[3]['name'], 'mockup.PNG')

    def test_wiki_markdown(self):
        md = ('![a](/.attachments/image-1.png) text ![b](.attachments/Untitled%20Diagram.drawio-2.png)\n'
              '![a again](/.attachments/image-1.png) <img src="blob:https://dev.azure.com/e3" alt="Screenshot">')
        found = ai.collect_wiki(md)
        self.assertEqual([f['src'] for f in found],
                         ['/.attachments/image-1.png', '/.attachments/Untitled%20Diagram.drawio-2.png',
                          'blob:https://dev.azure.com/e3'])
        url = ai.download_url(found[1], 'valetax', 'Valetax')
        self.assertIn('/_apis/git/repositories/Valetax.wiki/items?', url)
        self.assertIn('Untitled+Diagram.drawio-2.png', url)
        self.assertIsNone(ai.download_url(found[2], 'valetax', 'Valetax'))


class TestSafety(unittest.TestCase):
    def test_token_goes_only_to_org_azure(self):
        self.assertTrue(ai.allowed_host(ATT + G1))
        self.assertTrue(ai.allowed_host('https://valetax.visualstudio.com/_apis/x'))
        for bad in ('http://dev.azure.com/valetax/x', 'https://dev.azure.com/other/x',
                    'https://evil.com/dev.azure.com/valetax/', 'https://dev.azure.com.evil.com/valetax/x',
                    'https://valetax.visualstudio.com.evil.com/x'):
            self.assertFalse(ai.allowed_host(bad), bad)
        with self.assertRaises(ValueError):
            ai.get('https://evil.com/a.png', 'TOKEN')

    def test_external_img_not_fetched(self):
        e = {'where': 'Description', 'src': 'https://evil.com/a.png', 'guid': None}
        self.assertIsNone(ai.download_url(e, 'valetax', 'Valetax'))


class TestFetch(unittest.TestCase):
    def test_sniff(self):
        self.assertEqual(ai.sniff(PNG), ('png', 640, 480))
        self.assertEqual(ai.sniff(b'GIF89a' + struct.pack('<HH', 10, 20))[0], 'gif')
        self.assertIsNone(ai.sniff(b'{"error": "not found"}'))

    def test_fetch_all_writes_files_and_marks_unavailable(self):
        entries = [{'where': 'Designlinks', 'src': ATT + G1, 'alt': 'Image', 'name': '', 'guid': G1},
                   {'where': 'Designlinks', 'src': ATT + G2, 'alt': '', 'name': '', 'guid': G2},
                   {'where': 'comment7', 'src': 'blob:https://dev.azure.com/abc', 'alt': '', 'name': '', 'guid': None}]
        replies = {G1: PNG, G2: b'<html>login</html>'}
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(ai, 'get', side_effect=lambda url, tok, org: replies[url.split('/')[-1].split('?')[0]]):
            m = ai.fetch_all(entries, Path(d), 'WI1', 'TOKEN', 'valetax', 'Valetax')
            self.assertEqual([x['status'] for x in m], ['saved', 'unavailable', 'unavailable'])
            self.assertTrue(Path(d, 'WI1_Designlinks_1.png').read_bytes().startswith(b'\x89PNG'))
            self.assertEqual(m[0]['size'], '640x480')
            self.assertIn('не является изображением', m[1]['reason'])
            self.assertIn('blob', m[2]['reason'])
            self.assertNotIn('TOKEN', repr(m))


if __name__ == '__main__':
    unittest.main()
