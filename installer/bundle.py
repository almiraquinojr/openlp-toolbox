"""
Copies a plugin as it is shipped: with the code the plugins share, which is in common/common, in its lib/common.

    python installer/bundle.py <plugin's folder> <new folder>
"""
import shutil
import sys
from pathlib import Path

COMMON = Path(__file__).resolve().parents[1] / 'common' / 'common'


def copy_plugin(source, target):
    """
    :param Path source: The folder of the plugin in the repository, such as stage-designer/stagedesigner.
    :param Path target: The folder to make.
    """
    ignore = shutil.ignore_patterns('__pycache__', '*.pyc')
    shutil.copytree(source, target, ignore=ignore)
    if (target / 'lib' / 'common').is_dir():
        # In the repository there is only a file that refers to it
        shutil.copytree(COMMON, target / 'lib' / 'common', ignore=ignore, dirs_exist_ok=True)


if __name__ == '__main__':
    copy_plugin(Path(sys.argv[1]), Path(sys.argv[2]))
