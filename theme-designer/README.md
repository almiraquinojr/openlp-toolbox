# Theme Designer – community plugin for OpenLP 3.1.7 or a later 3.1.x

Makes and edits OpenLP's themes on a canvas, which shows them as they will be on the screen. A theme can also get areas of your own, such as the Bible
reference, the song's authors, a logo or a clock.

![A theme in the editor](docs/editor.png)

## Install

See [the main README](../README.md#install). It needs OpenLP **3.1.7 or a later 3.1.x**; on anything else it disables
itself.

## Use

Make or edit a theme as always, and use the *Wizard | Canvas* switch at the top right to change between OpenLP's own steps
and the canvas. What you changed goes along. The one used last opens the next time.

![The switch in OpenLP's wizard](docs/wizard.png)

On the canvas, a new theme starts with a name and a look.

![The looks to start from](docs/new.png)

### On the canvas

- **Move and resize** the main text and the footer with the mouse. They snap to each other, to the middle and to a grid;
  hold *Alt* to turn that off for a moment. With *Shift*, they move in a straight line. The arrow keys move the selected
  one.
- **Full Screen**, **Margins**, **Lower Third**, **Left Half** and **Right Half** put both texts in place at once.
- **Copy Look From** takes the fonts, background and transition of another theme. The places stay.
- *Preview with* shows another sample, or what is live now. Below the canvas is whether that text fits on one slide, and how
  many lines do.

### Areas of your own

![A theme with areas for the Bible reference and version](docs/areas.png)

*Add* puts another area on the canvas:

- **Texts with data**: the Bible reference and version, the title, authors and copyright of a song, the slide number, or the
  next item of the service. Those for Bibles are only there with Bible verses, and those for songs only with songs; change
  that in *Layout > Show For*.
- **Text** of your own. *Insert Data* puts data in it, as many as you like: *Psalm 23:1 - King James Version* is one text
  with two of them.
- A **picture**, such as a logo. It is kept inside the theme, so the file is not needed any more. A large one is made no
  larger than a screen.
- A **clock**, or a **shape**, which starts behind the main text.

They work as the blocks of [Stage Designer](../stage-designer/README.md#on-the-canvas): with a font, fill, border, corners and
shadow. The arrows in the toolbar put one in front of others or behind the main text. *Hide it* in the settings of the
footer takes away OpenLP's own footer, when your areas show the same.

The areas are part of the theme: they are on the screens, in the previews and on the picture of the theme, and go along
when you copy, export or import it. **OpenLP only shows them on computers with this plugin.** Without it, the same theme has
just its main text and footer.

### The parts of a theme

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
