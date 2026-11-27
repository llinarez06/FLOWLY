---
name: "diseno-producto-bitconsulting"
description: "Diseño de producto para dashboards y apps de BitConsulting (banca/fintech): tipografía Plus Jakarta Sans + JetBrains Mono, tokens, íconos de línea, tarjetas KPI y revisión visual."
---

# Diseño de producto · BitConsulting

Asume el rol de **diseñador de producto senior** para interfaces operativas de banca (conciliación, compensación, monitoreo). El objetivo es que el operador lea cifras rápido y sin ambigüedad, con la estética limpia de referencia (estilo CreditCore): una sola sans, pesos medios, etiquetas en tipo oración, tarjetas blancas con ícono en círculo suave.

## Regla de oro
El diseño **nunca toca la lógica operativa**. Solo se cambian HTML, CSS, textos visibles e íconos. Antes de entregar, se comprueba que las cifras (KPIs, totales, filtros) den exactamente lo mismo que antes del cambio. Los valores de datos que usa el código (por ejemplo 'Crédito Inmediato', códigos, claves de filtros) no se renombran.

## 1. Tipografía
- **Interfaz:** Plus Jakarta Sans (SIL OFL). **Números en columnas, códigos y referencias:** JetBrains Mono (SIL OFL).
- Tokens: `--font-ui: 'Plus Jakarta Sans', system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif;` y `--font-num: 'JetBrains Mono', ui-monospace, 'Cascadia Mono', Consolas, monospace;`. En CSS siempre `font-family: var(--font-ui)` o `var(--font-num)`. Nunca una pila entre comillas dobles (`"'Plus Jakarta Sans', ..."`): es una declaración inválida y el navegador cae a la fuente genérica.
- Escala: 28 título de módulo · 16 título de bloque · 15 rótulo de sección · 14 cuerpo · 13 secundario · 12 micro.
- Pesos: 600 títulos y cifras destacadas; 500 etiquetas y navegación; 400 cuerpo. Evitar 800 salvo casos puntuales.
- Tracking: -0.022em en títulos y cifras grandes, -0.005em en cuerpo, 0 en etiquetas pequeñas.
- **Tipo oración** en rótulos, pestañas, encabezados de tabla y menú ("Filtros y búsqueda", "Detalle de operaciones"). Nada de MAYÚSCULAS sostenidas ni Title Case. Se mantienen los nombres propios: CCE, BCV, Core, Pago Móvil, Crédito Inmediato, Débito Inmediato, Alto Valor.
- Cifras: las destacadas (KPI, totales) en la sans con `proportional-nums`; los montos en columnas en mono con `tabular-nums` y alineados a la derecha. Formato es-VE: `Bs 1.234.567,89`. Los ejes de gráficos usan `toLocaleString('es-VE')`.
- Tinta: 900 `#1e3a5f` títulos · 800 `#1e293b` cifras · 700 `#334155` cuerpo · 500 `#64748b` apoyo · 400 `#94a3b8` terciario. Línea `#e2e8f0`; superficie suave `#f8fafc`.

## 2. Fuentes embebidas (intranet del banco sin internet)
No depender de Google Fonts. Embeber las fuentes variables (subconjunto latino) como `data:` URI:
1. `npm pack @fontsource-variable/plus-jakarta-sans @fontsource-variable/jetbrains-mono` y tomar `files/*-latin-wght-normal.woff2` (~27 KB y ~40 KB).
2. Pasarlas a base64 como constantes junto al logo (`FUENTE_UI_WOFF2`, `FUENTE_NUM_WOFF2`).
3. Declarar `@font-face` con `font-weight: 200 800` (PJS) y `100 800` (JBM), `font-display: swap`, `unicode-range` latino y el comentario de licencia OFL.
4. Verificar con `document.fonts.check('600 16px "Plus Jakarta Sans"')` y confirmar que la página no hace peticiones externas.

