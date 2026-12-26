# -*- coding: utf-8 -*-

##########################################################################
# OpenLP - Open Source Lyrics Projection                                 #
# ---------------------------------------------------------------------- #
# Copyright (c) 2008 OpenLP Developers                                   #
# ---------------------------------------------------------------------- #
# This program is free software: you can redistribute it and/or modify   #
# it under the terms of the GNU General Public License as published by   #
# the Free Software Foundation, either version 3 of the License, or      #
# (at your option) any later version.                                    #
#                                                                        #
# This program is distributed in the hope that it will be useful,        #
# but WITHOUT ANY WARRANTY; without even the implied warranty of         #
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          #
# GNU General Public License for more details.                           #
#                                                                        #
# You should have received a copy of the GNU General Public License      #
# along with this program.  If not, see <https://www.gnu.org/licenses/>. #
##########################################################################
"""
The stages in OpenLP's ``stages`` folder. OpenLP shows each of its folders at ``http://<address>:4316/stage/<folder>/``.

A stage of this plugin has a ``design.json``, and the page that is made from it: ``stage.html``, ``stage.js`` and
``stage.css``. As each has its own copy, they keep working without the plugin. The user's own code is in ``custom.css``
and ``custom.js``, which are never replaced. A folder without a design was made by hand, and its files are only changed
in the code editor.
"""
import json
import logging
import os
import re
import shutil
import tempfile
import unicodedata
import zipfile
from html import escape
from pathlib import Path

from openlp.core.common.applocation import AppLocation

from .common import webview as common_web
from .common.design import IMAGE_NAME, clean_design, used_images

log = logging.getLogger(__name__)

WEB = Path(__file__).resolve().parent / 'web'
# What draws a stage, as the canvas and the themes also have it
MADE_FROM = common_web.WEB
DESIGN, PAGE, IMAGES = 'design.json', 'stage.html', 'images'
# In each of the files that are made
MADE_NOTE = 'Made by Stage Designer, and replaced when the stage is saved.'
CUSTOM_FILES = ('custom.css', 'custom.js')
# What is made from the design, again with each save
MADE_FILES = (PAGE, 'stage.css', 'stage.js')
# The design of a stage that was converted to code, which its page loads
CONVERTED_DESIGN = 'design.js'
# The state of the timer and the message, which is not a stage
CONTROL = '_stage-designer'
CODE_SUFFIXES = ('.html', '.htm', '.css', '.js', '.json', '.txt', '.svg')
MAX_CODE_SIZE = 2 * 1024 * 1024
MAX_IMPORT_SIZE = 100 * 1024 * 1024
MAX_IMPORT_FILES = 200
IMAGE_SUFFIXES = ('.png', '.jpg', '.jpeg', '.gif', '.webp')


class StageError(Exception):
    """Something that cannot be done, with what to tell the user."""


class Stage:
    """
    A folder with a stage.
    """
    def __init__(self, folder):
        """
        :param folder: The folder of the stage.
        """
        self.folder = folder
        self.slug = folder.name
        self.is_designed = (folder / DESIGN).is_file()
        self.name = self.slug
        if self.is_designed:
            try:
                self.name = self.read_design()['name'] or self.slug
            except StageError:
                log.warning('The design of the stage %s cannot be read', self.slug)

    @property
    def page(self):
        """
        The page that screens open.
        """
        return self.folder / PAGE

    def read_design(self):
        """
        :raises StageError: When it is damaged, or of a later version.
        """
        try:
            return clean_design(json.loads((self.folder / DESIGN).read_text(encoding='utf-8')))
        except (OSError, ValueError, RecursionError) as error:
            raise StageError(str(error)) from error

    def code_files(self):
        """
        The names of the files for the code editor, the page first. Of a designed stage, the user's own come first.
        """
        if self.is_designed:
            return [name for name in (*CUSTOM_FILES, DESIGN, *MADE_FILES) if (self.folder / name).is_file()]
        files = []
        for path in sorted(self.folder.rglob('*')):
            relative = path.relative_to(self.folder)
            if any(part.startswith('.') for part in relative.parts) or 'node_modules' in relative.parts:
                continue
            if path.is_file() and path.suffix.lower() in CODE_SUFFIXES and path.stat().st_size <= MAX_CODE_SIZE:
                files.append(relative.as_posix())
        return sorted(files, key=lambda name: (name != PAGE, name.count('/'), name.lower()))


def to_slug(name):
    """
    The name as it can be in an address: small letters without accents, digits and hyphens.
    """
    text = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode('ascii').lower()
    return re.sub(r'[^a-z0-9]+', '-', text).strip('-')[:40].strip('-')


def write_file(path, content):
    """
    Write a file in one go, so that a screen that asks for it never gets a half one.

    :param content: Text or bytes.
    """
    data = content.encode('utf-8') if isinstance(content, str) else content
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix='.' + path.name)
    try:
        with os.fdopen(handle, 'wb') as file:
            file.write(data)
        # mkstemp makes files that only the user can read
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


