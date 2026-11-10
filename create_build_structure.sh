#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="${1:-docu_assistant}"

mkdir -p \
  "$PROJECT_ROOT/installer/lx/spec" \
  "$PROJECT_ROOT/installer/lx/deb/DEBIAN" \
  "$PROJECT_ROOT/installer/lx/deb/usr/local/bin" \
  "$PROJECT_ROOT/installer/lx/deb/usr/share/applications" \
  "$PROJECT_ROOT/installer/lx/deb/usr/share/icons/hicolor/256x256/apps" \
  "$PROJECT_ROOT/installer/lx/deb/usr/share/icons/hicolor/64x64/apps" \
  "$PROJECT_ROOT/installer/lx/deb/opt" \
  "$PROJECT_ROOT/installer/lx/build" \
  "$PROJECT_ROOT/installer/lx/dist" \
  "$PROJECT_ROOT/installer/lx/artifacts" \
  "$PROJECT_ROOT/installer/lx/scripts" \
  "$PROJECT_ROOT/installer/win/spec" \
  "$PROJECT_ROOT/installer/win/iss" \
  "$PROJECT_ROOT/installer/win/build" \
  "$PROJECT_ROOT/installer/win/dist" \
  "$PROJECT_ROOT/installer/win/artifacts" \
  "$PROJECT_ROOT/installer/win/scripts"

touch \
  "$PROJECT_ROOT/.gitignore" \
  "$PROJECT_ROOT/installer/lx/spec/docu_assistant.spec" \
  "$PROJECT_ROOT/installer/lx/deb/DEBIAN/control" \
  "$PROJECT_ROOT/installer/lx/scripts/build_linux.sh" \
  "$PROJECT_ROOT/installer/win/spec/docu_assistant.spec" \
  "$PROJECT_ROOT/installer/win/iss/docu-assistant.iss" \
  "$PROJECT_ROOT/installer/win/scripts/build_win.bat"

chmod +x "$PROJECT_ROOT/installer/lx/scripts/build_linux.sh"

cat <<'EOF' > "$PROJECT_ROOT/.gitignore"
__pycache__/
*.pyc
*.pyo
*.pyd
*.log
.venv/
venv/

installer/lx/build/
installer/lx/dist/
installer/lx/artifacts/

installer/win/build/
installer/win/dist/
installer/win/artifacts/
EOF

echo "Struktur wurde unter '$PROJECT_ROOT' erstellt."
