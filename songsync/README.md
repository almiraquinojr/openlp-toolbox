# SongSync – community plugin for OpenLP 3.1.7 or a later 3.1.x

Keeps OpenLP song libraries on several computers in step through a SongSync server. Songs travel as
OpenLyrics XML.
It installs next to an official OpenLP build: you copy a folder, nothing in OpenLP is modified or rebuilt.

![What a sync received and sent](docs/log.png)

## Features

- Two-way sync of all songs, with one menu item or button.
- Look at each change you made before it is sent: send it, keep it for later, or undo it.
- When a song was changed on two computers, compare both versions and choose one, or keep both.
- Deleted songs are deleted everywhere, and can be brought back.
- Offers to sync when OpenLP starts and closes, only when there is something to sync.
- Sends the [verse order templates](../interactive-editor/README.md#verse-order-templates) of the Interactive Editor too.
- A [server of your own](server/README.md), with pages that show all songs, every change, and the computers that may sync.

**In this manual:** [Requirements](#requirements) · [Install](#install) · [Where to find it](#where-to-find-it) ·
[Settings](#settings) · [Sync step by step](#sync-step-by-step) · [Restore deleted songs](#restore-deleted-songs) ·
[The pages of the server](#the-pages-of-the-server) · [How syncing works](#how-syncing-works) · [Notes](#notes)

## Requirements

- OpenLP **3.1.7 or a later 3.1.x**. On any other version the plugin disables itself.
- The Songs plugin enabled.
- Uses only packages bundled with OpenLP (PyQt5, requests, SQLAlchemy, lxml, qtawesome) – nothing to
  `pip install`.
- A SongSync server: the [server](server/README.md) in this repository, or any server that implements the
  [protocol](#server-protocol-v1) below.

## Install

1. Install the plugin as described in [the main README](../README.md#install).
2. Start OpenLP. In *Settings > Configure OpenLP > SongSync*, enter a name for this computer, the server URL and the API
   token (see [Settings](#settings)). Wait for *Status* to show a green *Connected*.
3. Run *Tools > Sync Songs*, or press the sync button in the Songs toolbar.

## Where to find it

![Sync Songs and Restore Deleted Songs in the Tools menu](docs/menu.png)

| | Menu item | What it does |
|---|---|---|
| 1 | *Tools > Sync Songs* | [Syncs](#sync-step-by-step) the songs with the server. |
| 2 | *Tools > Restore Deleted Songs...* | [Brings back](#restore-deleted-songs) songs that were deleted on any computer. |

The button (1) in the toolbar of the songs does the same as *Sync Songs*:

![The sync button above the songs](docs/toolbar.png)

## Update

Run the newer Windows installer, or close OpenLP and copy the plugin's folder again, over the old one. Settings, the song UUIDs and
the sync position are kept, so the next sync carries on where the last one stopped.

## Uninstall

Untick SongSync in the Windows installer, or close OpenLP and delete the `contrib\plugins\songsync` folder. Its settings (`songsync/*`) stay in
OpenLP's configuration but are ignored. The plugin's own database (`<data folder>/songsync/`, which holds each
song's UUID) stays too; delete that folder as well to remove everything, but only if this computer will not sync
again: without it every song here gets a new UUID, and the next sync sends them all as new songs, duplicating
them on the server and the other computers.

## Settings

*Settings > Configure OpenLP > SongSync*:

![The settings of SongSync](docs/settings.png)

| | Setting | What it does |
|---|---------|--------------|
| 1 | **This computer** | The name the server and other computers show next to the songs this computer sends, such as Church, Home or Office. Left empty, the computer's host name is used. |
| 2 | **Server URL** | The SongSync server, such as `https://songs.example.org`. A plain `http://` address to a server outside this computer and the local network shows a warning: the token and the songs would cross the internet unencrypted. |
| 3 | **API token** | Sent with every request except `/health`, as `Authorization: Bearer <token>`. Either the server's shared token or this computer's own token from the server's admin pages (see [server/README.md](server/README.md#computer-tokens)). |
| 4 | **Status** | Whether the server is up and accepts the token, for the URL and token as typed (before they are saved). |
| 5 | **Last sync** | When this computer last synced. |
| 6 | **When OpenLP starts / closes** | The [checks when OpenLP starts and closes](#how-syncing-works). Both are on by default. |

*Status* is checked when the tab opens, about a second after you stop typing in the URL or token, and when you
press *Check*. The check runs in the background, so the settings stay usable while a server out of reach times
out (after 5 seconds). Hover over the status to see the error.

| Status | Meaning |
|--------|---------|
| 🟢 Connected | The server answers and accepts the API token. |
| 🟠 Server is up, API token rejected | The server answers `/health`, but refuses the token (HTTP 401 or 403). Check the token. |
| 🔴 Server not reachable | No answer, or not a SongSync server (for example `/health` is missing). Check the URL and that the server is running. |
| ⚪ No server URL set / Checking… | Nothing to check yet, or a check is under way. |

## Sync step by step

**1. Start.** Choose *Tools > Sync Songs* or press the sync button. You can also answer *Yes* when OpenLP starts and other
computers changed songs:

![The question when OpenLP starts](docs/on-start.png)

or *Sync* when you close OpenLP. *Cancel* keeps OpenLP open:

![The question when OpenLP closes](docs/on-close.png)

**2. Wait** while it receives the changes of the other computers:

![The progress of a sync](docs/progress.png)

**3. Review** what this computer is about to send. This window only opens when you changed something:

![Reviewing your changes](docs/review.png)

| | | What it does |
|---|---|---|
| 1 | **Change** | Whether the song is new, edited or deleted here. |
| 2 | **What to do** | For each song: send it (green arrow), don't send it yet (yellow clock), or discard the change (red arrow). The same icons after *All songs* choose for all of them. |
| 3 | **The two versions** | Of the selected song: the server's at the left, yours at the right. Changed lines are red and green. |
| 4 | **Send** | Does what you chose. |

**4. Read the result.** It lists each song that was received, sent or deleted, with the computer that changed it:

![What a sync received and sent](docs/log.png)

| | | What it does |
|---|---|---|
| 1 | **Tabs** | Show all songs, or only those received, sent or in conflict. |
| 2 | **The list** | What happened to each song. |
| 3 | **Copy Log** | Copies the list as text, such as for an e-mail. |
| 4 | **Resolve Conflicts...** | Only there when a song was changed on two computers. |

**5. Resolve conflicts**, if there are any:

![Choosing between two versions of a song](docs/conflict.png)

| | | What it does |
|---|---|---|
| 1 | **Conflict** | Which song it is, and how many there are. |
| 2 | **Church's version (this computer)** | Keeps yours, on every computer. |
| 3 | **Home's version** | Keeps the one of the other computer. |
| 4 | **Both, as two separate songs** | Keeps both, with the computer's name in the title of yours. |
| 5 | **Decide Later** | Changes nothing. The next sync asks again. |
| 6 | **Apply** | Does what you chose, at once. |

## Restore deleted songs

*Tools > Restore Deleted Songs...* lists the songs that were deleted on any computer. Select one or more (1) and press
*Restore* (2). They are back here at once, and on the other computers at their next sync.

![The songs that were deleted](docs/restore.png)

## The pages of the server

The [server in this repository](server/README.md) has pages for your browser, at the address of the server.

**Songs** has all songs, and which computer sent each last:

![The Songs page](docs/server-songs.png)

**Changes** has what each computer changed, newest first. Open an edited song to see its lines:

![The Changes page](docs/server-changes.png)

**Computers** gives each computer a token of its own, and takes it away again with *Revoke*, such as for a laptop that was
lost. It is at `/admin`, when the server has an [admin password](server/README.md#computer-tokens):

![The Computers page](docs/server-computers.png)

After *Add computer*, copy the token into *API token* in the settings of that computer. It is shown only once:

![The token of a new computer](docs/server-token.png)

## How syncing works

*Tools > Sync Songs*, or the sync button in the Songs toolbar, does a two-way sync:

1. **Pull.** Fetch every song the server changed since this install's last sync. New songs are imported;
   songs already here are updated in place.
2. **Review.** Show the songs added, edited or deleted here since the last sync, and choose what happens to each
   (see *Reviewing* below). Skipped when there are none.
3. **Push.** Send the songs you chose to send.

While it runs, a window shows what the sync is doing and how many songs it has handled. OpenLP cannot be used until
it is done, and apart from the review the sync cannot be cancelled.

The result window lists every song received, sent, deleted or restored, with the computer that changed it and
when, filtered by the *All*, *Received*, *Sent* and *Conflicts* tabs. *Copy Log* copies the list as text.
Besides conflicts it can show *Changed elsewhere meanwhile: next sync* (another computer pushed the song while
this sync ran, so this computer's change was not sent; the next sync fetches the other version and, if both
changed, shows the conflict) and *Could not import* (the server's OpenLyrics XML could not be read).

- **Identity.** Each song gets a UUID, stored in the plugin's own database
  (`<data folder>/songsync/songsync.sqlite`). OpenLP's song database is not altered. Songs with the same local
  id on two computers stay separate songs.
- **Verse order templates.** The [templates of the Interactive Editor](../interactive-editor/README.md#verse-order-templates)
  travel with their song, inside its XML, so any server can store them. Changing one is an edit of the song, with the
  same review and conflicts. A computer without the Interactive Editor keeps them for the others. Update SongSync to 0.6.0
  on every computer: an older version sends an edited song without its templates. Computers that have them already
  keep them, but others do not get them until the song is edited on one that has them.
- **Reviewing.** *Review Changes* lists what this computer is about to send. Select a song to compare the server's
  version (left) with this computer's (right). Choose with the icons next to each song, or for *All songs* with the
  buttons above the list, where a legend explains them; the chosen one is highlighted:
  - *Send* (green arrow, the default) sends the change to the server and so to the other computers.
  - *Don't send yet* (yellow clock) keeps the change on this computer only. The next sync asks again.
  - *Discard* (red undo arrow) undoes the change here: an edited song goes back to the server's version, a deleted
    song comes back, and a new song is deleted. This cannot be undone, so it asks for confirmation first.

  *Cancel* sends and discards nothing; what the server had for this computer has been received by then. A song in
  conflict is not in this list, see *Conflicts*. The first sync with a server, or with one that was reset, sends
  everything without a review.
- **Conflicts.** If a song was edited here and on another computer since the last sync, the sync leaves it
  alone and does not send it. *Resolve Conflicts…* shows both versions side by side (changed lines in red and
  green, unchanged verses folded) and lets you keep this computer's version, the other computer's, or both as
  two separate songs (this computer's copy is named "Title (this computer's name)", unless the title already
  ends that way; " (copy)" is added if that still matches the other version's title). Each choice is applied on
  the server straight away. *Decide Later* leaves the song as it is; the next sync shows the conflict again.
- **Deleting.** A song deleted here is deleted on the server, and on the other computers at their next sync
  (logged as "Deleted there, removed here"). If another computer edited the song meanwhile, it is a conflict:
  keep the song everywhere, or let it go. The server keeps each deleted song's last version, so
  *Tools > Restore Deleted Songs…* can bring it back: here at once, and on the other computers at their next
  sync. A server without deletion support (no `deletions` in `/health`'s `features`) is never sent deletions:
  there a deleted song stays deleted on this computer only.
- **When OpenLP starts and closes.** At startup the plugin asks the server whether other computers changed songs
  since the last sync and, if they did, offers to sync. When OpenLP is closed it also counts the songs added, edited
  or deleted here, and asks *Sync*, *Don't Sync* or *Cancel* (which keeps OpenLP open) before OpenLP's own questions.
  The check changes nothing, and the songs this computer sent itself do not count as changes. If the sync on closing
  leaves conflicts or failures, the log opens so they can be resolved first. Nothing is asked when there is nothing
  to sync, when no server is set, or when the server does not answer within 5 seconds. Both checks can be turned off
  in *Settings > Configure OpenLP > SongSync*.
- **Changing server.** Pointing the plugin at a different server URL starts that server from scratch:
  everything is pulled and pushed again, keeping the same UUIDs. The same happens when the server at the same
  URL was reset or replaced: before every sync the plugin checks the server's ID and latest revision
  (from `/health`).

## Server protocol (v1)

The plugin works with any server that implements its protocol. [server/API.md](server/API.md) describes the endpoints,
the rules for conflicts and deletions, and what a server must do to keep the songs safe. You are free to change the
[server](server/README.md) in this repository, or to write your own.

## Notes

- The API token is stored in plain text in OpenLP's settings (registry on Windows, ini file elsewhere).
- A server may refuse requests for a while with HTTP 429 (too many requests, or too many with a wrong token).
  The plugin reports the server's reason, as *Server not reachable* in the settings with the reason on hover.
- Use an `https://` server URL for anything beyond a local test: over `http://` the token and the songs travel
  unencrypted. The server in this repository speaks plain HTTP itself; on the internet, run it behind Caddy as
  described in [server/README.md](server/README.md#on-the-internet).
- The sync runs on the UI thread, which OpenLP's song database needs; only its requests to the server run on another
  thread, so the progress window keeps moving (each request times out after 30 s). The checks when OpenLP starts and
  closes run wholly on the UI thread and time out after 5 s. The settings *Status* check runs in the background.
- The plugin uses `qtawesome` for its icons, which OpenLP bundles.
- The plugin uses relative imports and must stay a self-contained folder.
- To test against a local server, see [server/README.md](server/README.md).

## Development

| Folder      | What it is                                                     |
|-------------|----------------------------------------------------------------|
| `songsync/` | The plugin. This folder is what gets copied into OpenLP.        |
| `server/`   | A Docker server implementing the sync protocol, for local tests or the internet. |
| `tests/`    | Tests, run against an OpenLP 3.1.7 checkout.                   |

Set up the environment and run the tests as described in [the main README](../README.md#development).

To try the plugin in a running OpenLP, copy `songsync` into the plugins folder and restart OpenLP.
OpenLP can also run from the checkout, with the same plugins folder:

```powershell
cd ..\.openlp; ..\.venv\Scripts\python run_openlp.py
```

Only one OpenLP can run at a time, so close any installed copy first.
