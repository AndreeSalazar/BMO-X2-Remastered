#!/bin/sh
# BMO-X2_R: actualizacion local, sin instalacion ni push.
(
  cd LABORATORIO/QEMU || exit 1
  if test -f SQGrafo/sync.py; then
    python -B SQGrafo/sync.py --quiet || echo 'SQGrafo pendiente de sincronizar' >&2
  fi
)
if command -v powershell.exe >/dev/null 2>&1 && test -f LABORATORIO/GESTION/sincronizar-explorer.ps1; then
  powershell.exe -NoLogo -NoProfile -NonInteractive -File LABORATORIO/GESTION/sincronizar-explorer.ps1 >/dev/null || echo 'Vista Explorer pendiente; revisar gestion' >&2
fi
exit 0
