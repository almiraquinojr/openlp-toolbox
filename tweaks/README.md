# Tweaks – community plugin for OpenLP 3.1.7 or a later 3.1.x

Small corrections of OpenLP, each of which you can turn on or off.

![The Tweaks tab in OpenLP's settings](docs/settings.png)

## Features

| | Tweak | What it corrects |
|---|---|---|
| 1 | [No black screen with theme background videos](#no-black-screen-with-theme-background-videos) | The screen turns black for a moment when the background video starts again, and between songs. |
| 2 | [No black screen when media loops](#no-black-screen-when-media-loops) | The same for videos of the *Media* plugin that loop. |
| 3 | [Theme background videos come back after a hidden screen](#theme-background-videos-come-back-after-a-hidden-screen) | The background video stays away after a black screen or the desktop. |
| 4 | [Edited songs and custom slides change in the service](#edited-songs-and-custom-slides-change-in-the-service) | You have to add an edited song to the service again to see the change. |

All of them are on from the start.

## Install

See [the main README](../README.md#install). It needs OpenLP **3.1.7 or a later 3.1.x**; on anything else it disables
itself.

## Use

1. Choose *Settings > Configure OpenLP...*

   ![Configure OpenLP in the Settings menu](docs/menu.png)

2. Choose *Tweaks* in the list at the left, and tick the ones you want. *Learn more* opens the part of this page about it.
3. Press *OK*. OpenLP does not have to be restarted.

Setting the plugin to *Inactive* in *Settings > Manage Plugins* turns all of them off.

### No black screen with theme background videos

On from the start. OpenLP makes the screen black for a moment when the background video of a theme starts again, and with
every next song. With this tweak:

- VLC repeats the video by itself, instead of OpenLP stopping it at its end and starting it again.
- The video plays on when the next song has the same one, also when that is in another theme. When it has another video,
  OpenLP still has to load that one, and the screen can blink.

Turn on *Start Live items automatically* in *Settings > Configure OpenLP > Media*. Without that, OpenLP waits for the play
button with every song, with or without this tweak.

If you put `--input-repeat` in *VLC arguments* in *Settings > Configure OpenLP > Media*, which loops every video, take it
out.

After turning it on, it applies from the next song. It is not for themes with a live stream.

### No black screen when media loops

On from the start. The same for videos of the *Media* plugin: when the loop button of the live item is on, OpenLP makes
the screen black for a moment each time the video starts again. With this tweak, VLC repeats the video by itself.

- A video still only loops when you choose that, with OpenLP's own loop button.
- You can turn the loop button on or off while the video plays. When you turn it off, the video ends at its next end.
  Either way, up to the last tenth of a second of the video can be left out there.
- The preview is not changed, nor are DVDs, CDs and streams.

After turning it on, it applies from the next time a video starts.

### Theme background videos come back after a hidden screen

On from the start. OpenLP only has the background video of a theme follow the screen for songs, and not fully:

- When you choose *Show Theme* after a black screen or the desktop, the video stays hidden, also with songs.
- Custom slides, countdowns and Bible verses that go live while the screen is hidden have no video when you show the
  screen again.
- With those items, *Show Desktop* leaves the video in front of the desktop.

With this tweak, the video is shown and hidden as it should be. It applies from the next time you hide or show the
screen.

### Edited songs and custom slides change in the service

On from the start. The service has copies of its songs and custom slides, and OpenLP only updates the one that you edit
from the service itself. With this tweak, all copies change as soon as you save, wherever you edit: in the library, from
Preview or from the service. You do not have to add the item again.

- An item that is live changes on the screen too, on the slide where it is. A hidden screen stays hidden, and slides that
  play by themselves go on.
- The notes, the timed slides and the place in the service stay. So does a theme that you chose for the item in the
  service.
- Save the service afterwards, as after any other change to it.

OpenLP's own *Update service from song edit*, in *Settings > Configure OpenLP > Songs*, can be on or off. It is only for
songs that are edited in the library.

## Adding a tweak

Make a subclass of `Tweak` (`tweaks/lib/tweak.py`) in a module of its own, and add it to `TWEAKS` in
`tweaks/tweaksplugin.py`. Its setting and check box follow from that. It has to be able to undo what it changed.