def for_script(value):
    """
    A value as JavaScript inside a page, from which no text can get out.
    """
    text = json.dumps(value)
    for character in '<>&\u2028\u2029':
        text = text.replace(character, f'\\u{ord(character):04x}')
    return text


def write_page(folder, design):
    """
    Make the page of a design. The design itself is written last, as the page is what the screens show.
    """
    folder.mkdir(parents=True, exist_ok=True)
    for name in ('stage.js', 'stage.css'):
        write_file(folder / name, (MADE_FROM / name).read_bytes())
    for name in CUSTOM_FILES:
        if not (folder / name).exists():
            write_file(folder / name, '')
    values = {'title': escape(design['name'] or folder.name), 'design': for_script(design),
              'name': for_script(folder.name)}
    page = re.sub(r'\{\{(\w+)\}\}', lambda match: values[match.group(1)],
                  (WEB / PAGE).read_text(encoding='utf-8'))
    write_file(folder / PAGE, page)
    write_file(folder / DESIGN, json.dumps(design, indent=1, ensure_ascii=False))


def add_image(folder, source):
    """
    Copy a picture to a stage.

    :param Path folder: The folder of the stage.
    :param Path source: The picture.
    :return: Its name there.
    """
    suffix = source.suffix.lower()
    if suffix not in IMAGE_SUFFIXES:
        raise StageError(f'{source.name}: {", ".join(IMAGE_SUFFIXES)}')
    images = folder / IMAGES
    images.mkdir(parents=True, exist_ok=True)
    base = to_slug(source.stem) or 'image'
    name, number = base + suffix, 1
    while (images / name).exists():
        number += 1
        name = f'{base}-{number}{suffix}'
    shutil.copyfile(source, images / name)
    return name


