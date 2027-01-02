# Toolbox Updates – community plugin for OpenLP 3.1.7 or a later 3.1.x

Keeps the plugins from this repository up to date, itself included, and adds more of them without the installer. The
installers add it to any choice of plugins.

It was called *Plugin Updates* before. The installers remove that one. If you install by hand, delete the old
`pluginupdates` folder from OpenLP's community plugins folder, or updates are offered twice.

![The Toolbox Updates window](docs/updates.png)

## Features

- Looks for new versions once a day, when OpenLP starts.
- Updates all plugins at once. They are installed when you close OpenLP, never during a service.
- Adds plugins that you do not have yet, without the installer.
- Backs up your songs first, and keeps the version before, to [go back](#going-back).

## Install

See [the main README](../README.md#install). The plugin is active from the first start. The plugins need OpenLP
**3.1.7 or a later 3.1.x**; on any other version nothing is offered.

## Where to find it

*Tools > Check for Toolbox Updates...* opens the window at any time:

![Check for Toolbox Updates in the Tools menu](docs/menu.png)

## Use

Once a day, when OpenLP starts, it looks for new versions of the installed plugins, and for plugins you do not have. If
there are any, a window lists them:

![The Toolbox Updates window](docs/updates.png)

| | | What it does |
|---|---|---|
| 1 | **Your plugins** | The version you have, and the new one if there is one. |
| 2 | **More plugins you can add** | Tick the ones you want. |
| 3 | **Look for updates once a day** | Untick it to only look when you open this window yourself. |
| 4 | **Update** | Downloads the new versions. With ticked plugins it says **Install**, or **Update and Install**. |
| 5 | **Later** | Changes nothing. You are asked again the next day. |

After the download, the window says what is ready. It is installed when you close OpenLP, and in use the next time it
starts:

![The downloads are ready](docs/downloaded.png)

The window opens by itself only once for a plugin that you do not have. You can still add it later:
*Tools > Check for Toolbox Updates...* opens the window at any time. To stop the daily check, untick it in that window. To stop the
plugin altogether, set it to *Inactive* in *Settings > Manage Plugins*.

It only offers versions made for your OpenLP, and plugins that work on your system. To remove a plugin, use the installer.

## Going back

What the last update replaced is kept in `contrib/updates/previous`, next to `contrib/plugins`. To go back, close OpenLP
and put the plugin's folder from there in the place of the one in `contrib/plugins`. The update will be offered again.

Before it installs anything, the plugin backs up the song databases, to the same place as
[the installers do](../README.md#install).

## How it works

Each release on GitHub has a `plugins.json` with the plugins, their versions and checksums, and a zip of each plugin
(`installer/build_updates.py`). A new plugin is offered once it is in there: Toolbox Updates has no list of its own. The plugin sends GitHub nothing but the requests for these files. A download with another
checksum or version than listed is refused. An update replaces a plugin's folder as a whole; if that fails, the old one
stays and it is tried again when OpenLP closes the next time. A plugin's folder that is a link, such as to a development
checkout, is left alone.

To try a release from another server, set the environment variable `OPENLP_TOOLBOX_RELEASES_URL` to its address, in place
of `https://github.com/almiraquinojr/openlp-toolbox/releases`.
