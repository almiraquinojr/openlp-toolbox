# WPS Office – community plugin for OpenLP 3.1.7 or a later 3.1.x

Shows presentations with WPS Office, on Windows computers without Microsoft PowerPoint and on Linux: slides with their pictures,
titles and notes in OpenLP, animations, blanking and showing the desktop.

![WPS Office in the settings of Presentations](docs/settings.png)

## Features

- Shows `.ppt`, `.pptx`, `.pps`, `.ppsx`, `.pptm` and `.odp` files with WPS Office.
- The slides are in OpenLP with their pictures, titles and notes, and you go through them as with any other item.
- Animations, a black screen and *Show Desktop* work.
- Your own files stay open in WPS. OpenLP by itself closes them.
- The *Live* panel follows the show, also when you use a clicker.

**In this manual:** [Install](#install) · [Set it up](#set-it-up) · [Use](#use) · [Linux](#linux) ·
[Why a plugin](#why-a-plugin)

## Install

See [the main README](../README.md#install). It needs Windows or [Linux](#linux), WPS Office and OpenLP **3.1.7 or a later
3.1.x**; on anything else it disables itself.

## Set it up

1. In *Settings > Manage Plugins*, choose *Presentation* (1) and tick *Active* (2), if it is not yet:

   ![Presentation in Manage Plugins](docs/manage-plugins.png)

2. In *Settings > Configure OpenLP > Presentations*, *WPS Office* (1) is in the place of *Powerpoint*. Leave it ticked. The
   *PowerPoint options* (2) apply to it:

   ![WPS Office in the settings of Presentations](docs/settings.png)

If Microsoft PowerPoint is installed too, OpenLP keeps using that. The exception is when WPS Office was set to open
PowerPoint's files in a way that also takes over PowerPoint's name for other programs: then WPS is used.

## Use

As with PowerPoint:

1. Open *Presentations* in the library, and add your files with the first button, or drop them there.

   ![Presentations in the library](docs/library.png)

2. Add a presentation to the service with the *+* button, or show it at once with *Go Live*.
3. Go through the slides in the *Live* panel, with the arrow keys or with a clicker.

Good to know:

- WPS Office is started in the background with OpenLP, which takes a few seconds.
- You can have your own files open in WPS at the same time. OpenLP does not close them, or WPS while you use it. But do
  not close WPS during a show: there is only one WPS, so that ends the show as well.
- If a show is ended in WPS itself, such as with *Esc*, the *Live* panel keeps the slide. Select a slide to start
  it again.
- While WPS is open, OpenLP's presentations are visible in its window too.

## Linux

This is new, and was only tried with WPS Office 12.1.2 in WSL, not yet on a computer with Linux itself. The installer and
Toolbox Updates do not offer it yet: copy the folder `wpsoffice` to `~/.local/share/openlp/contrib/plugins/`.

Before OpenLP can use WPS:

1. Open WPS Presentation once, and accept its license.
2. Set WPS to multi-component mode in its settings, so that Writer, Presentation and Spreadsheets are separate programs. It
   does not answer OpenLP otherwise.
3. Start OpenLP again.

If *WPS Office* is still not in the settings of *Presentations*, OpenLP's log says why.

What is different from Windows:

- OpenLP starts a WPS of its own, without a window. The files you have open in WPS are apart from it, and you can close
  WPS during a show.
- On Wayland the *Live* panel shows the picture of the slide, without animations: programs cannot look at the screen there.
- OpenLP's Flatpak cannot use it, as it has no access to WPS.
- WPS decides what its free edition may be used for: read its license.

## Why a plugin

WPS Office can be controlled like PowerPoint and registers itself under its name, so OpenLP by itself finds "PowerPoint"
and partly works. But:

- To see whether PowerPoint is there, OpenLP starts and quits it. With WPS, that **closes all files you have open in
  WPS**.
- WPS opens a file only once, so closing a preview also closes the live show of the same file.
- WPS closes a presentation when its show ends, so *Show Desktop* loses it.

The plugin replaces OpenLP's PowerPoint controller with one that handles these. It also corrects these in
OpenLP itself:

- After previewing a service item and showing it live, previewing the next one closed the live show.
- The *Live* panel followed slowly, and blocked OpenLP for a second or more. It showed the desktop when a show had
  ended.
- From the second live presentation on, OpenLP did not notice slides changed in the show itself, such as with a clicker.

If you set the plugin to *Inactive*, OpenLP's own controller comes back, with the problems above: close your files in
WPS first.
