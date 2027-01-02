# Service Automation – community plugin for OpenLP 3.1.7 or a later 3.1.x

Starts items of the service by itself, without anyone at the computer:

- **when another item ends**, such as a welcome image after the opening video;
- **at a time of the day**, such as the opening video at 10:00.

An item can also **do something when it goes live**: switch the scene in OBS, start or stop the recording or the
stream there, show an alert, or call a web address, such as one that dims the lights.

These actions can also be an **item of their own**, which runs while something else is live. And there is a **countdown**,
such as "We start in 05:00".

To keep an overview, the items can be in **sections**, such as "Worship" and "Sermon".

![Choosing when an item starts, what it does when it goes live, and what happens when it ends](docs/dialog.png)

## Features

- Start an item at a [time of the day](#at-a-time-of-the-day).
- [When an item ends](#when-an-item-ends), go to the next one or any other, play it again, or blank the screen.
- [When an item goes live](#when-an-item-goes-live), switch scenes, record and stream in OBS, show an alert, or call a web
  address, with waits in between.
- [Items that only do actions](#actions-as-an-item-of-the-service), while something else stays live.
- [Templates](#templates) for actions that you use every week.
- A [countdown](#a-countdown), until a time or for some minutes.
- [Sections](#sections) with a name and a colour, which you can fold and move.
- Everything is saved in the service file.

**In this manual:** [Install](#install) · [Where to find it](#where-to-find-it) ·
[Choosing for an item](#choosing-for-an-item) · [When an item ends](#when-an-item-ends) ·
[At a time of the day](#at-a-time-of-the-day) · [When an item goes live](#when-an-item-goes-live) ·
[Setting up OBS](#setting-up-obs) · [The stream](#the-stream) · [A countdown](#a-countdown) · [Sections](#sections) ·
[Good to know](#good-to-know)

## Install

See [the main README](../README.md#install). It needs OpenLP **3.1.7 or a later 3.1.x**; on anything else it disables
itself.

## Where to find it

**The *Automation* button** above the service has a list:

![The list of the Automation button](docs/list.png)

| | Menu item | What it does |
|---|---|---|
| 1 | *Add Countdown...* | Adds a [countdown](#a-countdown) to the service. |
| 2 | *Add Actions...* | Adds an item that [only does actions](#actions-as-an-item-of-the-service). |
| 3 | *Add From Template* | The same, with the actions of a [template](#templates). |
| 4 | *Automation of the Service...* | Opens [the window](#choosing-for-an-item) with what all items do. |

**Right-click an item** in the service for these:

![The menu of an item in the service](docs/item-menu.png)

| | Menu item | What it does |
|---|---|---|
| 1 | *Automation...* | Opens [the window](#choosing-for-an-item) with this item selected. |
| 2 | *Add Section Above* | Starts a [section](#sections) with this item. |
| | *Edit Countdown...* | Only there for a [countdown](#a-countdown). |

## Choosing for an item

Right-click an item in the service and choose *Automation...*, or choose *Automation of the Service...* in the list of the
*Automation* button:

![Choosing when an item starts, what it does when it goes live, and what happens when it ends](docs/dialog.png)

| | | What it does |
|---|---|---|
| 1 | **Items** | All items of the service, with what each does in a few words. Select one to change it. |
| 2 | **Starts: By itself at** | Starts the item at [this time](#at-a-time-of-the-day). |
| 3 | **Add Action** | Adds something to do [when it goes live](#when-an-item-goes-live). |
| 4 | **Templates** | Saves these actions, or adds [saved ones](#templates). |
| 5 | **Test Now** | Does the actions at once, for real, without showing the item. |
| 6 | **When it ends** | What happens [after it](#when-an-item-ends). |
| 7 | **Set Up OBS...** | Connects with [OBS](#setting-up-obs). Before it is whether that works. |

Nothing changes before you choose *OK*, which keeps the choices of all items.

## When an item ends

Under *When it ends*, choose one of these:

| | Videos and audio | Songs, custom slides, Bible verses and images |
|---|---|---|
| Go to the next item | yes | yes |
| Go to an item of your choice | yes | yes |
| Play it again | yes | |
| Blank the screen, or show only the theme | | yes |

The service shows what you chose with small icons at the right of each item. Point at an item to read what they mean:

- a time: when it starts by itself;
- a lightning: it does [actions](#when-an-item-goes-live) when it goes live;
- an arrow down: it goes to the next item. An arrow to the right with a number goes to that item of the service;
- a circle of arrows: it plays again;
- a crossed out screen, or a palette: the screen is blanked, or shows only the theme;
- a warning: the item that it goes to was removed.

![The service, with what happens after each item](docs/service.png)

### When does an item end?

- **Videos and audio** end when they were played to the end, not when you stop them. *Wait after the end* adds a pause,
  in which the screen is black. While *Loop* is on in the player, they do not end.
- **Items with slides** end after the last slide was shown for the time you choose. To have the slides
  before it change by themselves too, use OpenLP's *Auto play slides > Auto play slides Once*. While they play in a
  loop, they do not end.

A video that the plugin goes to starts to play, whatever is set for *Auto Start*.

### Stopping it

Show another item, or go back a slide: then nothing happens anymore. Blanking the screen stops the time of an item with
slides, which starts again from the beginning when you show it again.

## At a time of the day

Under *Starts*, turn on *By itself at* and choose the time. Any item can have a time, also a presentation.
(OpenLP's own *Start Time* is something else: where in a video to begin.)

One minute before the time, a notice appears above the service. *Don't Start* skips the item for that day:

![The notice above the service](docs/notice.png)

- At its time, the item replaces what is live, also slides or a video in a loop. A blanked screen is shown again.
- OpenLP has to be open with this service. The time counts on every day that it is, so also when you prepare the service
  on the evening before.
- An item that is live already is not started over. A video that waits for the play button does start to play.
- After its time, an item does not start anymore, for example when you open the service later. That also goes for a
  computer that was asleep, unless it is less than a minute late.
- When items have the same time, the first one in the service starts.

## When an item goes live

Under *When it goes live*, choose *Add Action*. An item can have several, which are done in their order each time it goes
live, by hand or by itself. Choosing another slide of it, or editing it, does not do them again.

![The actions to choose from](docs/add-action.png)

| Action | What it does |
|---|---|
| Switch OBS scene | Shows another scene in OBS, such as the camera during the sermon. |
| OBS recording | Starts or stops the recording. |
| OBS stream | [Starts or stops the stream](#the-stream), with the settings that OBS has for it. |
| Show an alert | Shows a text on the screen, as *Tools > Show Alert Message* does, with the settings of OpenLP's Alerts plugin. |
| Call a web address | Asks for an address that starts with `http://` or `https://`, as many lights and switches on the network can be controlled with. The answer is not shown. |
| Wait | Waits for some minutes and seconds before the [next action](#waiting-between-actions). |

*Test Now* does the actions of the item without showing it. That is real: OBS does switch, and an alert is on the screen.
Only the waits are shorter then, 2 seconds at most.

### Waiting between actions

With *Wait*, an item can do its actions one after another, such as: wait 2 minutes, switch to a scene, start the stream,
wait 10 seconds, and switch to another scene. The arrows of an action change the order:

![Actions with waits between them](docs/actions.png)

While it waits, a notice above the service says what comes next, and when. *Skip Wait* does that now, and *×* leaves out
all that is left:

![The notice while an item waits](docs/wait.png)

When the next item goes live by itself, such as at the end of a video or at its time, what is left is still done, next to
the actions of that item. The notice then begins with the title of the item that it is about. When you choose another item
yourself, what is left is not done anymore, except for [an item of its own](#actions-as-an-item-of-the-service).

In the service, an item has a green lightning and a second line until all of its actions are done. That line says what
comes next, and when.

### Actions as an item of the service

*Add Actions...* in the list of the *Automation* button adds an item that only does actions, with a lightning icon. Run it
as you make other items live: with a double click, *Enter*, the remote, or by going to the next item. What is live stays
live, also on the screen:

![An item that does its actions, while a song is live](docs/running.png)

It differs from the actions of other items in these ways:

- It also goes on when you make another item live, until everything is done or you choose *×*. Several can run at once.
  Running one again begins again, and deleting it from the service stops it.
- It has a name, which you choose in its window.
- Under *When everything is done* it can go to the next item, or to another one. An item with slides or a video can go to it
  too, under *When it ends*.

A computer without the plugin has an empty custom slide there.

### Templates

To use the same actions again, also in other services, choose *Templates > Save as Template...* in the *Automation* window.
It saves the actions and waits of the selected item, not when it starts or what happens after it.

![The name of a template](docs/save-template.png)

There are two ways to use a template:

- *Templates* in the window adds its actions to those of the selected item.
- *Add From Template* in the list of the *Automation* button adds [an item](#actions-as-an-item-of-the-service) that does
  them.

![The menu of the templates](docs/templates.png)

Changing an item does not change the template, and the other way around: to change a template, save it again with the same
name. Templates are in the settings of this computer. For another computer, open a service file there with an item that has
the actions, and save them as a template.

### Setting up OBS

This needs OBS 28 or later, on this computer or another one in your network. Nothing has to be installed in OBS.

1. In OBS, choose *Tools > WebSocket Server Settings*, turn on *Enable WebSocket server*, and find the password under
   *Show Connect Info*.
2. In the *Automation* window, choose *Set Up OBS...* and fill in the password. For OBS on another computer, also fill in
   the address of that one. Its firewall has to let OBS be reached, on port 4455.

![Connecting with OBS](docs/obs-setup.png)

| | | What to fill in |
|---|---|---|
| 1 | **Connect to OBS** | Turn it on. |
| 2 | **Address** | `localhost` for OBS on this computer, or the address of the other one. |
| 3 | **Port** | 4455, unless you changed it in OBS. |
| 4 | **Password** | The one from *Show Connect Info* in OBS. |

The window then offers the scenes of OBS. OpenLP stays connected, and connects again by itself when OBS is started later.
The connection is not encrypted, so only use it in a network you trust. The address and the password are in the settings of
this computer, not in the service file.

### The stream

When you make an item live that starts the stream, a question appears above the service first, as that could be a mistake.
*Start Stream* goes on air, and *×* does not. The question stays while you go on with the service:

![The question before the stream starts](docs/stream.png)

With a wait before the stream, the question comes before that wait. The stream still starts after it, and the question goes
away when you choose another item in the meantime. A wait after the stream only begins when you have answered.

An item that goes live by itself, at a time or when another one ends, starts the stream without a question. An item that
stops the stream does so at once, also by hand.

OBS can say yes, and still not reach the streaming service. When it is not on air after 20 seconds, or gives up before
that, a notice says so. OBS then shows the reason.

### When it does not work

The service goes on, whatever OBS does. A notice above the service says what did not work, such as *OBS did not answer*,
and *Try Again* does only that again. An item that switches to another scene also ends a notice about the scene before.

![The notice when OBS did not answer](docs/obs-notice.png)

- The actions know a scene by its name. After you rename it in OBS, choose it again: the window warns about it.
- On a computer where OBS is not set up, the actions for OBS are skipped without a notice, so that you can prepare the
  service there.
- Web addresses in a service file are called on each computer that shows the item. Look at them before you use a service
  file from someone else.

## A countdown

Choose *Add Countdown...* in the list of the *Automation* button above the service:

![Making a countdown](docs/countdown.png)

- *Until* (1) counts to a time of the day, and ends then whenever it was started. When that time is over already, it goes on
  at once.
- *For* (2) takes the same time each time the item goes live.

This is how it looks on the screen, with the theme you choose:

<img src="docs/countdown-live.png" alt="A countdown on the screen" width="560">

To play the opening video when it reaches zero, right-click the countdown, choose *Automation...*, and then the video
under *When it ends*. If you choose nothing there, it stays at 00:00. It can also start by itself, under *Starts*.

Under *Theme* you can give the countdown a theme of its own, which it then has whatever *Theme Level* is in OpenLP's
settings. *Default* is the theme that other items in the service get. A computer that does not have the chosen theme uses
the default one.

When a countdown goes live, it always shows the screen, as *Show Presentation* does, also after a black screen or the
desktop. You can still hide the screen after that.

The stage view and the remote show the time too. *Edit Countdown...* in its menu also works while it is live; one of the
kind *For* starts again then.

![The menu of a countdown](docs/countdown-menu.png)

While the screen is blanked, the time goes on, but nothing happens at zero until you show the screen again.

## Sections

A section has a heading with a colour, and goes on until the next heading:

![A service with sections](docs/sections.png)

Right-click the item that comes first in the section, choose *Add Section Above*, and type a name.

- **Folding**: click a heading to fold its section, and again to open it. A folded section says *live* when its item
  is. It opens by itself when the service goes on to it. *Collapse all* and *Expand all* under the service do this for all
  sections, together with the slides of the items.
- **Name and colour**: right-click the heading. A double click also changes the name.
- **Moving a section**: drag its heading, or choose *Move Section Up* or *Move Section Down* in its menu. Its items come
  with it.
- **Moving an item to another section**: drag it there. A line shows where it goes, and a text says in which section.
  With *Move up*, the first item of a section comes in the section above, and with *Move down* the last one in the
  section below.
- **Removing**: *Remove Section, Keep Its Items* in the menu of the heading. The items come in the section above.

![The menu of a section](docs/section-menu.png)

A section always has an item. When its first item is deleted or moved away, the heading passes to the next one. With its
last item, the section goes too. In a folded section, the *Delete* key first opens it, to show which item is selected.

The remote, the stage view and the printed service order do not show sections.

## Good to know

- With a video as the background of the theme, turn on *Theme background videos come back after a hidden screen* in the
  [Tweaks](../tweaks/README.md) plugin. Otherwise OpenLP leaves that video hidden in some cases when you hide the screen
  and show it again.

- The choices are saved in the service file. A computer without the plugin can open that file too, but loses them when it
  saves it. That goes for sections too. A countdown is a custom slide there, on which the time stands still. Which
  sections are folded is not saved.
- Presentations (PowerPoint, Impress, PDF) can only have a start, as OpenLP is not told when they end. They can be the
  item to go to.
- Only items in the service count, not those shown from the library.
