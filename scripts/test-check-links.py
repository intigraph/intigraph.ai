"""Offline regression tests for the public page link checker."""
import io
import runpy
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

SCRIPT = Path(__file__).with_name('check-links.py')
PAGE = SCRIPT.parent.parent / 'index.html'
PROFILE = 'https://www.linkedin.com/in/scbrown3'
GITHUB = 'https://github.com/scbrown'


class LinkChecks(unittest.TestCase):
    def test_about_links(self):
        about = PAGE.read_text().split('<section id="about">', 1)[1].split('</section>', 1)[0]
        parser = runpy.run_path(str(SCRIPT))['Targets']()
        parser.feed(about)
        self.assertTrue({
            PROFILE, GITHUB, 'https://github.com/intigraph',
            'https://orcid.org/0009-0009-1720-1785', 'mailto:steve@intigraph.ai',
        } <= parser.urls)

    def run_checker(self, statuses, *, raises=False, destination=None):
        def open_url(request, timeout):
            status = statuses[request.full_url]
            url = destination or request.full_url
            if isinstance(status, Exception):
                raise status
            if raises and status != 200:
                raise HTTPError(url, status, 'failure', {}, None)
            response = MagicMock(status=status)
            response.__enter__.return_value = response
            response.geturl.return_value = url
            return response

        page = ''.join(f'<a href="{url}">link</a>' for url in statuses)
        output = io.StringIO()
        with patch.object(Path, 'read_text', return_value=page), \
                patch('urllib.request.urlopen', open_url), redirect_stdout(output), \
                self.assertRaises(SystemExit) as exit_status:
            runpy.run_path(str(SCRIPT), run_name='__main__')
        return exit_status.exception.code, output.getvalue()

    def test_direct_profile_warning(self):
        for raises in (False, True):
            code, output = self.run_checker({PROFILE: 999, GITHUB: 200}, raises=raises)
            self.assertEqual(code, 0, output)
            self.assertIn(f'WARNING: {PROFILE}: HTTP 999', output)
            self.assertIn('0 failures', output)

    def test_other_failures_block(self):
        for url, status, destination in [
            (PROFILE, 404, None), (PROFILE, 429, None),
            (GITHUB, 999, None), (PROFILE + '/', 999, None),
            (PROFILE + '0', 999, None), (PROFILE + '?a=b', 999, None),
            ('https://www.linkedin.com.example.org/in/scbrown3', 999, None),
            (PROFILE, 999, PROFILE + '/'), (GITHUB, 999, PROFILE),
            (PROFILE, URLError('redirect loop'), None),
        ]:
            for raises in (False, True):
                with self.subTest(url=url, status=status, destination=destination, raises=raises):
                    code, output = self.run_checker({url: status}, raises=raises, destination=destination)
                    self.assertEqual(code, 1, output)
                    self.assertIn('1 failures', output)
                    self.assertNotIn('WARNING', output)

    def test_warning_cannot_hide_failure(self):
        code, output = self.run_checker({PROFILE: 999, GITHUB: 404}, raises=True)
        self.assertEqual(code, 1, output)
        self.assertIn('WARNING', output)
        self.assertIn(f'{GITHUB}: HTTP 404', output)
        self.assertIn('1 failures', output)


if __name__ == '__main__':
    unittest.main()
