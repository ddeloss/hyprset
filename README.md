# hyprset

A small native GTK4/Libadwaita GUI for editing Hyprland settings, so you don't
have to remember config keys or hand-edit files. Built specifically for
**CachyOS's Lua-based Hyprland config** (the `cachyos-hypr-noctalia` package
layout), not the classic `key = value` `.conf` format most other Hyprland
config GUIs assume.

## Compatibility

hyprset targets Hyprland's **native Lua config support** — config files that
call `hl.config({...})`, `hl.bind(...)`, `hl.monitor({...})`, etc., rather than
the classic `keyword = value` syntax.

- **Tested against**: Hyprland `0.56.2`, `hyprlang 0.6.8`, on CachyOS with the
  `cachyos-hypr-noctalia` package (config at `~/.config/hypr/hyprland.lua`
  which `require()`s files under `~/.config/hypr/config/*.lua`).
- **Expected to work on**: any Hyprland build with Lua config support enabled
  and a similar multi-file layout (`decorations.lua`, `inputs.lua`,
  `animations.lua`, `binds.lua`, `monitors.lua`, `workspaces.lua`,
  `variables.lua`).
- **Will not work on**: Hyprland configured the classic way (a single
  `hyprland.conf` with `bind = ...` / `general { ... }` syntax). There's no
  Lua to parse there — this app has nothing to do.

If your `~/.config/hypr/hyprland.lua` doesn't exist, or doesn't `require()` a
`config/` directory with files matching the names above, hyprset isn't built
for your setup.

## Requirements

- Python 3
- PyGObject with GTK4 and Libadwaita ≥ 1.5 (needs `Adw.AlertDialog`,
  `Adw.SwitchRow` — all present by default on CachyOS/most modern distros;
  tested against `libadwaita 1.9.3`)
- `hyprctl` on `PATH` (ships with Hyprland) — used to apply changes live and
  to read live monitor state

No Python packages need installing; everything is system PyGObject.

## Install

Nothing to build — it's a plain Python package. Just clone or copy this
directory:

```bash
git clone <this-repo> ~/src/hyprset   # or copy the folder however you like
```

Optionally add it to your application launcher (rofi/wofi/Noctalia's
launcher/etc.) — this fills in wherever you actually cloned it, so run it from
inside the checkout:

```bash
./scripts/install_launcher.sh
```

## Run

```bash
./run.sh
```

or directly:

```bash
python3 -m hyprset.main
```

## What it edits

| Section | File | What you can change |
|---|---|---|
| Look & Feel | `decorations.lua` | Gaps, border size, rounding, opacity, blur |
| Animations | `animations.lua` | Enable/speed per animation (curves untouched) |
| Input | `inputs.lua` | Pointer accel profile, sensitivity, touchpad natural scroll |
| Display | `monitors.lua` + `variables.lua` + live `hyprctl` | Scale for every connected monitor, with a live preview and keep/revert prompt. A monitor with no config block yet can be added with one click — see "Multi-monitor" below |
| Keybinds | `binds.lua` | Remap a curated set of common shortcuts (terminal, browser, close window, screenshots, etc.); everything else is listed read-only |
| Workspaces | `workspaces.lua` + `variables.lua` | Workspace→monitor rules, default/persistent flags, workspace count |

Not covered: keybind actions (only the trigger key is editable, never what it
does), new workspace numbers beyond what's already templated in your config,
colors, and window rules. These stay manual-edit.

## Multi-monitor (untested)

The Display page loops over every monitor `hyprctl monitors -j` reports, so
more than one shows up automatically. Matching each one to a block in
`monitors.lua` works like this:

1. A block with an exact output name/identifier match (e.g.
   `variables.lua` has `MONITOR2 = "HDMI-A-1"` and a block uses
   `output = MONITOR2`) is claimed by that specific monitor.
2. A block left as a wildcard (`output = MONITOR1` where `MONITOR1 = ""`)
   claims exactly **one** remaining unmatched monitor — never more than one,
   even if several monitors are connected. Earlier this app incorrectly let
   a single wildcard block match *every* connected monitor at once, which
   would have silently pointed edits at the wrong output; that's fixed.
3. Any monitor still unmatched gets an **Add to Config** button instead of a
   scale picker. Clicking it claims a free `MONITOR1`/`MONITOR2`/`MONITOR3`
   slot in `variables.lua`, points it at that monitor's real output name, and
   appends a matching `hl.monitor({...})` block to `monitors.lua` using the
   monitor's current live mode/position/scale — nothing changes on screen,
   it just makes the existing behavior explicit in the config so the normal
   scale picker (with the keep/revert flow) becomes available for it.

**This machine only has one physical display**, so the matching and
add-to-config logic is only verified with synthetic data — a fake second
monitor name fed straight into the matching/add functions in
`scripts/selftest.py` (`check_multi_monitor`), never real `hyprctl` output
from actual second hardware. The single-monitor path (everything else in
this app) has been exercised against the real config and a real `hyprctl
reload`. If you try this with a real second monitor, it's worth opening
`monitors.lua` and `variables.lua` afterward to sanity-check what got written
before relying on it — the usual backup-on-first-write safety net still
applies either way.

## How it works, briefly

There's no dependency on a real Lua interpreter. [`lua_table.py`](hyprset/lua_table.py)
is a small hand-written parser for just the Lua subset these files actually
use (table literals, string concatenation, function calls, scalars) that
tracks the exact byte offsets of every value. Edits replace only that value's
span in the original text — comments, formatting, and everything else in the
file are left untouched.

## Safety

- Every change is staged in memory; nothing touches disk until you click
  **Apply**.
- The first time a file is written, it's copied to `<file>.hyprset.bak`
  (never overwritten afterward) — untouched by any later Apply, so it's
  always your pre-hyprset original.
- The Keybinds page has its own **Restore defaults** button that reloads from
  that backup.
- Applying runs `hyprctl reload` and reports success/failure in a toast.
- The Display page changes your monitor's scale *live* via `hyprctl eval`
  before writing anything, then asks you to **Keep** or **Revert** — if you
  don't respond within 15 seconds it reverts automatically, so a bad scale
  can't strand you looking at an unreadable screen.

## Development

```bash
python3 scripts/selftest.py
```

Runs the parser against your real config files (read-only checks) plus a set
of edits against scratch copies, asserting the results re-parse correctly.
Run this after touching `lua_table.py`, `config_files.py`, or `binds.py`. Its
`check_multi_monitor` test is the one exception to "real config files" — it
fabricates a second monitor name since this machine doesn't have one; see
"Multi-monitor" above.

`scripts/preview_page.py <display|keybinds|workspaces>` opens a single page
standalone, useful for iterating on layout without navigating the sidebar.
