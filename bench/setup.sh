#!/usr/bin/env bash
# Fetch the reference validator and test data into bench/.cache (not committed).
#   - veraPDF CLI (installed headless from Maven Central; needs Java 11+)
#   - veraPDF validation profiles (PDF/UA-1, PDF/UA-2, WCAG 2.2, WTPDF)
#   - veraPDF test corpus, PDF/UA-1 and PDF/UA-2 folders (labelled pass/fail files)
#   - optional real-world sample from the pdf.js test suite (REAL=200 bench/setup.sh)
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
C="$HERE/.cache"; mkdir -p "$C"
VER="${VERAPDF_VERSION:-1.30.4}"

if [ ! -x "$C/verapdf/verapdf" ]; then
  echo "Installing veraPDF $VER"
  curl -sSfL -o "$C/verapdf.zip" "https://repo1.maven.org/maven2/org/verapdf/apps/installer/$VER/installer-$VER-installer.zip"
  (cd "$C" && unzip -oq verapdf.zip)
  cat > "$C/auto.xml" <<XML
<?xml version="1.0" encoding="UTF-8" standalone="no"?>
<AutomatedInstallation langpack="eng">
<com.izforge.izpack.panels.htmlhello.HTMLHelloPanel id="welcome"/>
<com.izforge.izpack.panels.target.TargetPanel id="install_dir"><installpath>$C/verapdf</installpath></com.izforge.izpack.panels.target.TargetPanel>
<com.izforge.izpack.panels.packs.PacksPanel id="sdk_pack_select">
<pack index="0" name="veraPDF GUI" selected="true"/>
<pack index="1" name="veraPDF Mac and *nix Scripts" selected="true"/>
<pack index="2" name="veraPDF Validation model" selected="false"/>
<pack index="3" name="veraPDF Documentation" selected="false"/>
<pack index="4" name="veraPDF Sample Plugins" selected="false"/>
</com.izforge.izpack.panels.packs.PacksPanel>
<com.izforge.izpack.panels.install.InstallPanel id="install"/>
<com.izforge.izpack.panels.finish.FinishPanel id="finish"/>
</AutomatedInstallation>
XML
  java -jar "$C/verapdf-greenfield-$VER/verapdf-izpack-installer-$VER.jar" "$C/auto.xml" >/dev/null
fi
"$C/verapdf/verapdf" --version 2>/dev/null | head -1

[ -d "$C/profiles" ] || git clone -q --depth 1 https://github.com/veraPDF/veraPDF-validation-profiles.git "$C/profiles"
if [ ! -d "$C/corpus" ]; then
  git clone -q --depth 1 --filter=blob:none --sparse https://github.com/veraPDF/veraPDF-corpus.git "$C/corpus"
  git -C "$C/corpus" sparse-checkout set "PDF_UA-1" "PDF_UA-2"
fi
echo "corpus: $(find "$C/corpus/PDF_UA-1" -name '*.pdf' | wc -l) UA-1 files, $(find "$C/corpus/PDF_UA-2" -name '*.pdf' | wc -l) UA-2 files"

REAL="${REAL:-0}"
if [ "$REAL" -gt 0 ] && [ ! -d "$C/real" ]; then
  echo "Fetching $REAL real-world PDFs from the pdf.js test suite"
  git clone -q --depth 1 --filter=blob:none --no-checkout https://github.com/mozilla/pdf.js.git "$C/pdfjs"
  mkdir -p "$C/real"
  git -C "$C/pdfjs" ls-tree -r --name-only HEAD test/pdfs | grep -E '\.pdf$' | shuf -n "$REAL" --random-source=<(yes) |
  while read -r p; do
    f="$C/real/$(basename "$p")"
    curl -sf --max-time 20 -o "$f" "https://raw.githubusercontent.com/mozilla/pdf.js/master/$p" || { rm -f "$f"; continue; }
    sz=$(stat -c %s "$f")
    if [ "$sz" -lt 8000 ] || [ "$sz" -gt 2000000 ] || ! head -c 5 "$f" | grep -q '%PDF'; then rm -f "$f"; fi
  done
  echo "real-world sample: $(ls "$C/real" | wc -l) files"
fi
