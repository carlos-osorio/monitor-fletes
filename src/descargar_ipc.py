"""Intenta bajar del DANE el anexo más reciente de variaciones del IPC.

Prueba los meses desde el actual hacia atrás con la dirección habitual del DANE:
    https://www.dane.gov.co/files/operaciones/IPC/<mes><año>/anex-IPC-Variacion-<mes><año>.xlsx
Reemplaza data/externo/ipc.xlsx solo si el archivo nuevo se puede leer y cubre más meses
que el actual. Si nada funciona, deja el archivo como estaba: la página sale en pesos
corrientes y la revisión mensual lo avisa. Nunca falla el ciclo.

Uso:
    python src/descargar_ipc.py
"""

import sys
import tempfile
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from graficar import RUTA_IPC, cargar_ipc     # noqa: E402

MES_DANE = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
URL = "https://www.dane.gov.co/files/operaciones/IPC/{c}/anex-IPC-Variacion-{c}.xlsx"


def candidatos(hoy, n=4):
    a, m = hoy.year, hoy.month
    for _ in range(n):
        yield f"{MES_DANE[m - 1]}{a}"
        m -= 1
        if m == 0:
            a, m = a - 1, 12


def main():
    actual = cargar_ipc() if RUTA_IPC.exists() else None
    ultimo_actual = actual.index[-1] if actual is not None else None
    print(f"IPC actual: hasta {ultimo_actual:%Y-%m}" if ultimo_actual is not None else "IPC actual: ninguno")

    for c in candidatos(date.today()):
        url = URL.format(c=c)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (monitor-fletes)"})
            with urllib.request.urlopen(req, timeout=60) as r:
                contenido = r.read()
        except Exception as e:                      # 404, bloqueo, red: probar el mes anterior
            print(f"  {c}: no disponible ({e.__class__.__name__})")
            continue
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            tmp.write(contenido)
        try:
            nuevo = cargar_ipc(Path(tmp.name))
        except Exception as e:
            print(f"  {c}: descargado pero no se pudo leer ({e})")
            continue
        if ultimo_actual is not None and nuevo.index[-1] <= ultimo_actual:
            print(f"  {c}: no trae meses nuevos; se conserva el archivo actual")
            return
        RUTA_IPC.parent.mkdir(parents=True, exist_ok=True)
        RUTA_IPC.write_bytes(contenido)
        print(f"  {c}: IPC actualizado hasta {nuevo.index[-1]:%Y-%m}")
        return
    print("No se pudo descargar el IPC; se conserva el archivo actual.")


if __name__ == "__main__":
    main()