class StageStore:
    """
    The folder with the stages.
    """
    def __init__(self, folder=None):
        """
        :param folder: Another folder than that of OpenLP, for tests.
        """
        self._folder = folder

    @property
    def folder(self):
        """
        The folder with the stages.
        """
        # Each time, as the data folder can be moved
        return self._folder or AppLocation.get_section_data_path('stages')

    def get_stages(self):
        """
        The stages, by name, those made by hand last.
        """
        if not self.folder.is_dir():
            return []
        stages = [Stage(folder) for folder in self.folder.iterdir()
                  if folder.is_dir() and folder.name[0] not in '._' and
                  ((folder / PAGE).is_file() or (folder / DESIGN).is_file())]
        return sorted(stages, key=lambda stage: (not stage.is_designed, stage.name.lower()))

    def get(self, slug):
        """
        The stage in a folder.
        """
        return Stage(self.folder / slug)

    def free_slug(self, name):
        """
        The folder for a new stage. It keeps that when the stage gets another name, so its address stays the same.
        """
        base = to_slug(name) or 'stage'
        slug, number = base, 1
        while (self.folder / slug).exists():
            number += 1
            slug = f'{base}-{number}'
        return slug

    def create(self, name, design, files_from=None):
        """
        :param Path files_from: A stage to copy the pictures and the user's code from.
        """
        slug = self.free_slug(name)
        design = clean_design(dict(design, name=name))
        self.folder.mkdir(parents=True, exist_ok=True)
        # Made next to it and then renamed, so there is never half a stage
        with tempfile.TemporaryDirectory(dir=self.folder, prefix='.new-') as temporary:
            folder = Path(temporary) / slug
            folder.mkdir()
            if files_from:
                self._copy_files(files_from, folder, design)
            write_page(folder, design)
            os.replace(folder, self.folder / slug)
        return self.get(slug)

    @staticmethod
    def _copy_files(source, target, design):
        """
        Copy the user's code and the pictures that a design uses.
        """
        for name in CUSTOM_FILES:
            if (source / name).is_file():
                shutil.copyfile(source / name, target / name)
        for name in used_images(design):
            if (source / IMAGES / name).is_file():
                (target / IMAGES).mkdir(exist_ok=True)
                shutil.copyfile(source / IMAGES / name, target / IMAGES / name)

    def save(self, slug, design, images_from=None):
        """
        :param Path images_from: The folder with the pictures that were added in the editor.
        """
        folder = self.folder / slug
        design = clean_design(design)
        (folder / IMAGES).mkdir(parents=True, exist_ok=True)
        used = used_images(design)
        for name in used:
            if images_from and (images_from / IMAGES / name).is_file() and not (folder / IMAGES / name).exists():
                write_file(folder / IMAGES / name, (images_from / IMAGES / name).read_bytes())
        write_page(folder, design)
        for path in (folder / IMAGES).iterdir():
            if path.name not in used and IMAGE_NAME.fullmatch(path.name):
                path.unlink()
        return self.get(slug)

    def refresh_pages(self):
        """
        Give the stages the page of this version of the plugin, after an update. Those that are the same are left alone.
        """
        script = (MADE_FROM / 'stage.js').read_bytes()
        style = (MADE_FROM / 'stage.css').read_bytes()
        for stage in self.get_stages():
            if not stage.is_designed:
                continue
            try:
                if (stage.folder / 'stage.js').read_bytes() != script or \
                        (stage.folder / 'stage.css').read_bytes() != style:
                    write_page(stage.folder, stage.read_design())
            except (OSError, StageError):
                log.exception('Could not refresh the stage %s', stage.slug)

    def duplicate(self, stage, name):
        """
        :return: The copy. Of one made by hand, all files are copied.
        """
        if stage.is_designed:
            return self.create(name, stage.read_design(), files_from=stage.folder)
        slug = self.free_slug(name)
        shutil.copytree(stage.folder, self.folder / slug, ignore=shutil.ignore_patterns('.git'))
        return self.get(slug)

    def convert(self, stage, name):
        """
        Make a copy that is made by hand from then on: all its files are the user's, and the canvas cannot open it.
        """
        design = stage.read_design()
        slug = self.free_slug(name)
        with tempfile.TemporaryDirectory(dir=self.folder, prefix='.new-') as temporary:
            folder = Path(temporary) / slug
            folder.mkdir()
            self._copy_files(stage.folder, folder, design)
            write_page(folder, design)
            (folder / DESIGN).unlink()
            for file_name in MADE_FILES:
                text = (folder / file_name).read_text(encoding='utf-8')
                text = text.replace(MADE_NOTE, 'Made by Stage Designer. This copy is yours to change.')
                if file_name == PAGE:
                    script = f'<script src="{CONVERTED_DESIGN}"></script>\n<script>StageDesigner.run(design, '
                    text = text.replace(f'<script>StageDesigner.run({for_script(design)}, ', script)
                write_file(folder / file_name, text)
            write_file(folder / CONVERTED_DESIGN,
                       '// What the stage looks like. stage.js draws the blocks from this.\n'
                       f'var design = {json.dumps(design, indent=4, ensure_ascii=False)};\n')
            os.replace(folder, self.folder / slug)
        return self.get(slug)

    def delete(self, stage):
        """
        Only for those of this plugin.
        """
        if not stage.is_designed or stage.folder.parent != self.folder:
            raise StageError(stage.slug)
        shutil.rmtree(stage.folder)

    # ---- To and from a file ------------------------------------------------------------------------------------------

    @staticmethod
    def export(stage, path):
        """
        Write a file with the design, its pictures and the user's own code.
        """
        design = stage.read_design()
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(DESIGN, json.dumps(design, indent=1, ensure_ascii=False))
            for name in sorted(used_images(design)):
                if (stage.folder / IMAGES / name).is_file():
                    archive.write(stage.folder / IMAGES / name, f'{IMAGES}/{name}')
            for name in CUSTOM_FILES:
                if (stage.folder / name).is_file() and (stage.folder / name).stat().st_size:
                    archive.write(stage.folder / name, name)

    @staticmethod
    def has_code(path):
        """
        Whether a file has JavaScript of the one who made it, which the user has to agree with.
        """
        try:
            with zipfile.ZipFile(path) as archive:
                return any(name in archive.namelist() and archive.getinfo(name).file_size for name in CUSTOM_FILES)
        except (OSError, zipfile.BadZipFile) as error:
            raise StageError(str(error)) from error

    def import_file(self, path, with_code=False):
        """
        Make a stage of an exported file. Only its design and pictures are taken, and its code if the user agreed.
        """
        try:
            with zipfile.ZipFile(path) as archive, tempfile.TemporaryDirectory() as temporary:
                files = {info.filename: info for info in archive.infolist()}
                if DESIGN not in files or len(files) > MAX_IMPORT_FILES or \
                        sum(info.file_size for info in files.values()) > MAX_IMPORT_SIZE:
                    raise StageError(Path(path).name)
                design = clean_design(json.loads(self._read(archive, files[DESIGN]).decode('utf-8')))
                folder = Path(temporary)
                (folder / IMAGES).mkdir()
                for name in used_images(design):
                    if f'{IMAGES}/{name}' in files:
                        (folder / IMAGES / name).write_bytes(self._read(archive, files[f'{IMAGES}/{name}']))
                for name in CUSTOM_FILES if with_code else ():
                    if name in files:
                        (folder / name).write_bytes(self._read(archive, files[name]))
                return self.create(design['name'] or Path(path).stem, design, files_from=folder)
        except (OSError, ValueError, RuntimeError, NotImplementedError, RecursionError, zipfile.BadZipFile) as error:
            raise StageError(str(error)) from error

    @staticmethod
    def _read(archive, info):
        """
        A file from an archive, unless it is too large.
        """
        # The sizes in the file can be wrong
        with archive.open(info) as file:
            content = file.read(MAX_IMPORT_SIZE + 1)
        if len(content) > MAX_IMPORT_SIZE:
            raise StageError(info.filename)
        return content
