"""Exercise the automatic skill as an isolated Copilot upload package."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from package_copilot_skill import AUTOMATIC_SKILL, package_bytes


class AutoTranslationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        with ZipFile(io.BytesIO(package_bytes(skill_name=AUTOMATIC_SKILL))) as archive:
            archive.extractall(self.directory)
        self.original = self.directory / 'original.html'
        self.output = self.directory / 'email-fr-FR.html'
        self.translations = self.directory / 'translations.json'

    def run_script(self, command, *options, success=True):
        result = subprocess.run([sys.executable, '-S', 'scripts/translate_email.py', command,
                                 str(self.original), '--target', 'fr-FR', *options],
                                cwd=self.directory, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0 if success else 1, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def extract(self, *options):
        extracted = self.run_script('extract', *options)
        values = {block['id']: block['source'] for block in extracted['blocks']}
        return {'job': extracted['job'], 'translations': values}

    def complete(self, payload, *options, success=True):
        self.translations.write_text(json.dumps(payload), encoding='utf-8')
        return self.run_script('complete', *options, '--translations', str(self.translations),
                               '--output', str(self.output), success=success)

    def test_exported_email_preserves_source_and_translates_matching_outlook_copy(self):
        original = (ROOT / 'stress-tests/exported-original.html').read_bytes()
        with_crlf = b'\xef\xbb\xbf' + original.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')
        self.original.write_bytes(with_crlf)
        payload = self.extract()
        values = payload['translations']
        button, = [key for key, copy in values.items() if copy == 'Button']
        preheader = next(iter(values))
        self.assertTrue(values[preheader].startswith('Lorem ipsum'))
        values[button] = 'Voir & découvrir'
        first_line = values[preheader].encode('utf-8')
        values[preheader] = 'Découvrez la suite.'
        report = self.complete(payload)
        expected = (with_crlf.replace(b'lang="en-US"', b'lang="fr-FR"', 1)
                    .replace(b'>Button<', '>Voir &amp; découvrir<'.encode('utf-8'))
                    .replace(b'>' + first_line + b'\r\n', '>Découvrez la suite.\r\n'.encode('utf-8'), 1))
        self.assertTrue(report['html_lang_changed'])
        self.assertEqual(report['changed_blocks'], 2)
        self.assertEqual(self.output.read_bytes(), expected)
        self.assertEqual(self.original.read_bytes(), with_crlf)

    def test_existing_alt_text_and_language_override(self):
        original = (b'<html lang="en-GB"><head><title>Welcome</title></head><body>'
                    b'<p>Hello {{Name}}</p><img src="/photo.jpg" alt="Product image">'
                    b'<img src="/empty.jpg" alt=""><img src="/spacer.gif"></body></html>')
        self.original.write_bytes(original)
        payload = self.extract('--keep-html-lang')
        values = payload['translations']
        self.assertEqual(list(values.values()), ['Hello', 'Product image'])
        values.update(zip(values, ['Bonjour', 'Produit « A »']))
        report = self.complete(payload, '--keep-html-lang')
        expected = original.replace(b'Hello', b'Bonjour').replace(b'Product image', 'Produit « A »'.encode('utf-8'))
        self.assertFalse(report['html_lang_changed'])
        self.assertEqual(self.output.read_bytes(), expected)

    def test_missing_mapping_or_changed_source_creates_no_output(self):
        self.original.write_bytes(b'<html><body><p>Hello</p></body></html>')
        payload = self.extract()
        payload['translations'].clear()
        report = self.complete(payload, success=False)
        self.assertIn('Missing', report['error'])
        payload['translations']['B0001'] = 'Bonjour'
        self.original.write_bytes(self.original.read_bytes().replace(b'Hello', b'Goodbye'))
        report = self.complete(payload, success=False)
        self.assertIn('Translation job does not match', report['error'])
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
