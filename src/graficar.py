"""Página de evolución histórica del pago por viaje por corredor (dashboard.html).

Complementa el boletín mensual: el boletín cuenta qué pasó este mes; esta página
muestra la trayectoria completa de cada corredor frente al mercado.

Entradas:
    data/procesado/fletes_*.parquet    extractos del RNDC (los mismos de calcular.py)
    data/externo/ipc.xlsx              variaciones mensuales del IPC (DANE), opcional
Salida:
    dashboard.html y img/*.png en la raíz, para GitHub Pages.

Sin el archivo del IPC, o si el IPC no cubre el último mes de fletes, la página
se genera en pesos corrientes y lo dice. Nunca se completa un mes de IPC faltante.

Uso:
    python src/graficar.py
"""

import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import calcular                                   # noqa: E402
from reportar import nombre_municipio             # noqa: E402

RUTA_IPC = Path("data/externo/ipc.xlsx")
FIN_EPISODIO_2024 = "2025-01-01"   # fin del salto asociado al ACPM y al paro de 2024 (DECISIONS.md)
MESES_BASE = 3                     # base del índice = promedio de los primeros 3 meses

# Corredores cuya serie se corta desde un mes por un cambio probable en la forma
# de declarar el valor pagado (ver DECISIONS.md). Clave: corredor; valor: primer mes dudoso.
CORREDORES_EN_REVISION = {
    "NOBSA BOYACA → BOGOTA BOGOTA D. C.": "2026-08",
}

AZUL = "#2a78d6"
GRIS = "#9a9890"
TINTA = "#222222"
TINTA_SUAVE = "#666666"
REJILLA = "#e6e4de"

TILDES = {"Bogota": "Bogotá", "Medellin": "Medellín", "Itagui": "Itagüí",
          "Tocancipa": "Tocancipá", "Cucuta": "Cúcuta", "Ibague": "Ibagué",
          "Popayan": "Popayán", "Bolivar": "Bolívar"}

MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
         "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
         "noviembre": 11, "diciembre": 12}
MES_CORTO = ["ene.", "feb.", "mar.", "abr.", "may.", "jun.", "jul.", "ago.",
             "sep.", "oct.", "nov.", "dic."]


# ── utilidades de formato ────────────────────────────────────────
def es_num(x, dec=0):
    """Número con formato colombiano: 1.234,5"""
    s = f"{x:,.{dec}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def pct(x):
    return f"{'+' if x > 0 else ''}{es_num(x)}%"


def mes_txt(t):
    return f"{MES_CORTO[t.month - 1]} {t.year}"


def nombre(corredor):
    o, d = [nombre_municipio(p) for p in corredor.split(" → ")]
    return f"{TILDES.get(o, o)} → {TILDES.get(d, d)}"


# ── IPC ──────────────────────────────────────────────────────────
def cargar_ipc(ruta=RUTA_IPC):
    """Índice mensual del IPC (pd.Series indexada por periodo) o None si no hay archivo.

    Lee el anexo del DANE "Variaciones porcentuales (IPC)": busca una tabla con los
    meses en filas (enero…diciembre) y los años en columnas, de variación MENSUAL,
    y encadena las variaciones en un índice. También acepta un CSV con columnas
    periodo (AAAA-MM) e indice.
    """
    if not ruta.exists():
        csv = ruta.with_suffix(".csv")
        if not csv.exists():
            return None
        d = pd.read_csv(csv)
        return pd.Series(d["indice"].values, index=pd.to_datetime(d["periodo"] + "-01"))

    for hoja, df in pd.read_excel(ruta, sheet_name=None, header=None).items():
        serie = _tabla_mensual(df)
        if serie is not None:
            return serie
    raise RuntimeError(f"No encontré la tabla de variación mensual en {ruta}. "
                       "¿Es el anexo 'Variaciones porcentuales (IPC)' del DANE?")


