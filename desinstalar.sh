#!/usr/bin/env bash
# Desinstala SPAE. Conserva la base de datos salvo que se use --purgar.
set -euo pipefail

DATOS="${XDG_DATA_HOME:-$HOME/.local/share}"

rm -rf "$DATOS/spae/app"
rm -f "$HOME/.local/bin/spae" "$DATOS/applications/spae.desktop"

if [[ "${1:-}" == "--purgar" ]]; then
    rm -rf "$DATOS/spae"
    echo ">>> SPAE y su base de datos fueron eliminados."
else
    echo ">>> SPAE desinstalado. Base de datos conservada en: $DATOS/spae/"
    echo ">>> (Use --purgar para borrarla también.)"
fi
