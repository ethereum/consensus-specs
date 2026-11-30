import contextlib
from pathlib import Path
import subprocess
import tempfile
import unittest

from fix_trailing_whitespace import get_files


class FileNameTests(unittest.TestCase):
    def test_git_paths_are_not_quoted_or_split(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.chdir(directory):
            subprocess.run(['git', 'init', '-q'], check=True)
            names = ['tracked.md', 'with space.md', 'line\nbreak.md', 'quote".md', '文档.md', ' leading.md']
            for name in names:
                Path(name).write_text('text  \n', encoding='utf-8')
            subprocess.run(['git', 'add', '--', names[0]], check=True)
            self.assertEqual(set(get_files()), set(names))


if __name__ == '__main__':
    unittest.main()
