# Stage Designer – community plugin for OpenLP 3.1.7 or a later 3.1.x

Makes stage views on a canvas: web pages with the words, chords, a clock or a timer for the band and the speaker, or a
lower third for a stream. No code is needed, but there is an editor for those who want to write it.

![A lower third in the editor](docs/editor.png)

## Install

See [the main README](../README.md#install). It needs OpenLP **3.1.7 or a later 3.1.x**; on anything else it disables
itself.

## Use

Choose *Tools > Stage Designer*. *New* asks for a name and a layout to start from: *Now and Next*, *Chords*,
*Whole Song*, *Speaker*, *Lower Third* or *Empty*.

![The list of stages](docs/stages.png)

Open the address of a stage in the browser of a device on the same network, or scan its code. In OBS, add it as a
*Browser* source of 1920 x 1080. The address stays the same when you give the stage another name.

### On the canvas

- **Add** blocks with the toolbar: text, the slide, the whole song, the verse order, the service, a clock, a timer, a
  message, a picture or a shape.
- **Move and resize** them with the mouse. They snap to each other and to a grid; hold *Alt* to turn that off for a moment.
  With *Shift*, a block moves in a straight line, or keeps its shape. The arrow keys move the selected block.
- **Content** has what the block shows and its font. *Insert Data* puts data in a text, such as the title, the Bible
  reference or the next item of the service.
- **Style** has the fill, gradient, border, corners, opacity and shadow of every block. *Copy Style* and *Paste Style* give
  another block the same look.
- **Layout** has the position, and whether the block is for songs, Bibles or everything else. What is not shown for the
  item in the preview is faint on the canvas.
- **Whole Stage**, or a click next to the screen, has the background, which can be transparent, the fade, and the colours of
  the stage. A block that uses one of those changes with it.
- **Screen: Tall** makes another layout for tablets and phones that are held upright.
- *Preview with* shows other samples, or what is live now.

*Apply* and *Save* show the stage at once on the screens that have it open.

### Message and timer

*Tools > Stage Control* sends a message to the stage, and starts a timer that counts down or up. All stages with a
*Message* or *Timer* block show them. Both are gone when OpenLP starts again.

### Code

*Code* in the list of stages opens an editor for HTML, CSS and JavaScript with the stage next to it, and what the
browser reports about the code.

![The code editor](docs/code.png)

- **Stages you made by hand** are in the list too, and only change when you save them there. The files as they were
  before are kept in `stages/_stage-designer/backups` in OpenLP's data folder, for the last 10 times.
- **Stages made on the canvas** have a `custom.css` and a `custom.js` for your own code, which the plugin does not change.
  Settings of the canvas are on the blocks themselves, so add `!important` to replace one. *Copy CSS Selector*, in the
  *Style* tab of the canvas, has the name of a block for your CSS. The text of a block is in its `.sd-content`, and its
  background in `.sd-box`:

  ```css
  #block-4f2a91c07b3d .sd-content { font-family: Consolas, monospace !important; }
  ```
- **`design.json`** is what the canvas edits, and you can change it here as well. What is not possible in it is pointed
  out, and left out or changed when you save.
- **The files with a lock** are made from the design, again with every save, so you can only read them.
- **Convert to Code**, in the list of stages, makes a copy of which every file is yours to change. The canvas cannot open
  that copy; the stage itself stays as it is. Its blocks are in `design.js`, which its `stage.js` draws.

The preview uses OpenLP's own web engine, which is older than most browsers. *Open in Browser* shows how it really looks.

### Export and import

*Export* writes a stage to a file for another computer. If a file you *import* has code of its own, you are asked about
that: code in a stage can also control OpenLP, so only accept it from someone you trust.

## Good to know

- The web server of OpenLP must be on, as it is by default. Anyone on the network can see the stages, the message and
  the timer, as with OpenLP's own stage view.
- A font only shows on devices that have it.
- The stages are normal stages of OpenLP, in the `stages` folder of its data folder. They keep working without the
  plugin, but then without the message and the timer.
- Screens connect again by themselves when OpenLP was closed.

## Development

See [the main README](../README.md#development). Tests of the pages and windows use Qt's web engine, which on Windows does
not work with `QT_QPA_PLATFORM=offscreen`; they set the platform themselves and do not show their windows.

`lib/web/stage.js` draws the stages, on the screens as well as on the canvas. It is copied to each stage, and written for
the browsers of old TVs: no JavaScript after ES5, and nothing in CSS that needs a recent browser. `lib/web/preview.js`
stands in for OpenLP in the previews.
