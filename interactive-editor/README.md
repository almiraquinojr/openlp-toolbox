# Interactive Editor – community plugin for OpenLP 3.1.7 or a later 3.1.x

Adds an interactive mode to OpenLP's editors of songs and custom slides: all text on the left, and the slides it makes,
with their theme, on the right. Each slide can have a [background of its own](#backgrounds-of-single-slides).

![The song editor in interactive mode](docs/interactive.png)

It installs next to an official OpenLP build: you copy a folder, nothing in OpenLP is modified or rebuilt.

## Features

- All lyrics in one text, next to the slides they make, with their theme.
- Split slides where you want with a key, or the whole song at once into slides of 1, 2, 3 or 4 lines.
- An image, a video or a colour as the background of a single slide, a verse or the whole song.
- More than one verse order for a song, each with a name, to choose from in the service.
- The same editor for [custom slides](#custom-slides).
- The Preview panel follows while you type. Live never does.
- OpenLP's own editor stays one click away, and songs are saved in OpenLP's own format.

**In this manual:** [Requirements](#requirements) · [Install](#install) · [Songs](#songs) ([the tools](#the-tools),
[sections and slides](#sections-and-slides), [lines per slide](#lines-per-slide), [the slides](#the-slides)) ·
[Verse order templates](#verse-order-templates) · [Custom slides](#custom-slides) ·
[Backgrounds of single slides](#backgrounds-of-single-slides) · [How it works](#how-it-works)

## Requirements

- OpenLP **3.1.7 or a later 3.1.x**. On any other version the plugin disables itself and OpenLP's normal editors
  stay in place.
- The Songs or the Custom Slides plugin enabled.
- Nothing to `pip install`: it only uses packages bundled with OpenLP.

## Install

See [the main README](../README.md#install).

The plugin is active from the first start. To get OpenLP's normal editors back, set *Interactive Editor* to
*Inactive* in *Settings > Manage Plugins*, or uninstall the plugin (delete its folder). Songs and custom slides are saved
in OpenLP's own format, so nothing needs converting.

## Songs

Edit a song and use the *Verse List | Interactive* switch (1) at the right of the tabs to change between OpenLP's verse
list and the interactive editor. The song editor opens in the mode used last. A new song starts with a `[Verse 1]` label
and the cursor below it.

![The switch in the song editor](docs/switch.png)

![The song editor in interactive mode](docs/interactive.png)

| | | What it is for |
|---|---|---|
| 1 | **Verse List \| Interactive** | Changes between OpenLP's own list of verses and this editor. |
| 2 | **Tools** | Sections, splits and [formatting](#the-tools). |
| 3 | **Lyrics** | The text of the whole song. Dashed lines are where a new slide starts. |
| 4 | **Slides** | What the lyrics look like on the screen. Click one to go to its text. |
| 5 | **All Slides \| Current Slide** | All slides in a grid, or [one as large as possible](#the-slides). |
| 6 | **Backgrounds** | Opens the [backgrounds](#backgrounds-of-single-slides) for single slides. |
| 7 | **Verse order** | The order of the song, and its [templates](#verse-order-templates). |

### The tools

![The tools above the lyrics](docs/tools.png)

| | Tool | What it does |
|---|---|---|
| 1 | **Insert section** | Adds the next verse, chorus, bridge, pre-chorus, intro, ending or other part. |
| 2 | **Split slide** (Ctrl+Enter) | Starts a new slide. |
| 3 | **Optional split** (Ctrl+Shift+Enter) | Starts a new slide only if the text does not fit on one. |
| 4 | **Lines per slide** | [Splits the song again](#lines-per-slide), or one section. |
| 5 | **Bold** | Makes the selected text bold. |
| 6 | **Italic** | Makes the selected text italic. |
| 7 | **Formatting tags** | All other tags of OpenLP, such as colours and underline. |
| 8, 9 | **Smaller, larger text** (Ctrl+-, Ctrl++) | The text in the editor only, never on the slides. |

| Insert section | Formatting tags |
|---|---|
| ![The menu with the sections](docs/insert-section.png) | ![The menu with the formatting tags](docs/formatting-tags.png) |

### Sections and slides

- **Sections** start with a label such as `[Verse 1]` or `[Chorus 2]`. Add one from the tools above the lyrics or
  the right-click menu, and click in the margin to change a section's type.
- **Slides** are split at an empty line (Ctrl+Enter). An *optional split* (Ctrl+Shift+Enter) only splits when the text
  does not fit on one slide.
- **New sections and splits go above the line the cursor is on**, so that line starts the new section or slide. At the
  end of a line they go below it, and on an empty line right there. Backspace or Delete next to a split removes it.
- **Formatting tags** are shown as styling. Bold, italic and all other tags are in the tools above
  the lyrics.
- **Text size**: the two *A* buttons above the lyrics (Ctrl+- and Ctrl++) change the size of the text in the editor
  only, never on the slides. The size is remembered.

An empty line always splits the slide, so a verse that has empty lines *within* a slide gets splits there when it is
saved from the interactive editor. A song with verse labels the editor cannot show (such as `V1a`) stays in the verse
list.

### Lines per slide

![The menu of Lines per slide](docs/lines-per-slide.png)

1. Under *Apply to*, choose the whole song, or only the section the cursor is in. The menu stays open.
2. Choose 1, 2, 3 or 4 lines, or *Whole section on one slide*.

It replaces the splits there are, also the optional ones, but never changes the lines themselves. The last slide only gets
a single line when that cannot be helped: five lines with 4 lines per slide become 3 + 2. The new splits are like those you
type, so you can change them by hand afterwards, and nothing is split again until you choose it. A slide gets the
background its first line had. One Ctrl+Z undoes it all.

### The slides

*Current Slide* shows the slide you are at as large as possible, with the others in a row under it:

![One slide as large as possible](docs/current-slide.png)

- **The slides** on the right follow the cursor: the slide it is in has a blue border, and is scrolled to. Click a slide
  to put the cursor at its text. Slides that are too long for the screen have a red border.
- **The arrow keys** go from slide to slide after a click on one, in both views. Enter, a double click or just typing goes
  on in the text of that slide.
- **The tag of the section**, such as *V1* or *C1*, is at the top left of each slide. With a theme that has its text at the
  top it is at the bottom right. It is not on the screen.
- **All Slides | Current Slide**, under the slides, switches between all of them in a grid, and the slide you are at as
  large as possible with the others in a row under it. In the grid the slides are as large as fits, so they get smaller
  when there are more. It only scrolls when they would be too small to read. The choice is remembered. Backgrounds work the
  same in both.
- **Capitals**: with *Apply UPPERCASE globally to all songs* on in *Settings > Songs*, the slides are in capitals and
  split as they are on the screen. The lyrics stay as you typed them.
- **From the Preview panel** (its edit button), the panel follows the edits as you type. Live never does, and *Cancel*
  puts the song in Preview back as it was.

## Verse order templates

A song can have more orders than its own, each with a name, such as *Short* or *Communion*. You make them in the song
editor, in both modes, and choose one in the service.

### Make a template

![The verse order, with a template](docs/verse-order.png)

| | | What it does |
|---|---|---|
| 1 | **Which order** | *Song's Own Order*, or one of the templates of the song. |
| 2 | **The order** | Type it as usual, such as `V1 C1`. |
| 3 | **New template** | Makes one from the order that is shown, and asks for its name. |
| 4 | **Rename** | Gives the template another name. |
| 5 | **Delete** | Deletes the template. |
| 6 | **Add part** | Press the parts of the song to add them to the order. |
| 7 | **Remove** | Takes the last part away. |

![The name of a new template](docs/new-template.png)

- *Save* keeps the templates and *Cancel* does not. A template with a part that is not in the lyrics cannot be saved.
  *Save & Preview* does not save them yet.

### Choose one in the service

Right-click the song in the service and choose one under *Verse Order*:

![Verse Order in the menu of a song in the service](docs/service-order.png)

Its name is shown behind the title:

![A song in the service with a template](docs/service-order-chosen.png)

Only that item changes: the same song can be in the service again in another order. When the song is live, it stays on the slide with
the same words, or goes to the first slide when those are not in the new order.

- The service file has what was chosen, so it opens the same on a computer without the templates.
- When you edit a song from the service, the editor opens with the order it has there. The song's own order is in the
  list too, but a change of that only shows in the service for songs that use it.
- When you edit a template, the songs in the open service that use it change too. When you delete it, they go back to the
  song's own order.
- [SongSync](../songsync/README.md) 0.6.0 or later sends the templates to your other computers, with the song.
- They are kept in `<data folder>/interactive_editor/verse_orders.json`, as OpenLP's database has room for one order. A
  copy of a song made with OpenLP's *Clone* has none.

## Custom slides

![The editor of custom slides in interactive mode](docs/custom-slides.png)

Edit custom slides and use the *Slide List | Interactive* switch (1) next to the title. Above the text (3) are the tools
(2), and next to it the slides (4). The mode used last is remembered apart
from the song editor's. The tools, the text size, the slides, their backgrounds and the Preview panel work as for songs,
but there are no sections, and slides are split differently:

- **A new slide** (Ctrl+Enter) starts with the line the cursor is on, or below it from the end of the line. It is shown
  as a dashed line. On the first line of a slide this adds an empty slide above it. Backspace or Delete next to the line
  joins the slides again.
- **Empty lines stay in the slide**, as the space between paragraphs.
- **An optional split** (Ctrl+Shift+Enter) only splits when the text does not fit on one slide.

A dashed line is the `[===]` of OpenLP's *Edit All* window, so text with those can be pasted. Slides that already have
such a line within one slide stay in the slide list.

## Backgrounds of single slides

OpenLP gives all slides of a song the background of its theme. In interactive mode, each slide can have an image, a
video or a colour of its own instead. The backgrounds to choose from are under the slides. They start collapsed: click
*Backgrounds* to show them.

![The backgrounds under the slides](docs/backgrounds.png)

| | | What it is for |
|---|---|---|
| 1 | **Media** | Your own images and videos. |
| 2 | **Colours** | Colours to choose from, and your own. |
| 3 | **OpenLP Images** | The images in OpenLP's library. |
| 4 | **OpenLP Media** | The videos in OpenLP's library. |
| 5 | **Add...** | Adds a file to *Media*, or a colour to *Colours*. |
| 6 | **The button on a slide** | Opens the [menu of that slide](#the-menu-of-a-slide). After it is the name of its background, and ✕ to take that away. |

| Colours | OpenLP Images |
|---|---|
| ![The colours](docs/colours.png) | ![The images in OpenLP's library](docs/openlp-images.png) |

- **Media** and **Colours** are your own. The first, empty place in each adds one. Image and video files can also be
  dropped in *Media*, or right onto a slide.
- **OpenLP Images** and **OpenLP Media** have the images and videos that are in OpenLP's own libraries already. One that
  you use is copied to *Media*, so it stays when the original is moved or removed from the library. A video there has no
  picture until it was used once.

### Use a background

**Drag a background onto a slide.** In the middle it is for that slide only, at the left also for those before it, and at
the right also for those after it:

![Dragging a background onto a slide](docs/drag.png)

Other ways:

- **Drag it into the text**: onto a line for the slide it is on, or onto a label such as `[Chorus 1]` for the whole
  section.
- **Double-click it** to use it for all slides.
- **The ✕ next to the background's name** goes back to the theme's.

### The menu of a slide

Press the button on a slide, or right-click it. The choices at the top are for the background that is selected below:

![The menu of a slide](docs/slide-menu.png)

| Menu item | What it does |
|---|---|
| *This Slide Only* | Gives the selected background to this slide. |
| *This Slide and Those After*, *... Before* | Also to all slides after it, or before it. |
| *All of Verse 1* | To all slides of the section. It has the name of the section. |
| *All Slides* | To the whole song. |
| *Choose Image or Video...*, *Choose Colour...* | Adds a new one, and uses it for this slide. |
| *Use the Theme's Background* | Takes the background off this slide. |
| *Remove "..." from All Slides* | Takes this background off every slide that has it. |
| *Use the Theme's Background for All Slides* | Takes all backgrounds away. |

### The menu of a background

![The menu of a background](docs/background-menu.png)

Right-click a background and choose *Use for All Slides*, *Remove from Slides* to take it off all slides of the song that
have it, or *Delete* to delete your own file or colour. Select more than one with Ctrl or Shift to remove or delete all of
them.

### What happens with them

A chorus has its background each time the verse order has it. When a slide is split in two, both have it, and it moves
along with its text. Undo works for backgrounds too. They show in Preview, in Live, and in services.

**Videos** play on the screen, without sound, and start again at the end. Going from one to the next does not turn the
screen black: the slide shows the first frame at once, until the video plays. The next slide plays on when it has the same
video. The editor, Preview and the Live panel show a still picture. With one screen, videos play when *Display if a single
screen* is on in OpenLP's settings.

Good to know:

- They are kept on this computer, in the plugin's folder in OpenLP's data folder, and not in the song itself. SongSync
  does not sync them. A service file has the colours, but not the images and videos: on a computer without them,
  the theme's background shows. A copy made with *Clone* starts without them.
- When the text is changed without this editor, each background stays with the slide that has the same or nearly the same
  words.
- The colour of the text is still the theme's, so choose images it can be read on.
- Videos need VLC, which OpenLP for Windows and macOS comes with. Large ones take more of the computer, and for a
  moment two play at the same time.
- With the plugin inactive, all slides have the theme's background.

## How it works

OpenLP has no hook for changing its editors. Community plugins are loaded after the modules of the Songs and Custom
Slides plugins but before those create their editors, so this plugin puts its own subclasses of `EditSongForm` and
`EditCustomForm` in the place of OpenLP's. When the OpenLP version is not supported, or anything goes wrong while setting
up, OpenLP's own editor is used and the reason is in OpenLP's log.

The backgrounds of slides are put on OpenLP's display page by `lib/slidebackgrounds.py`, and videos are played behind it
by `lib/slidevideo.py`. Both explain how.

`lib/slideeditor.py`, `lib/slidegrid.py` and `lib/editorform.py` have what both editors share. What is only for songs is in
`lib/interactiveeditor.py` and `lib/editsongform.py`, and for custom slides in `lib/customeditor.py` and
`lib/editcustomform.py`.

## Development

| Folder               | What it is                                               |
|----------------------|----------------------------------------------------------|
| `interactiveeditor/` | The plugin. This folder is what gets copied into OpenLP. |
| `tests/`             | Tests, run against an OpenLP 3.1.7 checkout.             |

Set up the environment and run the tests as described in [the main README](../README.md#development).

`python tests\openlp_session.py` starts a real OpenLP from that checkout with the plugin installed, in a temporary
folder with its own settings, and edits a song and custom slides from start to finish. Close OpenLP first; it takes
about a minute.

`python tests\video_session.py "C:\Program Files\OpenLP\OpenLP.exe" <video> <other video>` plays videos behind slides
in an installed OpenLP, and looks at the screen for black moments. It is also the test that the plugin works there:
OpenLP's own builds do not have all of Python's modules.
