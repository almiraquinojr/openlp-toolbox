# Stage Designer – community plugin for OpenLP 3.1.7 or a later 3.1.x

Makes stage views on a canvas: web pages with the words, chords, a clock or a timer for the band and the speaker, or a
lower third for a stream. No code is needed, but there is an editor for those who want to write it.

![A lower third in the editor](docs/editor.png)

## Features

- Drag text, slides, the whole song, clocks, timers, messages, pictures and shapes onto a canvas.
- Start from a layout: *Now and Next*, *Chords*, *Whole Song*, *Speaker* or *Lower Third*.
- Show a stage on any device with a browser, with an address or a QR code, or in OBS with a transparent background.
- Send a message to the stage and run a timer, from one window.
- Show blocks only for songs, Bible verses or everything else.
- A layout of its own for tablets and phones that are held upright.
- An editor for HTML, CSS and JavaScript, for those who want it.

**In this manual:** [Install](#install) · [Where to find it](#where-to-find-it) · [The list of stages](#the-list-of-stages) ·
[Make your first stage](#make-your-first-stage) · [On the canvas](#on-the-canvas) ·
[Message and timer](#message-and-timer) · [Code](#code) · [Export and import](#export-and-import) ·
[Good to know](#good-to-know)

These are four stages with the same song, as the devices show them:

| Now and Next | Chords |
|---|---|
| ![The band](docs/screen-band.png) | ![The musicians](docs/screen-musicians.png) |
| **Speaker** | **Lower Third** |
| ![The speaker](docs/screen-speaker.png) | ![The stream](docs/screen-stream.png) |

## Install

See [the main README](../README.md#install). It needs OpenLP **3.1.7 or a later 3.1.x**; on anything else it disables
itself.

## Where to find it

![Stage Designer and Stage Control in the Tools menu](docs/menu.png)

| | Menu item | What it does |
|---|---|---|
| 1 | *Tools > Stage Designer...* | Opens the [list of stages](#the-list-of-stages), to make and edit them. |
| 2 | *Tools > Stage Control...* | Sends a [message and runs a timer](#message-and-timer), during the service. |

## The list of stages

![The list of stages](docs/stages.png)

| | | What it does |
|---|---|---|
| 1 | **New** | Makes a stage. |
| 2 | **Edit** | Opens it on the [canvas](#on-the-canvas). So does a double click. |
| 3 | **Code** | Opens its [HTML, CSS and JavaScript](#code). |
| 4 | **Duplicate** | Makes a copy. |
| 5 | **Convert to Code** | Makes a copy of which [every file is yours](#code). |
| 6 | **Delete** | Deletes the stage. |
| 7, 8 | **Import**, **Export** | For [another computer](#export-and-import). |
| 9 | **Stage Control** | Opens the window for the [message and the timer](#message-and-timer). |
| 10 | **Your stages** | Select one to see it at the right. |
| 11 | **Preview with** | A sample song or Bible verse, or what is live now. |
| 12 | **Address** | Open this in the browser of a device, or in OBS. *Copy Address* and *Open in Browser* are below it. |
| 13 | **QR code** | Scan it with a phone or tablet to open the stage there. |

## Make your first stage

1. Choose *Tools > Stage Designer...* and press *New*. Give it a name, and choose a layout to start from: *Now and Next*,
   *Chords*, *Whole Song*, *Speaker*, *Lower Third* or *Empty*.

   ![A name and a layout for a new stage](docs/new.png)

2. Change it [on the canvas](#on-the-canvas) if you like, and press *Save*.
3. Open the address of the stage in the browser of a device on the same network, or scan its code. In OBS, add it as a
   *Browser* source of 1920 x 1080.

The address stays the same when you give the stage another name.

## On the canvas

![A lower third in the editor](docs/editor.png)

| | | What it does |
|---|---|---|
| 1 | **Name** | The name of the stage. |
| 2 | **Screen** | *Wide (16:9)*, or *Tall (9:16)* for devices that are held upright. |
| 3 | **Preview with** | What the blocks show while you edit. |
| 4 | **Add** | A button for each kind of block. |
| 5 | **Order** | Duplicates and deletes the selected block, and puts it in front of others or behind them. The magnet turns snapping on and off. |
| 6 | **Blocks** | All blocks, the front one first. Drag them to change that, and double-click one to rename it. |
| 7 | **Canvas** | The screen. Drag the blocks, and their corners. |
| 8 | **Settings** | Of the selected block, in three tabs. |
| 9 | **Whole Stage** | The background, colours and behaviour of the stage. |
| 10 | **Save**, **Apply** | *Apply* saves and goes on. |

### The kinds of blocks

| Block | What it shows |
|---|---|
| **Text** | Your own text, with [data](#the-settings-of-a-block) in it such as the title or the next item. |
| **Slide** | The current slide, the next or the previous one, with or without chords. |
| **Whole Song** | All words, with the current part in another colour. |
| **Verse Order** | The parts of the song, such as *V1 C1 V2*, with the current one in another colour. |
| **Service** | The items of the service, with the current one in another colour. |
| **Clock** | The time. |
| **Timer** | The timer of [Stage Control](#message-and-timer), which changes colour at the end. |
| **Message** | The message of [Stage Control](#message-and-timer). Without one it is not there. |
| **Picture** | An image, such as a logo. |
| **Shape** | A rectangle or an ellipse, such as behind a text. |

### The settings of a block

| Content | Style | Layout |
|---|---|---|
| ![The Content tab](docs/tab-content.png) | ![The Style tab](docs/tab-style.png) | ![The Layout tab](docs/tab-layout.png) |

*Insert Data* puts something from OpenLP in a text:

![The data for a text](docs/insert-data.png)

A click on *Whole Stage*, or next to the screen, shows the settings of the stage itself:

![The settings of the whole stage](docs/whole-stage.png)

### Working with blocks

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

## Message and timer

*Tools > Stage Control* sends a message to the stage, and starts a timer that counts down or up. All stages with a
*Message* or *Timer* block show them. Both are gone when OpenLP starts again.

![The window for the message and the timer](docs/control.png)

| | | What it does |
|---|---|---|
| 1 | **Message** | Type what the stage has to know. |
| 2 | **Show** | Puts it on the stage. |
| 3 | **Hide** | Takes it away. |
| 4 | **Count Down**, **Count Up** | Which way the timer goes. |
| 5 | **Set** | Gives the timer the minutes and seconds before it. |
| 6 | **Start** | Starts the timer. It then says *Pause*. |
| 7 | **Reset** | Puts it back at the beginning. |
| 8 | **- 1 min**, **+ 1 min** | Gives the speaker less or more time, also while it runs. |

## Code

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

## Export and import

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