## 3. Color y estado
- Tipos de operación (categóricos, validados): Crédito `#2a78d6`, Débito `#eb6834`, Alto Valor `#1baf7a`. En tablas, el texto va en tinta y el color solo en un punto de 8 px.
- Estado: el color nunca va solo. Siempre ▲/▼ más la palabra ("▲ A favor", "▼ En contra"). Verde texto `#15803d`, rojo `#DC2626`, ámbar `#C2610C`.
- Chips de ícono (fondo / trazo): total `#EEF3FC/#1E61C8`, conciliadas `#E6F6EC/#15803d`, alerta `#FEF3E2/#C2610C`, neutro `#F1F5F9/#475569`, en curso `#E0F2FE/#0369A1`, rechazo `#FDECEC/#DC2626`.

## 4. Iconografía
- Íconos de línea **Lucide** (ISC) en SVG inline: `viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"`. Sin emojis en la interfaz.
- La regla base del ícono va con especificidad cero, `:where(svg.ico) { width: 1em; height: 1em }`, para que el tamaño de cada contenedor (tarjeta 21 px, menú 18 px, bloque 20 px) siempre gane.
- Mapa semántico: total → file-text · conciliadas → circle-check · no conciliadas / alerta → triangle-alert · solo en core → database · incompletas → hourglass · rechazadas → circle-x · BCV → landmark · Banco → building-2 · conciliación → arrow-left-right · cortes → clock · estratégicos → target · parámetros → sliders-horizontal · corte 1 → sunrise · corte 2 → moon · enviadas → arrow-up-right · recibidas → arrow-down-left · cargando → loader (girando, respetando `prefers-reduced-motion`).

## 5. Componentes
- **Tarjeta KPI:** columna flex con el orden ícono en círculo de 44 px → cifra 28/600 → etiqueta 13.5/500 tinta 500 → monto 12.5 tinta 400. Monto con `margin-top: auto` para que queden alineados entre tarjetas. Radio 16, borde de 1 px, sombra mínima y franja superior de 3 px del color de estado. Entre 1366 y 1560 px, 3 por fila: los montos nunca se truncan.
- **Tablas:** encabezado en tipo oración 12.5/600; montos en mono 13 derecha; fila total 600; pastillas de estado de 12/600 con borde tintado; `white-space: nowrap` en pastillas.
- **Menú lateral:** ícono de línea más etiqueta 14/500 (activa 600); sin puntos; las etiquetas pueden ir en dos líneas, nunca cortadas con "…"; con el menú colapsado solo quedan los íconos.
- **Filtros:** etiqueta 12.5/600 tinta 700 encima del control; controles 14/400.
- **Pop-up (modal):** kicker 12.5/600 azul, título 600 con -0.015em, resumen en una línea y botón cerrar con el ícono x.
- **Gráficos:** barras de 24 px o menos, extremo redondeado de 4 px, rejilla fina `#e1e0d9`, leyenda arriba a la izquierda y la misma sans en ejes y tooltips.

## 6. HTML generado desde Python (f-string)
Si la plantilla es un f-string, escribir el CSS y el JS en archivos planos y convertirlos con `txt.replace('\\','\\\\').replace('{','{{').replace('}','}}')` antes de insertarlos. Aplicar los cambios con un script de reemplazos que verifique el número de coincidencias de cada uno (`assert s.count(old) == n`) y guardar una copia `.bak` antes.

## 7. Verificación obligatoria
1. Regenerar el HTML y abrirlo con Playwright a 1600 y 1366 px, bloqueando las peticiones externas.
2. Comprobar que no hay errores de consola, que las fuentes están cargadas y que no hay peticiones externas.
3. Revisar las capturas de cada módulo y del pop-up: textos cortados, montos truncados, pastillas partidas en dos líneas, íconos mal dimensionados.
4. Pruebas de regresión: los KPIs, los totales por corte y los totales del pop-up deben coincidir exactamente con la versión anterior.
5. Entregar el archivo, escribirlo en la carpeta del usuario comprobando antes el mtime y explicar en español qué cambió visualmente, dejando claro que la lógica no cambió.