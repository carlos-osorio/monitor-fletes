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
1. Ingesta del RNDC con `notebooks/00_ingesta_mensual.ipynb` (extracto en `data/procesado/`).
2. IPC del DANE: descargar el anexo "Variaciones porcentuales (IPC)" de la
   [página técnica del IPC](https://www.dane.gov.co/index.php/estadisticas-por-tema/precios-y-costos/indice-de-precios-al-consumidor-ipc/ipc-informacion-tecnica)
   y reemplazar `data/externo/ipc.xlsx`. Sin este paso, la página de evolución sale en pesos corrientes.
3. Generar las salidas:
   ```
   python src/calcular.py
   python src/reportar.py
   python src/graficar.py
   ```
   Producen el boletín (`reports/`, `index.html`) y la página de evolución
   (`dashboard.html`, `img/`).
