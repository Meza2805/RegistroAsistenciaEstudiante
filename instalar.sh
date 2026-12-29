#!/usr/bin/env bash
# Instalador de SPAE para Linux Mint / Ubuntu / Debian (instalación por usuario).
set -euo pipefail

ORIGEN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATOS="${XDG_DATA_HOME:-$HOME/.local/share}"
DESTINO="$DATOS/spae/app"
BIN="$HOME/.local/bin"
LANZADOR="$BIN/spae"
DESKTOP="$DATOS/applications/spae.desktop"

echo ">>> Instalando SPAE..."

# 1. Dependencias del sistema (Tkinter no viene instalado por defecto en Mint)
if ! command -v python3 >/dev/null 2>&1; then
    echo ">>> Error: python3 no está instalado." >&2
    exit 1
fi
if ! python3 -c "import tkinter" >/dev/null 2>&1; then
    echo ">>> Instalando python3-tk (se pedirá su contraseña)..."
    sudo apt-get update
    sudo apt-get install -y python3-tk
fi

# 2. Copiar la aplicación (la base de datos vive aparte, en $DATOS/spae)
rm -rf "$DESTINO"
mkdir -p "$DESTINO"
cp "$ORIGEN/main.py" "$ORIGEN/database.py" "$ORIGEN/version.py" "$DESTINO/"
cp -r "$ORIGEN/views" "$ORIGEN/assets" "$ORIGEN/cuaderno" "$ORIGEN/plantillas" "$DESTINO/"
find "$DESTINO" -name "__pycache__" -type d -prune -exec rm -rf {} +

# 3. Comando "spae" en la terminal
mkdir -p "$BIN"
cat > "$LANZADOR" <<EOF
#!/usr/bin/env bash
cd "$DESTINO" && exec python3 main.py "\$@"
EOF
chmod +x "$LANZADOR"

# 4. Acceso directo en el menú de aplicaciones
mkdir -p "$(dirname "$DESKTOP")"
cat > "$DESKTOP" <<EOF
[Desktop Entry]
Type=Application
Name=SPAE - Asistencia Estudiantil
Comment=Sistema Profesional de Asistencia Estudiantil
Exec=$LANZADOR
Icon=$DESTINO/assets/asistencia.png
Terminal=false
Categories=Education;Office;
StartupWMClass=Tk
EOF
chmod +x "$DESKTOP"
command -v update-desktop-database >/dev/null 2>&1 && \
    update-desktop-database "$(dirname "$DESKTOP")" >/dev/null 2>&1 || true

echo ">>> Listo. Busque \"SPAE\" en el menú o ejecute: spae"
echo ">>> Base de datos: $DATOS/spae/asistencia_escolar.db"