def _tabla_mensual(df):
    """Busca un bloque meses × años; prefiere el que está bajo un título con 'mensual'."""
    texto = df.fillna("").astype(str).apply(lambda c: c.str.strip().str.lower())
    for i in range(len(df)):
        fila = pd.to_numeric(df.iloc[i], errors="coerce")
        anios = fila[(fila >= 2000) & (fila <= 2100) & (fila == fila.round())]
        if len(anios) < 5:
            continue
        # el bloque debe ser de variación mensual: mirar las filas de encima
        encima = " ".join(texto.iloc[max(0, i - 6):i + 1].values.ravel())
        if "mensual" not in encima:
            continue
        registros = []
        for j in range(i + 1, min(i + 14, len(df))):
            etiqueta = next((v for v in texto.iloc[j] if v in MESES), None)
            if etiqueta is None:
                continue
            for col, anio in anios.items():
                v = pd.to_numeric(str(df.iat[j, col]).replace(",", "."), errors="coerce")
                if pd.notna(v):
                    registros.append((pd.Timestamp(int(anio), MESES[etiqueta], 1), float(v)))
        if len(registros) >= 24:
            var = pd.Series(dict(registros)).sort_index()
            return 100 * (1 + var / 100).cumprod()
    return None


# ── datos ────────────────────────────────────────────────────────
def preparar():
    f = calcular.filtrar(calcular.cargar("data/procesado"))
    panel, pago_viaje, viajes, ton_viaje, livianos = calcular.construir_panel(f)
    var_viaje = np.log(pago_viaje).diff().dropna(how="all")
    var_carga = np.log(ton_viaje).diff()
    cols, _, _ = calcular.seleccionar(var_viaje, var_carga)

    factor = var_viaje[cols].median(axis=1)          # el mismo factor del boletín
    mercado = pd.concat([pd.Series([0.0], index=[pago_viaje.index[0]]), factor]).cumsum()
    mercado = np.exp(mercado)

    pago = pago_viaje[cols].copy()
    for c, desde in CORREDORES_EN_REVISION.items():
        if c in pago:
            pago.loc[pago.index >= pd.Timestamp(f"{desde}-01"), c] = np.nan

    orden = viajes[cols].sum().sort_values(ascending=False).index.tolist()
    return pago[orden], mercado, panel[orden], viajes[orden]


def indexar(serie):
    return 100 * serie / serie.iloc[:MESES_BASE].mean()


# ── gráficos ─────────────────────────────────────────────────────
def estilo(ax):
    for lado in ("top", "right", "left"):
        ax.spines[lado].set_visible(False)
    ax.spines["bottom"].set_color(REJILLA)
    ax.grid(axis="y", color=REJILLA, linewidth=0.8)
    ax.tick_params(colors=TINTA_SUAVE, labelsize=8, length=0)
    ax.set_axisbelow(True)


def grafico_mercado(mercado_nom, mercado_real, salida):
    fig, ax = plt.subplots(figsize=(8, 3.6))
    estilo(ax)
    x = mercado_nom.index
    ax.axhline(100, color=GRIS, linewidth=0.8, linestyle=":")
    color_nom = GRIS if mercado_real is not None else AZUL
    ax.plot(x, indexar(mercado_nom), color=color_nom, linewidth=2)
    ax.annotate(f"Pesos corrientes  {pct(indexar(mercado_nom).iloc[-1] - 100)}",
                (x[-1], indexar(mercado_nom).iloc[-1]), xytext=(6, 0),
                textcoords="offset points", va="center", fontsize=9, color=TINTA_SUAVE)
    if mercado_real is not None:
        ax.plot(x, indexar(mercado_real), color=AZUL, linewidth=2)
        ax.annotate(f"Descontada la inflación  {pct(indexar(mercado_real).iloc[-1] - 100)}",
                    (x[-1], indexar(mercado_real).iloc[-1]), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=9, color=TINTA)
    ax.set_xlim(x[0], x[-1])
    ax.xaxis.set_major_locator(matplotlib.dates.MonthLocator(bymonth=(1, 7)))
    ax.xaxis.set_major_formatter(plt.FuncFormatter(
        lambda v, _: mes_txt(matplotlib.dates.num2date(v))))
    fig.subplots_adjust(left=0.06, right=0.70, top=0.95, bottom=0.12)
    fig.savefig(salida, dpi=200)
    plt.close(fig)


