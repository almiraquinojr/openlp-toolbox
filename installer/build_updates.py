"""
Builds what the Toolbox Updates plugin gets its updates from: dist/plugins.json, and dist/<name>.zip for each plugin.

An output folder other than dist can be given as argument. The environment variable BUILD_DATE is the release's tag.
"""
import hashlib
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

from bundle import copy_plugin
from release_info import PLUGIN_FILES, read_version

REPO = Path(__file__).resolve().parents[1]
TITLES = {
    'songselect': 'SongSelect in Your Browser',
    'interactiveeditor': 'Interactive Editor',
    'songsync': 'SongSync',
    'wpsoffice': 'WPS Office',
    'serviceautomation': 'Service Automation',
    'tweaks': 'Tweaks',
    'stagedesigner': 'Stage Designer',
    'themedesigner': 'Theme Designer',
    'toolboxupdates': 'Toolbox Updates',
}
# What Toolbox Updates says about a plugin that is not installed, as the installers do
DESCRIPTIONS = {
    'songselect': 'Import songs from CCLI SongSelect',
    'interactiveeditor': 'Edit songs and custom slides next to how they look',
    'songsync': 'Keep songs the same on several computers',
    'wpsoffice': 'Show presentations with WPS Office',
    'serviceautomation': 'Start items at a time or after another one, switch OBS scenes, and a countdown',
    'tweaks': 'Small corrections of OpenLP, to choose from',
    'stagedesigner': 'Make stage views for the band, the speaker or a stream',
    'themedesigner': 'Make themes on a canvas, as they will be on the screen',
    'toolboxupdates': 'Offers updates of these plugins, and new ones',
}
# The plugins that are only offered on some systems, by the names of Python's sys.platform
PLATFORMS = {'wpsoffice': ['win32']}
# The files that plugins have
SUFFIXES = '.py', '.html', '.css', '.js'
# The OpenLP versions the plugins are for: from the first one, up to but not including the second
OPENLP_VERSIONS = '3.1.7', '3.2'


def build(release, out):
    """
    :param str release: The release's tag, which the zips are downloaded from.
    :param Path out: The folder to write to.
    """
    out.mkdir(parents=True, exist_ok=True)
    plugins = {}
    for plugin_file in PLUGIN_FILES:
        source = (REPO / plugin_file).parent
        archive_file = out / f'{source.name}.zip'
        with tempfile.TemporaryDirectory() as folder, \
                zipfile.ZipFile(archive_file, 'w', zipfile.ZIP_DEFLATED) as archive:
            copy_plugin(source, Path(folder) / source.name)
            for path in sorted(Path(folder).rglob('*')):
                # (The designers also have web pages)
                if path.suffix in SUFFIXES:
                    archive.write(path, path.relative_to(folder).as_posix())
        plugins[source.name] = {
            'title': TITLES[source.name],
            'description': DESCRIPTIONS[source.name],
            'version': read_version((REPO / plugin_file).read_text(encoding='utf-8'), plugin_file),
            'sha256': hashlib.sha256(archive_file.read_bytes()).hexdigest(),
            'openlp_from': OPENLP_VERSIONS[0],
            'openlp_before': OPENLP_VERSIONS[1],
        }
        if source.name in PLATFORMS:
            plugins[source.name]['platforms'] = PLATFORMS[source.name]
    (out / 'plugins.json').write_text(json.dumps({'release': release, 'plugins': plugins}, indent=2) + '\n',
                                      encoding='utf-8')


if __name__ == '__main__':
    build(os.environ['BUILD_DATE'], Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / 'dist')
