# monitor-fletes

Índice mensual de fletes de transporte terrestre de carga en Colombia,
por tonelada-kilómetro y por corredor, construido con datos abiertos del
Registro Nacional de Despachos de Carga (RNDC).

Módulo terrestre de observatorio logístico.

## Estado
En construcción (v1). Ver [DECISIONS.md](DECISIONS.md) para el contrato y
las decisiones de diseño.

## Fuente
RNDC – Ministerio de Transporte. Ingesta mensual manual desde el portal
público.

## Ciclo mensual
1. Descargar el extracto del RNDC del portal del Ministerio de Transporte (manual).
2. Correr `notebooks/00_ingesta_mensual.ipynb` en Colab: convierte a parquet y lo sube a
   `data/procesado/`.
3. Eso dispara el workflow **Ciclo mensual** (`.github/workflows/ciclo.yml`), que intenta
   bajar el IPC del DANE (`src/descargar_ipc.py`), corre `calcular`, `reportar`,
   `graficar` y `revisar`, y abre una propuesta (pull request) `ciclo/AAAA-MM` con el
   boletín, la página de evolución y una ayuda de revisión.
4. Revisar la propuesta. Si el titular es correcto pero incompleto, crear en esa rama
   `contexto/AAAA-MM.md`; si su primera línea es `Titular: ...`, reemplaza el titular
   automático. El workflow **Contexto del boletín** regenera el boletín en la misma rama.
   Si el IPC no se pudo bajar, subir en esa rama el anexo del DANE
   `anex-IPC-Variacion-<mes><año>.xlsx` (con **Variacion** en el nombre) como
   `data/externo/ipc.xlsx`.
5. Aprobar (Merge): GitHub Pages publica el boletín y la página.

Para correrlo a mano: pestaña Actions → Ciclo mensual → Run workflow. En local:
```
python src/calcular.py && python src/reportar.py && python src/graficar.py && python src/revisar.py
```