def grafico_corredores(pago, mercado, salida, real):
    n = pago.shape[1]
    ncol = 4
    nfil = int(np.ceil(n / ncol))
    fig, ejes = plt.subplots(nfil, ncol, figsize=(12, 2.55 * nfil), sharex=True, sharey=True)
    ejes = ejes.ravel()
    mer = indexar(mercado)
    x = pago.index
    for ax, c in zip(ejes, pago.columns):
        estilo(ax)
        serie = pago[c]
        idx = 100 * serie / serie.iloc[:MESES_BASE].mean()
        ax.axhline(100, color=GRIS, linewidth=0.6, linestyle=":")
        ax.plot(x, mer, color=GRIS, linewidth=1.4)
        ax.plot(x, idx, color=AZUL, linewidth=2)
        ultimo = serie.dropna()
        cambio = idx.dropna().iloc[-MESES_BASE:].mean() - 100
        sub = f"${es_num(ultimo.iloc[-1] / 1e6, 1)} M por viaje · {pct(cambio)}"
        if c in CORREDORES_EN_REVISION:
            sub = f"${es_num(ultimo.iloc[-1] / 1e6, 1)} M por viaje en {mes_txt(ultimo.index[-1])}"
        ax.set_title(nombre(c), loc="left", fontsize=10, color=TINTA, pad=16, fontweight="bold")
        ax.text(0, 1.02, sub, transform=ax.transAxes, fontsize=8.5, color=TINTA_SUAVE)
        if c in CORREDORES_EN_REVISION:
            ax.text(0.98, 0.92, f"En revisión desde {mes_txt(ultimo.index[-1] + pd.DateOffset(months=1))}",
                    transform=ax.transAxes, ha="right", va="top", fontsize=8, color=TINTA_SUAVE,
                    style="italic")
    for ax in ejes[n:]:
        ax.set_visible(False)
    for ax in ejes[:n]:
        ax.xaxis.set_major_locator(matplotlib.dates.YearLocator())
        ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%Y"))
        ax.tick_params(labelbottom=True)
    fig.subplots_adjust(left=0.04, right=0.99, top=0.95, bottom=0.04, hspace=0.75, wspace=0.12)
    fig.savefig(salida, dpi=200)
    plt.close(fig)


