# OpenLP Toolbox

Community plugins for OpenLP 3.1.7 or a later 3.1.x, not made by the OpenLP team. They install next to an official OpenLP
build: nothing in OpenLP is modified or rebuilt. This project was called *OpenLP Plugins* before.

Each plugin has a manual with pictures. Choose one to learn how to use it:

| Plugin | What it does | Where you find it |
|--------|--------------|-------------------|
| [SongSelect in Your Browser](songselect/README.md) | Imports songs from CCLI SongSelect through your normal browser, as signing in no longer works in OpenLP 3.1.x's own window. | *File > Import > CCLI SongSelect* |
| [Interactive Editor](interactive-editor/README.md) | Edits songs and custom slides with all text at once, next to the slides it makes. | The switch in the editor of a song |
| [SongSync](songsync/README.md) | Keeps the song libraries of several computers in step, through a [server](songsync/server/README.md). | *Tools > Sync Songs* |
| [WPS Office](wps-office/README.md) | Shows presentations with WPS Office, on computers without PowerPoint. For Windows; [Linux](wps-office/README.md#linux) is new, and installed by hand. | *Presentations* in the library |
| [Service Automation](service-automation/README.md) | Has the service do things by itself: start items, switch scenes in OBS, count down. | The *Automation* button above the service |
| [Tweaks](tweaks/README.md) | Small corrections of OpenLP, to choose from. | *Settings > Configure OpenLP > Tweaks* |
| [Stage Designer](stage-designer/README.md) | Makes stage views on a canvas, for the band, the speaker or a stream in OBS, without code. | *Tools > Stage Designer* |
| [Theme Designer](theme-designer/README.md) | Makes and edits themes on a canvas that shows them as they will be on the screen. | The buttons of *Themes* |
| [Toolbox Updates](toolbox-updates/README.md) | Offers updates of these plugins, and new ones. Comes with any of them. | *Tools > Check for Toolbox Updates* |

**On this page:** [Features](#features) · [Install](#install) · [Find your way](#find-your-way) ·
[Turn a plugin on or off](#turn-a-plugin-on-or-off) · [Development](#development)

## Features

### [SongSelect in Your Browser](songselect/README.md)

<img src="songselect/docs/import.png" alt="Importing songs that were downloaded from SongSelect" width="560">

- Import several songs at once, as text or ChordPro, and see which ones you have already.
- [Find the CCLI numbers](songselect/README.md#find-missing-ccli-numbers), copyrights and authors your songs do not have yet.

### [Interactive Editor](interactive-editor/README.md)

<img src="interactive-editor/docs/interactive.png" alt="The song editor in interactive mode" width="720">

- See all slides of a song while you type, and split them with a key or by the
  [number of lines](interactive-editor/README.md#lines-per-slide).
- Give single slides an image, a video or a colour as their
  [background](interactive-editor/README.md#backgrounds-of-single-slides).
- Save more than one [verse order](interactive-editor/README.md#verse-order-templates) for a song, and choose one in the
  service.
- Edit [custom slides](interactive-editor/README.md#custom-slides) in the same way.

### [SongSync](songsync/README.md)

<img src="songsync/docs/review.png" alt="Reviewing the changes before they are sent" width="720">

- Sync songs in both directions, and [review your changes](songsync/README.md#sync-step-by-step) before they are sent.
- Compare both versions when a song was changed on two computers.
- [Bring back](songsync/README.md#restore-deleted-songs) deleted songs.
- Runs with a [server of your own](songsync/server/README.md), which shows [all changes](songsync/README.md#the-pages-of-the-server).

### [WPS Office](wps-office/README.md)

- Show PowerPoint and OpenDocument presentations, with their slides, notes and animations.
- Keep your own files open in WPS at the same time.

### [Service Automation](service-automation/README.md)

<img src="service-automation/docs/dialog.png" alt="What an item does by itself" width="620">

- Start items at a [time of the day](service-automation/README.md#at-a-time-of-the-day), or
  [when another one ends](service-automation/README.md#when-an-item-ends), such as a welcome image after a video.
- Switch scenes, record and stream [in OBS](service-automation/README.md#when-an-item-goes-live), show alerts and call web
  addresses, with waits in between and templates.
- Show a [countdown](service-automation/README.md#a-countdown).
- Order the service in [sections](service-automation/README.md#sections) with a name and a colour.

### [Tweaks](tweaks/README.md)

- No black screen when a background video or a video from the library loops, or between songs with the same video.
- Background videos come back after a hidden screen.
- Songs and custom slides that you edit change in the service at once, also when they are live.

### [Stage Designer](stage-designer/README.md)

<img src="stage-designer/docs/editor.png" alt="A lower third on the canvas" width="720">

- Drag words, chords, clocks, timers and more where you want them, or start from a layout.
- Open a stage on any device with an address or a QR code, or in OBS with a transparent background.
- Send a [message and run a timer](stage-designer/README.md#message-and-timer) during the service.
- Write [HTML, CSS and JavaScript](stage-designer/README.md#code), if you want to.

### [Theme Designer](theme-designer/README.md)

<img src="theme-designer/docs/areas.png" alt="A theme with areas for the Bible reference and a clock" width="720">

- Move and resize the texts of a theme, and see whether they fit.
- Add [areas of your own](theme-designer/README.md#areas-of-your-own): the Bible reference, the authors, a logo or a clock.

### [Toolbox Updates](toolbox-updates/README.md)

- Offers new versions once a day, and installs them when you close OpenLP.
- Adds plugins that you do not have yet, without the installer.

## Install

OpenLP **3.1.7 or a later 3.1.x** is needed, with the Songs plugin enabled (for Interactive Editor, Songs or Custom Slides).

**Windows:** close OpenLP, download and run [OpenLP-Toolbox-Setup.exe](https://github.com/almiraquinojr/openlp-toolbox/releases/latest/download/OpenLP-Toolbox-Setup.exe)
and tick the plugins you want. It needs no administrator rights. Windows may show *Windows protected your PC*, because the installer
is not code-signed: choose *More info* > *Run anyway*.

OpenLP then [offers updates](toolbox-updates/README.md) of the plugins, and new plugins, by itself. To add a plugin later, choose
*Tools > Check for Toolbox Updates...* in OpenLP. You can also run the installer again to change your choice: the installed plugins are ticked, and
unticking one removes it. A plugin that is already newer than the one in the installer is kept. Songs and settings are always kept. If you used the separate SongSync or Interactive Song Editor
installers before, this one takes over from them.

Before changing anything, the installer backs up the song databases to
`%APPDATA%\openlp\songsync-backups\<date-time>\` and keeps the newest 5 backups. It finds a data folder moved in
*Settings > Advanced*, but not that of a portable OpenLP: give that with `/DATADIR="<folder>"`. To restore a backup,
close OpenLP and copy its `songsync` and `songs` folders back over the ones in the data folder.

For unattended installs, add `/VERYSILENT /COMPONENTS="songselect,interactiveeditor,songsync,wpsoffice,serviceautomation,tweaks,stagedesigner,themedesigner"` with the plugins to
have; without `/COMPONENTS` the plugins already installed are updated.

**macOS and Linux:** close OpenLP, and run this in a terminal. It downloads the installer to the folder the terminal is
in, and replaces an earlier download there:

```sh
curl -fLO https://github.com/almiraquinojr/openlp-toolbox/releases/latest/download/OpenLP-Toolbox.tar.gz
rm -rf OpenLP-Toolbox
tar -xzf OpenLP-Toolbox.tar.gz
bash OpenLP-Toolbox/install.sh
```

It asks which plugins you want, and does the same as the Windows installer: run it again to change your choice. Do not use `sudo`. `install.sh --uninstall` removes the plugins, `--show` shows the folders it
uses, and `--help` lists the other options, such as `--data-dir` for a portable OpenLP. For unattended installs, use
`--unattended`, or `--plugins songselect,interactiveeditor,songsync,serviceautomation,tweaks,stagedesigner,themedesigner` with the plugins to have.

The backups are in `~/Library/Application Support/openlp/songsync-backups/` on macOS and
`~/.local/share/openlp/songsync-backups/` on Linux. OpenLP's Flatpak is found when it is the only OpenLP; otherwise add
`--flatpak`. The OpenLP that Debian or Ubuntu comes with can be older than the 3.1.7 the plugins need.

**By hand:** close OpenLP, download the plugin's zip from the
[latest release](https://github.com/almiraquinojr/openlp-toolbox/releases/latest), such as `songselect.zip`, and unpack its
folder into OpenLP's community plugins folder:

| OS      | Folder                                                       |
|---------|--------------------------------------------------------------|
| Windows | `%APPDATA%\openlp\data\contrib\plugins\`                     |
| macOS   | `~/Library/Application Support/openlp/Data/contrib/plugins/` |
| Linux   | `~/.local/share/openlp/contrib/plugins/`                     |
| Flatpak | `~/.var/app/<OpenLP's ID>/data/openlp/contrib/plugins/`      |

This is always the OS data folder, even when the data location was moved in *Settings > Advanced* or OpenLP runs in
portable mode.

## Find your way

This is where the plugins are in OpenLP. You only have those that you installed.

![OpenLP with the places of the plugins](docs/where-to-find.png)

| | Where | Plugin |
|---|---|---|
| 1 | *File > Import* has *CCLI SongSelect* | [SongSelect in Your Browser](songselect/README.md#import-songs) |
| 2 | The *Tools* menu | See below |
| 3 | *Settings > Configure OpenLP* has *SongSync* and *Tweaks* | [SongSync](songsync/README.md#settings), [Tweaks](tweaks/README.md#use) |
| 4 | Edit a song, and choose *Interactive* in its editor. For custom slides too | [Interactive Editor](interactive-editor/README.md#songs) |
| 5 | The sync button of the songs | [SongSync](songsync/README.md#sync-step-by-step) |
| 6 | The *Automation* button | [Service Automation](service-automation/README.md#where-to-find-it) |
| 7 | Right-click an item in the service | [Service Automation](service-automation/README.md#where-to-find-it), and [Verse Order](interactive-editor/README.md#choose-one-in-the-service) of the Interactive Editor |
| 8 | Make or edit a theme, and choose *Canvas* | [Theme Designer](theme-designer/README.md#where-to-find-it) |

**The *Tools* menu:**

![The Tools menu with the items of the plugins](docs/tools-menu.png)

| | Menu item | What it does | Plugin |
|---|---|---|---|
| 1 | *Songs > Find Missing CCLI Numbers...* | Looks up the numbers your songs do not have yet. | [SongSelect in Your Browser](songselect/README.md#find-missing-ccli-numbers) |
| 2 | *Sync Songs* | Syncs the songs with the server. | [SongSync](songsync/README.md#sync-step-by-step) |
| 3 | *Restore Deleted Songs...* | Brings back songs that were deleted on any computer. | [SongSync](songsync/README.md#restore-deleted-songs) |
| 4 | *Stage Designer...* | Makes and edits stage views. | [Stage Designer](stage-designer/README.md#the-list-of-stages) |
| 5 | *Stage Control...* | Sends a message to the stage, and runs the timer. | [Stage Designer](stage-designer/README.md#message-and-timer) |
| 6 | *Check for Toolbox Updates...* | Updates the plugins, and adds new ones. | [Toolbox Updates](toolbox-updates/README.md#use) |

## Turn a plugin on or off

A plugin is on after you install it. To turn it off without removing it:

1. Choose *Settings > Manage Plugins*.

   ![Manage Plugins in the Settings menu](docs/settings-menu.png)

2. Choose the plugin (1), and untick *Active* (2). What it does is described below that.

   ![The window with all plugins](docs/manage-plugins.png)

## Development

The plugins share one Python environment and one OpenLP source checkout, in `.openlp` (or the folder named by
`OPENLP_SRC`):

```powershell
git clone --depth 1 --branch 3.1.7 https://gitlab.com/openlp/openlp.git .openlp
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
```

Each plugin has its own tests, run from its folder:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
foreach ($plugin in 'songselect', 'interactive-editor', 'songsync', 'wps-office', 'service-automation', 'tweaks', 'stage-designer', 'theme-designer', 'toolbox-updates') { Push-Location $plugin; ..\.venv\Scripts\python -m pytest; Pop-Location }
$env:QT_QPA_PLATFORM=$null
.venv\Scripts\flake8
```

With OpenLP closed:

- `.venv\Scripts\python tests\openlp_session.py` starts a real OpenLP with the first three plugins, in a temporary folder, and
  imports a song. `interactive-editor\tests\openlp_session.py` does the same for editing one, and custom slides.
  `interactive-editor\tests\verse_order_session.py` chooses verse order templates in a service, together with Service
  Automation and Tweaks.
- `.venv\Scripts\python wps-office\tests\openlp_session.py <presentation>` does so for showing a presentation with WPS
  Office, which must be installed and closed. The show is on the screen for some seconds.
- `.venv\Scripts\python service-automation\tests\openlp_session.py <video> <OpenLP.exe>` plays a service that goes on by itself in an
  installed OpenLP on Windows, with a video of 3 to 4 seconds.
  `service-automation\tests\sections_session.py <OpenLP.exe>` uses the sections of a service there.
- `.venv\Scripts\python tweaks\tests\openlp_session.py <video> <OpenLP.exe>` plays a short video in an installed OpenLP on
  Windows, as a theme's background and from the Media library, and looks at the screen for black in between.
  `tweaks\tests\service_session.py` edits songs and custom slides that are in the service, in an OpenLP from source.
- `.venv\Scripts\python stage-designer\tests\openlp_session.py <OpenLP.exe>` makes stages in an installed OpenLP on Windows, and
  looks at them as a screen on the network does.
- `.venv\Scripts\python theme-designer\tests\openlp_session.py <OpenLP.exe>` makes themes in an installed OpenLP on Windows, and
  compares the canvas with what OpenLP shows.
- `.venv\Scripts\python toolbox-updates\tests\openlp_session.py` delivers an update and a new plugin to OpenLP from a server on this computer.
  With the path of an installed `OpenLP.exe`, it uses that one.
- `pwsh installer\installer-test.ps1` checks the Windows installer in a temporary folder.
- `bash installer/install-test.sh` does so for the macOS and Linux installer. It needs one of those, or WSL.
  GitHub only runs it on Linux: after changing `install.sh`, run it on a Mac too.
- `.venv\Scripts\python installer\release_info_test.py` checks when a release is made.

To build the Windows installer, install [Inno Setup 6](https://jrsoftware.org/isinfo.php)
(`winget install JRSoftware.InnoSetup`) and run `ISCC installer\openlp-toolbox.iss`, which writes it to `dist\`.
`bash installer/build-tar.sh` builds the archive for macOS and Linux there.

### Shared code

What several plugins use is in `common/common`: the windows, fields, blocks and canvas of the designers, the switch between OpenLP's editors
and those of plugins, and the list of what is in
OpenLP's libraries, and the verse order templates that SongSync sends. In the repository, `lib/common` of a plugin only refers to it. The installers and
`installer/build_updates.py` put a copy there, so that each plugin works, and is updated, without the others. To use a
plugin from the repository in OpenLP, copy it with `python installer/bundle.py stage-designer/stagedesigner <new folder>`.

To share code with another plugin, give it the same `lib/common/__init__.py`, and add it to the `[Files]` of
`installer/openlp-toolbox.iss` and to `installer/install-test.sh`. `common/tests` has what the tests share.

### Adding a plugin

Besides the installers, add it to `PLUGIN_FILES` in `installer/release_info.py`, and to `TITLES` and `DESCRIPTIONS` in
`installer/build_updates.py`, with `PLATFORMS` if it is not for every system. Toolbox Updates then offers it to everyone
with the next release.

### Releasing

Changes are collected on the `develop` branch and released together:

1. Pull requests go into `develop`, where they are squashed. Nothing is published. Work that is not ready for users stays
   on a branch of its own, as all of `develop` goes out with the next release.
2. Raise `__version__` (`<name>plugin.py`) of each plugin that changed since the last release, once per release. After a
   change of `common/common`, that is each plugin that has a `lib/common`.
3. To release, open a pull request from `develop` into `main` and merge it with a merge commit:

   ```powershell
   gh pr create --base main --head develop --title "Release" --body "The changes since the last release."
   ```

When a version was raised, GitHub then tests the plugins, tests and builds the installers
(`.github/workflows/installer.yml`) and publishes them, and Toolbox Updates offers the new versions and plugins. `main` only takes pull
requests from `develop`, also for urgent corrections.

The installers have no version, only the date they were built. It is also the release's tag: `2026.12.23`, and
`2026.12.23.1` for a second release on that day. To release a change of the installers alone, run the *Installers*
workflow by hand on `main` with *release* ticked:

```powershell
gh workflow run installer.yml --ref main -f release=true
```

The history of the two older plugins, from when they had their own repositories, is part of this one.
