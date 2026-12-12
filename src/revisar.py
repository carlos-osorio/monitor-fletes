"""Ayuda de revisión del boletín mensual (cuerpo de la propuesta de publicación).

Automatiza las verificaciones que antes se hacían a mano antes de publicar:
  1. el titular y por qué el sistema lo eligió;
  2. para cada corredor destacado, cuánto del cambio es mezcla de mercancías y
     cuánto es precio dentro de cada mercancía;
  3. corredores con valores fuera de rango (posible cambio en la forma de declarar);
  4. el estado de los corredores en revisión;
  5. corredores que entran o salen del top 20;
  6. si el IPC cubre el mes.

No decide nada: entrega la evidencia. Uso:
    python src/revisar.py [salida.md]
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import calcular                                                    # noqa: E402
import reportar                                                    # noqa: E402
from graficar import RUTA_IPC, cargar_ipc, nombre                  # noqa: E402

TONKM_BAJO = 0.5       # $/ton-km por debajo de la mitad de la mediana del mes: revisar
SALTO_SIN_CARGA = 25   # % de cambio del pago por viaje con carga casi igual (<5%): revisar


def pct(x):
    return f"{'+' if x > 0 else ''}{x:.1f}%".replace(".", ",")


def millones(x):
    return f"${x / 1e6:.2f} M".replace(".", ",")


def descomponer(f, corredor, m0, m1):
    """Cambio del pago por viaje entre m0 y m1: mezcla, precio por mercancía y resto."""
    d = f[(f.corredor == corredor) & f.MES.isin([m0, m1])].copy()
    d["merc"] = d.MERCANCIA.fillna("(sin dato)").str.strip()
    g = d.groupby(["MES", "merc"]).agg(v=("VIAJESTOTALES", "sum"),
                                       p=("VALORESPAGADOS", "sum"),
                                       kg=("KILOGRAMOS", "sum"))
    a, b = g.loc[m0], g.loc[m1]
    pv0, pv1 = a.p.sum() / a.v.sum(), b.p.sum() / b.v.sum()
    j = a.join(b, lsuffix="0", rsuffix="1", how="inner")
    s1 = j.v1 / j.v1.sum()
    mezcla = (s1 * j.p0 / j.v0).sum()          # mezcla nueva a precios viejos
    comunes = (s1 * j.p1 / j.v1).sum()         # mezcla nueva a precios nuevos
    t = pd.DataFrame({
        "viajes_antes": a.v, "viajes_ahora": b.v,
        "pago_antes": a.p / a.v, "pago_ahora": b.p / b.v,
        "carga_ahora": b.kg / b.v / 1000,
    })
    t["cambio"] = 100 * (t.pago_ahora / t.pago_antes - 1)
    t["peso"] = t.viajes_antes.fillna(0) + t.viajes_ahora.fillna(0)
    return {
        "pv0": pv0, "pv1": pv1, "viajes0": a.v.sum(), "viajes1": b.v.sum(),
        "total": 100 * (pv1 / pv0 - 1),
        "mezcla": 100 * (mezcla / pv0 - 1),
        "precio": 100 * (comunes / mezcla - 1),
        "resto": 100 * (pv1 / comunes - 1),
        "tabla": t.sort_values("peso", ascending=False).head(6),
    }


def main(salida=None):
    indice = sorted(Path("data").glob("indice_*.json"))[-1]
    r = json.loads(indice.read_text())
    mes = r["mes_analizado"]
    m1 = int(mes.replace("-", ""))
    m0 = int((pd.Timestamp(f"{mes}-01") - pd.DateOffset(months=1)).strftime("%Y%m"))
    corredores = r["corredores"]
    factor = r["factor_comun_pct"]
    f = calcular.filtrar(calcular.cargar("data/procesado"))

    md = [f"## Revisión del boletín {mes}", "",
          "Esta propuesta la generó el ciclo automático. **Nada se publica hasta que se apruebe (Merge).**", "",
          f"**Titular propuesto:** {reportar.titular(factor, corredores)}", "",
          f"**Mercado:** factor común del pago por viaje {pct(factor)}.", ""]

    # 1-2. Corredores destacados y su descomposición
    destacados = [c for c, d in corredores.items()
                  if abs(d["residuo_pct"]) >= reportar.UMBRAL_DESTACAR
                  and d["viajes"] >= reportar.VIAJES_MINIMOS_TITULAR
                  and d.get("densidad", 99) >= reportar.DENSIDAD_TITULAR]
    destacados.sort(key=lambda c: abs(corredores[c]["residuo_pct"]), reverse=True)
    md += ["### Corredores destacados: ¿precio o mezcla?", ""]
    if not destacados:
        md += ["Ningún corredor se separa del mercado lo suficiente para el titular.", ""]
    for c in destacados:
        x = descomponer(f, c, m0, m1)
        md += [f"**{nombre(c)}**: pago por viaje de {millones(x['pv0'])} a {millones(x['pv1'])} "
               f"({pct(x['total'])}); viajes de {x['viajes0']:,.0f} a {x['viajes1']:,.0f}.", "",
               "| Componente | Cambio |", "|---|---:|",
               f"| Cambio de mezcla de mercancías | {pct(x['mezcla'])} |",
               f"| Precio dentro de cada mercancía | {pct(x['precio'])} |",
               f"| Mercancías que aparecen o desaparecen | {pct(x['resto'])} |", "",
               "| Mercancía | Viajes antes | Viajes ahora | Pago antes | Pago ahora | Cambio | Carga ahora |",
               "|---|---:|---:|---:|---:|---:|---:|"]
        for merc, t in x["tabla"].iterrows():
            md.append(f"| {merc[:90]} | {t.viajes_antes:,.0f} | {t.viajes_ahora:,.0f} | "
                      f"{millones(t.pago_antes) if pd.notna(t.pago_antes) else '—'} | "
                      f"{millones(t.pago_ahora) if pd.notna(t.pago_ahora) else '—'} | "
                      f"{pct(t.cambio) if pd.notna(t.cambio) else '—'} | "
                      f"{t.carga_ahora:.1f} t |".replace("nan t", "—"))
        md += ["", "*Leer así:* si la mezcla explica buena parte del cambio, o si una sola mercancía "
               "concentra la caída o el alza, el titular es correcto pero incompleto: conviene un "
               "contexto.", ""]

    # 3. Valores fuera de rango
    tonkm = pd.Series({c: d["flete_ton_km"] for c, d in corredores.items()})
    raros = []
    for c, d in corredores.items():
        if d["flete_ton_km"] < TONKM_BAJO * tonkm.median():
            raros.append(f"- {nombre(c)}: ${d['flete_ton_km']:,.0f}/ton-km, menos de la mitad "
                         f"de la mediana del mes (${tonkm.median():,.0f}).")
        if abs(d["variacion_viaje_pct"]) >= SALTO_SIN_CARGA and abs(d["variacion_carga_pct"]) < 5:
            raros.append(f"- {nombre(c)}: el pago por viaje cambió {pct(d['variacion_viaje_pct'])} "
                         f"con la carga casi igual ({pct(d['variacion_carga_pct'])}).")
    md += ["### Valores fuera de rango", ""]
    md += raros + [""] if raros else ["Ninguno.", ""]
    if raros:
        md += ["Si un corredor repite esto varios meses, considerar agregarlo a "
               "`CORREDORES_EN_REVISION` en `src/calcular.py`.", ""]

    # 4. Corredores en revisión
    revision = r.get("corredores_en_revision", {})
    if revision:
        md += ["### Corredores en revisión", ""]
        _, pago_viaje, _, _, _ = calcular.construir_panel(f)
        for c, d in revision.items():
            desde = pd.Timestamp(f"{d['desde']}-01")
            antes = pago_viaje.loc[pago_viaje.index < desde, c].tail(3).mean()
            ahora = pago_viaje[c].iloc[-1]
            md.append(f"- {nombre(c)} (desde {d['desde']}): pago por viaje {millones(ahora)}, "
                      f"{100 * ahora / antes:.0f}% del nivel previo ({millones(antes)}). "
                      "Si vuelve cerca del 100% varios meses, se puede sacar de la lista.")
        md.append("")

    # 5. Cambios en el top 20
    previo = Path("data") / f"indice_{m0}.json"
    if not previo.exists():
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            calcular.main(f"{str(m0)[:4]}-{str(m0)[4:]}")
    if previo.exists():
        rp = json.loads(previo.read_text())
        antes = set(rp["corredores"]) | set(rp.get("corredores_en_revision", {}))
        ahora = set(corredores) | set(revision)
        entran, salen = ahora - antes, antes - ahora
        if entran or salen:
            md += ["### Cambios en los corredores comparados", ""]
            md += [f"- Entra: {nombre(c)}" for c in sorted(entran)]
            md += [f"- Sale: {nombre(c)}" for c in sorted(salen)] + [""]

    # 6. IPC
    ipc = cargar_ipc() if RUTA_IPC.exists() else None
    mes_ts = pd.Timestamp(f"{mes}-01")
    if ipc is not None and mes_ts in ipc.index:
        md += ["### IPC", "", f"Cubre hasta {ipc.index[-1]:%Y-%m}: la página sale descontada la inflación.", ""]
    else:
        hasta = f"llega hasta {ipc.index[-1]:%Y-%m}" if ipc is not None else "no existe"
        md += ["### IPC", "",
               f"⚠️ El IPC {hasta} y no cubre {mes}: la página sale en pesos corrientes. "
               "Subir a mano el anexo `anex-IPC-Variacion-<mes><año>.xlsx` del DANE como "
               "`data/externo/ipc.xlsx` en esta rama.", ""]

    md += ["### Antes de aprobar", "",
           "- [ ] El titular se sostiene con la descomposición de arriba.",
           f"- [ ] Si no, crear `contexto/{mes}.md` en esta rama (el ciclo regenera el boletín solo).",
           "- [ ] Los valores fuera de rango están explicados o no afectan el titular.",
           "- [ ] Revisar `reports/` y `dashboard.html` en la pestaña *Files changed*."]

    texto = "\n".join(md)
    if salida:
        Path(salida).write_text(texto, encoding="utf-8")
    print(texto)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