# ── página ───────────────────────────────────────────────────────
def main():
    pago, mercado, tonkm, viajes = preparar()
    ultimo = pago.index[-1]
    ipc = cargar_ipc()
    nota_ipc = ""
    if ipc is None:
        nota_ipc = ("Las cifras están en pesos corrientes: falta el archivo del IPC "
                    f"({RUTA_IPC}).")
    elif ultimo not in ipc.index or pago.index[0] not in ipc.index:
        nota_ipc = (f"Las cifras están en pesos corrientes: el IPC disponible no cubre "
                    f"{mes_txt(ultimo)}. Actualizar {RUTA_IPC}.")
        ipc = None
    real = ipc is not None

    if real:
        deflactor = ipc.reindex(pago.index) / ipc.loc[ultimo]   # pesos de ultimo mes
        pago_g = pago.div(deflactor, axis=0)
        mercado_real = mercado / deflactor.values
    else:
        pago_g, mercado_real = pago, None

    Path("img").mkdir(exist_ok=True)
    grafico_mercado(mercado, mercado_real, "img/mercado.png")
    grafico_corredores(pago_g, mercado_real if real else mercado, "img/corredores.png", real)

    episodio = ""
    corte = pd.Timestamp(FIN_EPISODIO_2024)
    serie_ep = indexar(mercado_real if real else mercado)
    if corte in serie_ep.index and ultimo > corte:
        hasta = serie_ep.loc[corte] - 100
        desde = 100 * (serie_ep.iloc[-1] / serie_ep.loc[corte] - 1)
        episodio = (f"El aumento no fue gradual: {pct(hasta)} ocurrió entre {mes_txt(pago.index[0])} "
                    f"y {mes_txt(corte)}, con saltos en septiembre y diciembre de 2024 "
                    f"(ver notas). Desde {mes_txt(corte)} el cambio es de {pct(desde)}"
                    f"{', descontada la inflación' if real else ''}. Por eso el cambio acumulado "
                    "depende sobre todo de ese episodio y no describe una tendencia.")

    unidad = (f"en pesos de {mes_txt(ultimo)}, descontada la inflación" if real
              else "en pesos corrientes")
    filas = []
    for c in pago.columns:
        s = pago[c].dropna()
        nom = 100 * (s.iloc[-MESES_BASE:].mean() / s.iloc[:MESES_BASE].mean() - 1)
        if real:
            sr = pago_g[c].dropna()
            rea = 100 * (sr.iloc[-MESES_BASE:].mean() / sr.iloc[:MESES_BASE].mean() - 1)
            col_real = f"<td>{pct(rea)}</td>"
        else:
            col_real = ""
        revision = c in CORREDORES_EN_REVISION
        nivel = ("en revisión" if revision
                 else f"${es_num(tonkm.loc[ultimo, c])}")
        filas.append(
            f"<tr><td>{nombre(c)}{' *' if revision else ''}</td>"
            f"<td>${es_num(s.iloc[-1] / 1e6, 2)} M{f' ({mes_txt(s.index[-1])})' if revision else ''}</td>"
            f"<td>{pct(nom)}</td>{col_real}"
            f"<td>{nivel}</td><td>{es_num(viajes[c].sum())}</td></tr>")
    th_real = "<th>Cambio descontada la inflación</th>" if real else ""
    hoy = datetime.now(ZoneInfo("America/Bogota")).date()
    inicio = pago.index[0]

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Evolución de fletes por corredor</title>
<style>
  :root {{ --tinta: #222; --suave: #666; --borde: #ddd; --fondo: #fff; --cabecera: #f4f4f4; }}
  body {{ max-width: 980px; margin: 2rem auto; padding: 0 1rem; background: var(--fondo);
          font-family: system-ui, -apple-system, sans-serif; line-height: 1.5; color: var(--tinta); }}
  h1 {{ font-size: 1.5rem; margin-bottom: .2rem; }}
  h2 {{ font-size: 1.15rem; margin-top: 2.2rem; }}
  .sub {{ color: var(--suave); margin-top: 0; }}
  img {{ width: 100%; height: auto; }}
  .leyenda {{ font-size: .9rem; color: var(--suave); }}
  .leyenda b.azul {{ color: {AZUL}; }} .leyenda b.gris {{ color: {GRIS}; }}
  .tabla {{ overflow-x: auto; }}
  table {{ border-collapse: collapse; width: 100%; margin: 1rem 0; font-size: .92rem; }}
  th, td {{ border: 1px solid var(--borde); padding: 6px 10px; text-align: right; white-space: nowrap; }}
  th:first-child, td:first-child {{ text-align: left; }}
  th {{ background: var(--cabecera); white-space: normal; vertical-align: bottom; }}
  .nota {{ font-size: .88rem; color: var(--suave); }}
  .aviso {{ background: #fff6e0; padding: .6rem .9rem; border-radius: 6px; }}
</style>
</head>
<body>
<p><a href="index.html">← Boletín del mes</a></p>
<h1>Evolución del pago por viaje por corredor</h1>
<p class="sub">Carga pesada por carretera en Colombia, {mes_txt(inicio)} a {mes_txt(ultimo)}.
Fuente: RNDC (Ministerio de Transporte){', IPC (DANE)' if real else ''}. Actualizado el {hoy}.</p>
{f'<p class="aviso">{nota_ipc}</p>' if nota_ipc else ''}

<h2>El mercado en conjunto</h2>
<p>Índice del pago por viaje del conjunto de corredores (promedio de {mes_txt(inicio)} a
{mes_txt(inicio + pd.DateOffset(months=MESES_BASE - 1))} = 100).
{'La diferencia entre las dos líneas es la inflación del período.' if real else ''}</p>
{f'<p>{episodio}</p>' if episodio else ''}
<img src="img/mercado.png" alt="Índice del pago por viaje del mercado{' en pesos corrientes y descontada la inflación' if real else ''}">

<h2>Cada corredor frente al mercado</h2>
<p class="leyenda"><b class="azul">Azul</b>: el corredor. <b class="gris">Gris</b>: el mercado.
Índices {unidad}, con la misma base y la misma escala en todos los paneles.
Encima de cada panel: el pago por viaje del último mes y el cambio acumulado
(promedio de los últimos {MESES_BASE} meses frente a los primeros {MESES_BASE}).
Ordenados por número de viajes.</p>
<img src="img/corredores.png" alt="Pequeños múltiplos del índice del pago por viaje de cada corredor frente al mercado">

<h2>Tabla de corredores</h2>
<div class="tabla"><table>
<tr><th>Corredor</th><th>Pago por viaje, {mes_txt(ultimo)}</th><th>Cambio en pesos corrientes</th>{th_real}
<th>Costo por tonelada-km, {mes_txt(ultimo)}</th><th>Viajes en el período</th></tr>
{''.join(filas)}
</table></div>

<h2>Notas</h2>
<ul class="nota">
<li>Viajes en tractocamión de carga seca, con valor declarado, en rutas de más de 200 km.
Se excluyen los contenedores vacíos (son reposicionamientos, no fletes con carga) y los corredores
cuya carga por viaje varía tanto que el pago no es comparable.</li>
<li>El pago por viaje es la medida del precio del flete. El costo por tonelada-km sirve para
comparar niveles entre corredores, pero se mueve también cuando cambia la carga de los camiones.</li>
<li>El índice de un corredor también se mueve cuando cambia el tipo de mercancía que transporta.
Un cambio grande merece revisarse antes de leerse como un cambio de precio.</li>
<li>* Nobsa → Bogotá: desde agosto de 2026 los valores declarados caen a una fracción del nivel
previo con la misma mercancía, carga y vehículo, por debajo de lo que cuesta operar el viaje.
Es probable un cambio en la forma de declarar el valor; la serie se corta mientras se verifica.</li>
<li>Episodio de 2024: los saltos del pago por viaje en septiembre y diciembre de 2024 coinciden con
las dos alzas de $400 por galón del ACPM (7 de septiembre y 1 de diciembre) pactadas para levantar el
paro camionero. El combustible solo explica una parte: cada alza subió el ACPM cerca de 4%, y el pago por
viaje subió 9% y 6% en esos meses. El mismo acuerdo comprometió al Gobierno a reforzar el piso de costos
del SICE-TAC y su control, lo que puede haber subido los fletes pagados, los fletes declarados o ambos.
Hipótesis en verificación.</li>
{'<li>Inflación: IPC total nacional del DANE. Los pesos se expresan al nivel de precios del último mes.</li>' if real else ''}
</ul>
<p class="nota"><a href="https://github.com/carlos-osorio/monitor-fletes">Metodología y código</a></p>
</body>
</html>"""
    Path("dashboard.html").write_text(html, encoding="utf-8")
    print(f"dashboard.html escrito ({pago.shape[1]} corredores, "
          f"{'descontada la inflación' if real else 'pesos corrientes'}).")


if __name__ == "__main__":
    main()
