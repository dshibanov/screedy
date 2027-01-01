# screedy

A small screenshot editor for Linux/X11. Run it, the screen is captured, and you
get an iPhone-style editor to crop, draw, save or copy. It can also open existing
pictures.

![screedy editor](docs/editor.png)

| Button | Key | What it does |
|---|---|---|
| ✕ | `Esc` | Discard the screenshot; nothing is written to disk |
| Folder | `B`, `Ctrl+O` | Browse folders and pictures, starting where screenshots are saved. Click one to edit it |
| Pencil | `D`, `P`, `H` | Draw with a pen or highlighter, six colors, undo with `Ctrl+Z` |
| T | `T` | Click the picture and type. `Enter` finishes, `Shift+Enter` adds a line, `Esc` drops the text |
| Share | `Ctrl+C` | Copy the picture to the clipboard |
| ✓ | `Enter`, `Ctrl+S` | Save a PNG and close |

To crop, drag the corner or edge handles. Drag inside the frame to move it.

## Install

Needs [`maim`](https://github.com/naelstrof/maim), `xclip` and
[`uv`](https://docs.astral.sh/uv/).

```sh
git clone https://github.com/dshibanov/screedy
cd screedy
uv tool install .
```

## Usage

```
screedy                   # capture the screen and edit it
screedy picture.png       # edit an existing image
screedy --delay 3         # wait 3 seconds before capturing
screedy -d ~/shots        # save somewhere else
```

✓ always saves a new file, so the picture you opened is not changed. Edits to a
picture are kept while you switch to another, until you close screedy.

Saved files go to `~/Pictures/screenshots` by default.

## Hotkey: PrtSc

XMonad (`xmonad.hs`, in your key bindings, in place of any other `PrtSc` binding):

```haskell
, ((0, xK_Print), spawn "$HOME/.local/bin/screedy")
```

Any other window manager: bind the command `screedy` to the key you like.

## Development

```sh
uv run pytest
```

## License

MIT
