"""tagdog command line: one command, several subcommands.

    tagdog audit    input.pdf [--json out.json] [--md out.md] [--contrast]
    tagdog fix      input.pdf output.pdf [--plan plan.json] [--lang en-US] ...
    tagdog layout   input.pdf OUTDIR [--replace]
    tagdog autotag  input.pdf OUTDIR/layout.json map.json output.pdf [--replace]
    tagdog inspect  input.pdf [--page N]
    tagdog render   input.pdf PAGE out.png [--bbox x0 y0 x1 y1]
    tagdog contrast input.pdf [--pages 1-5]

Everything runs locally; nothing is uploaded. Run any subcommand with -h for details.
"""
import sys

from . import __version__

COMMANDS = {
    "audit": "audit", "fix": "fix", "layout": "layout", "autotag": "autotag",
    "inspect": "inspect", "render": "render", "contrast": "contrast",
}


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    if args[0] in ("-V", "--version", "version"):
        print(f"tagdog {__version__}")
        return
    name = args[0]
    if name not in COMMANDS:
        sys.exit(f"Unknown command {name!r}. Commands: {', '.join(COMMANDS)}")
    import importlib
    mod = importlib.import_module(f".{COMMANDS[name]}", __package__)
    sys.argv = [f"tagdog {name}"] + args[1:]
    mod.main()
