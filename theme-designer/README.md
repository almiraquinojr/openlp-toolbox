# Theme Designer – community plugin for OpenLP 3.1.7 or a later 3.1.x

Makes and edits OpenLP's themes on a canvas, which shows them as they will be on the screen. A theme can also get areas of your own, such as the Bible
reference, the song's authors, a logo or a clock.

![A theme in the editor](docs/editor.png)

## Features

- Move and resize the texts of a theme with the mouse, and see at once how it looks.
- Start from a look: *Plain*, *Gradient*, *Scripture*, *Lower Third* or *Right Half*.
- Put areas of your own on the screen: the Bible reference, the title, the authors, a logo, a clock and more.
- See whether a text fits on one slide, and how many lines do.
- Take the fonts and background of another theme.
- Change between OpenLP's own wizard and the canvas at any time.

**In this manual:** [Install](#install) · [Where to find it](#where-to-find-it) ·
[Make your first theme](#make-your-first-theme) · [On the canvas](#on-the-canvas) ·
[Areas of your own](#areas-of-your-own) · [The parts of a theme](#the-parts-of-a-theme) · [Good to know](#good-to-know)

## Install

See [the main README](../README.md#install). It needs OpenLP **3.1.7 or a later 3.1.x**; on anything else it disables
itself.

## Where to find it

Make (1) or edit (2) a theme as always, with the buttons of *Themes*:

![The buttons for a new theme and for editing one](docs/manager.png)

Use the *Wizard | Canvas* switch (1) at the top right to change between OpenLP's own steps and the canvas. What you changed
goes along. The one used last opens the next time.

![The switch in OpenLP's wizard](docs/wizard.png)

## Make your first theme

1. Press the button for a new theme, and choose *Canvas* if the wizard opens.
2. Give it a name, and choose a look to start from:

   ![The looks to start from](docs/new.png)

3. Drag the texts where you want them, and change their font, the background and the rest at the right.
4. Press *Save*. The theme is in the list of OpenLP, as any other.

## On the canvas

![A theme in the editor](docs/editor.png)

| | | What it does |
|---|---|---|
| 1 | **Name** | The name of the theme. |
| 2 | **Preview with** | A sample song, a short or long Bible verse, or what is live now. |
| 3 | **Wizard \| Canvas** | Goes on in OpenLP's own steps. |
| 4 | **Add** | Adds an [area of your own](#areas-of-your-own). The buttons after it duplicate, delete and order those. |
| 5 | **Layouts** | *Full Screen*, *Margins*, *Lower Third*, *Left Half* and *Right Half* put both texts in place at once. |
| 6 | **Copy Look From** | Takes the look of another theme. |
| 7 | **Parts** | The texts, the background, the transition and your own areas. Select one to change it. |
| 8 | **Canvas** | The screen, as OpenLP will show it. |
| 9 | **Does it fit?** | Whether this text fits on one slide, and how many lines do. |
| 10 | **Settings** | Of the [part that is selected](#the-parts-of-a-theme). |

- **Move and resize** the main text and the footer with the mouse. They snap to each other, to the middle and to a grid;
  hold *Alt* to turn that off for a moment. With *Shift*, they move in a straight line. The arrow keys move the selected
  one.
- **Full Screen**, **Margins**, **Lower Third**, **Left Half** and **Right Half** put both texts in place at once.
- **Copy Look From** takes the fonts, background and transition of another theme. The places stay:

  ![The themes to copy from](docs/copy-look.png)

- *Preview with* shows another sample, or what is live now. Below the canvas is whether that text fits on one slide, and how
  many lines do.

## Areas of your own

![A theme with areas for the Bible reference and version](docs/areas.png)

This is how it looks on the screen:

<img src="docs/live.png" alt="A Bible verse on the screen, with areas" width="560">

*Add* puts another area on the canvas:

![The areas to add](docs/add-menu.png)

- **Texts with data**: the Bible reference and version, the title, authors and copyright of a song, the slide number, or the
  next item of the service. Those for Bibles are only there with Bible verses, and those for songs only with songs; change
  that in *Layout > Show For*.
- **Text** of your own. *Insert Data* puts data in it, as many as you like: *Psalm 23:1 - King James Version* is one text
  with two of them.
- A **picture**, such as a logo. It is kept inside the theme, so the file is not needed any more. A large one is made no
  larger than a screen.
- A **clock**, or a **shape**, which starts behind the main text.

The *Layout* tab has where an area is, and for what it is shown:

![The Layout tab of an area](docs/panel-area-layout.png)

They work as the blocks of [Stage Designer](../stage-designer/README.md#on-the-canvas): with a font, fill, border, corners and
shadow. The arrows in the toolbar put one in front of others or behind the main text. *Hide it* in the settings of the
footer takes away OpenLP's own footer, when your areas show the same.

The areas are part of the theme: they are on the screens, in the previews and on the picture of the theme, and go along
when you copy, export or import it. **OpenLP only shows them on computers with this plugin.** Without it, the same theme has
just its main text and footer.

## The parts of a theme

| Main Text | Footer | Transition |
|---|---|---|
| ![The settings of the main text](docs/panel-main.png) | ![The settings of the footer](docs/panel-footer.png) | ![The settings of the transition](docs/panel-transition.png) |

- **Main Text** and **Footer** have the font, spacing, and position. The main text also has its alignment, outline and
  shadow.
- **Background** is a colour, a gradient, an image, a video, a live stream, or transparent. Images and videos can come from
  your other themes, from OpenLP's own libraries, or from a file.
- **Transition** has the effect between slides. *Play* shows it.

![The background of a theme](docs/background.png)

*Apply* and *Save* save the theme in OpenLP, which uses it for what is shown after that. An item that is live now changes
when it is shown again.

## Good to know

- The themes are normal themes of OpenLP. They keep working without the plugin, but then without areas of your own.
- Areas are for songs, Bible verses and custom slides. As OpenLP's own footer, they are not on images and presentations.
- OpenLP always shows the footer on the left, without an outline or shadow, so there are no settings for that.
- Videos and live streams do not play on the canvas, which shows the colour that is there before they play.
- Positions are in pixels of the screen that OpenLP shows on. A text at *OpenLP's default place* moves along when that
  screen changes; others do not.
- As in OpenLP, the default theme cannot get another name.
- *Undo* does not go back to before the switch was used.

## Development

See [the main README](../README.md#development), also about the code this plugin shares with others. Tests of the windows
use Qt's web engine, as those of [Stage Designer](../stage-designer/README.md#development) do.

The canvas is OpenLP's own `display.html` in a frame (`lib/web/theme.js`), so there is no second version of how a theme
looks. `lib/web/blocks.js` adds the areas to that page, on the canvas as well as on OpenLP's own displays (`lib/screen.py`).
It gets the theme with OpenLP's own `DisplayWindow.set_theme`, and themes are saved with its `ThemeManager`.
