# tagdog

**Sniffs out PDF/UA failures and fixes them.**

`tagdog` audits, auto-tags and repairs PDF accessibility (PDF/UA-1, with
WCAG contrast and bookmark checks) on your own machine. It's the engine
behind the Tagdog plugin for Claude, and works on its own from the command
line.

```bash
pip install tagdog
tagdog audit report.pdf --md audit.md
tagdog fix report.pdf report_accessible.pdf --lang en-US
```

## Commands

| Command | What it does |
|---|---|
| `tagdog audit` | Checks the machine-checkable PDF/UA rules, mapped to Matterhorn Protocol checkpoints; `--contrast` adds WCAG colour contrast |
| `tagdog fix` | Repairs metadata, title, language, tab order, link text, table scope and Headers/IDs, bookmarks, dangling tags; applies a JSON fix plan for judgment calls |
| `tagdog layout` | Reads an untagged PDF's layout and drafts a tag map with page overlays |
| `tagdog autotag` | Applies a tag map, building a complete structure tree |
| `tagdog inspect` | Prints the tag tree with text, for review |
| `tagdog render` | Renders a page or region to PNG |
| `tagdog contrast` | WCAG 1.4.3 contrast check |

Run any command with `-h` for its options.

## Data and privacy

Everything runs locally. tagdog reads your PDF and writes new files; it makes
no network connections and never modifies the input. Output files keep their
original Producer and Creator and carry no tool name.

## Development

```bash
pip install -e ".[test]"
python tests/run_tests.py
```

MIT licence.
