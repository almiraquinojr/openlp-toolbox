"""
Checks release_info.py in a temporary git repository. Run it with: python installer/release_info_test.py
"""
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

import release_info


class ReleaseInfoTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        self.git('init', '--quiet')
        for path in release_info.PLUGIN_FILES:
            self.set_version(path, '0.9.0')
        self.commit()

    def git(self, *arguments):
        subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.org', '-c',
                        'commit.gpgsign=false', '-c', 'tag.gpgsign=false', *arguments], check=True, capture_output=True)

    def commit(self):
        self.git('add', '--all')
        self.git('commit', '--quiet', '--allow-empty', '--message', 'Change')

    def set_version(self, path, version):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(f"import logging\n\n__version__ = '{version}'\n", encoding='utf-8')

    def output(self):
        script = Path(release_info.__file__).resolve()
        lines = subprocess.run([sys.executable, script], check=True, capture_output=True, encoding='utf-8').stdout
        return dict(line.split('=') for line in lines.splitlines())

    def test_first_release(self):
        # GIVEN: A tag that is not one of these releases
        # Not one of these releases
        self.git('tag', 'v1.0.0')

        # WHEN: The release information is asked for
        today = datetime.now(timezone.utc).strftime('%Y.%m.%d')

        # THEN: Today is the build date, and a release is due
        self.assertEqual(self.output(), {'build_date': today, 'is_due': 'true'})

    def test_nothing_raised(self):
        # GIVEN: A commit after the last release, which raises no version
        self.git('tag', '2026.01.02')
        self.commit()

        # WHEN: The release information is asked for
        # THEN: No release is due
        self.assertEqual(self.output()['is_due'], 'false')

    def test_raised(self):
        # GIVEN: A plugin with a higher version than in the last release
        self.git('tag', '2026.01.02')
        self.set_version(release_info.PLUGIN_FILES[2], '0.10.0')

        # WHEN: The release information is asked for
        # THEN: A release is due, for that plugin
        self.assertEqual(self.output()['is_due'], 'true')
        self.assertEqual(release_info.raised_plugins('2026.01.02'), ['songsyncplugin 0.10.0'])

    def test_lowered(self):
        # GIVEN: A plugin with a lower version than in the last release
        self.git('tag', '2026.01.02')
        self.set_version(release_info.PLUGIN_FILES[2], '0.8.9')

        # WHEN: The release information is asked for
        # THEN: No release is due
        self.assertEqual(self.output()['is_due'], 'false')

    def test_compares_with_the_last_release(self):
        # GIVEN: A version that was raised between two releases, of which the last only sorts last as a number
        self.git('tag', '2026.01.02.2')
        self.set_version(release_info.PLUGIN_FILES[0], '1.0.0')
        self.commit()
        self.git('tag', '2026.01.02.10')

        # WHEN: The release information is asked for
        # THEN: No release is due, as it is compared with the last one
        self.assertEqual(self.output()['is_due'], 'false')

    def test_new_plugin(self):
        # GIVEN: A plugin that was not there at the last release
        Path(release_info.PLUGIN_FILES[3]).unlink()
        self.commit()
        self.git('tag', '2026.01.02')
        self.set_version(release_info.PLUGIN_FILES[3], '0.1.0')

        # WHEN: The raised plugins are asked for
        # THEN: The new plugin is one of them
        self.assertEqual(release_info.raised_plugins('2026.01.02'), ['wpsofficeplugin 0.1.0'])

    def test_version_that_cannot_be_read(self):
        # GIVEN: A version that is not made of numbers
        self.git('tag', '2026.01.02')
        self.set_version(release_info.PLUGIN_FILES[0], '1.0-beta')

        # WHEN: The raised plugins are asked for
        # THEN: It stops with an error, instead of making no release
        with self.assertRaises(SystemExit):
            release_info.raised_plugins('2026.01.02')

    def test_several_releases_on_a_day(self):
        # GIVEN: Two releases on one day, and one on the day before
        tags = ['2026.12.23', '2026.12.23.1', '2026.12.22']

        # WHEN: The next build date is asked for
        # THEN: A day with releases gets the next number, and a day without them none
        self.assertEqual(release_info.next_build_date('2026.12.23', tags), '2026.12.23.2')
        self.assertEqual(release_info.next_build_date('2026.12.24', tags), '2026.12.24')


if __name__ == '__main__':
    unittest.main()
