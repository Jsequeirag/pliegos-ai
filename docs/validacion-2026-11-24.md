# Validación de la lista del 24/11/2026

Ejecución local del 28/11/2026 con `python pipeline.py --fecha 2026-11-24 --paso ingest` y
`--paso filtrar --sin-ia` (modo `auto`: ZIP de noviembre + feed vivo de 643 y 1044; menores 1143 solo contados).

## Cifras
- Ingesta: ~19.700 licitaciones en la ventana 21/11–28/11 (0 entradas ilegibles, 0 errores).
- Candidatas del 24/11 (alguna publicación o actualización ese día): **3.861**.
- Reglas: 16 incluir, 4 dudosas, 3.841 descartar. Sin IA, las 4 dudosas se incluyen (principio V) → **20 incluidas**.
- Descartes con señal TI (hoja Descartes): **84** (45 por importe ≥ 70.000 €, 36 solo rectificación ese día,
  2 solo anuncio previo, 1 con fecha aproximada).
- Contratos menores TI < 70.000 € publicados el 24/11 (S4, feed 1143, solo conteo): **79**.

## Incluidas (sin IA)
| Expediente | Importe sin IVA | Título | Motivo |
|---|---|---|---|
| S-04790-2026 | 2.434,30 € | Londres - Linea Internet Fibra y Firewall Protección de Red | CPV TI: 48732000 |
| 0098-26 | 8.420,50 € | Contratación de las licencias de software de servidor para el backup y | CPV TI: 48000000 |
| PR-2027-50 | 14.235,80 € | Servei de prestació de treballs tècnics de gestió documental especiali | CPV TI: 72512000 |
| LIC_000014/2026 | 15.185,56 € | Subministrament d´equipament informàtic i llicència d´Autocad LT. | CPV TI: 72268000, 48000000 |
| 2026/EA15/00002788 | 16.800,00 € | EA0414 Asistencia técnica de apoyo logístico y distribución de materia | modo sin IA: dudosa incluida por principio V |
| 26/ANT/59252 | 21.098,00 € | Suministro final de la licencia Signals ChemDraw University Edition Me | CPV TI: 48000000 |
| 2611MS04 | 22.000,00 € | Renovar per un any més la subscripció de les llicències de RedHat actu | CPV TI: 48700000 |
| 310/26 | 23.170,00 € | Suministro de Licencias DocuWare y bolsa de horas para actuaciones téc | CPV TI: 48218000 |
| 2026000129/SERV/HAC | 25.200,00 € | Servicio de mantenimiento del sistema de control de presencia y de las | CPV TI: 72500000, 72267000, 72200000 |
| CONMIX-0310/2026 | 28.181,76 € | L’objecte del contracte és el subministrament d’un sistema de digitali | CPV TI: 72212220, 48983000, 72420000, 72200000 |
| 300/2026/00590 | 28.820,96 € | Contrato de suministro de una plataforma para la gestión de clubs de l | modo sin IA: dudosa incluida por principio V |
| PcPG/2026/829652 | 29.040,00 € | AMT-2027-0009: Contratación del suministro de las suscripciones del so | CPV TI: 48000000 |
| 34/2026 | 31.405,69 € | Suministro de material informático, equipamiento electrónico y electro | modo sin IA: dudosa incluida por principio V |
| 914787/26 | 32.793,00 € | Contracte administratiu de subministrament consistent en la subscripci | CPV TI: 48000000 |
| 2026CONTRA000112 | 33.600,00 € | La  adquisición de tres licencias de Autodesk Architecture, Engineerin | CPV TI: 48321000 |
| 2026/CO_SSUM/0046 | 44.628,09 € | Renovación soporte y mantenimiento de 10 licencias perpetuas CA-PLEX | CPV TI: 48218000 |
| 962/2026 | 45.700,00 € | Servicios de mantenimiento de equipos y aplicaciones informáticas | modo sin IA: dudosa incluida por principio V |
| 8004330008-2026-0011604 | 57.600,00 € | L’objecte d’aquest contracte és el subministrament de la plataforma GL | CPV TI: 48331000 |
| 006_26001719 | 57.953,80 € | Les prestacions consisteixen en el servei d’oficina tècnica especialit | CPV TI: 72220000 |
| 2026-065 | 60.450,00 € | Contrato mixto de suministro en modalidad SAAS de la aplicación de ges | CPV TI: 48450000, 48900000, 48000000 |

## Revisión a mano y ajustes aplicados (T028)
1. **"Alquiler de plataformas elevadoras"** entraba: la negativa no casaba en plural. Palabras clave y negativas
   admiten ahora plural (-s/-es) en cada palabra.
2. **"Sistema de megafonía"** (CPV 48952000) y **acceso a internet** (CPV 72411000) entraban como software: nueva lista
   `filtro.cpv_no_ti` → se tratan como hardware/telecom (dudosas con palabra clave, si no descarte con señal TI).
3. **Ruido en Descartes**: había 520 descartes "con señal TI", casi todos licitaciones TI que el 24/11 solo tuvieron una
   adjudicación u otra actualización. Ahora solo van a Descartes los descartes con sentido para el día (importe,
   anulación, rectificación o anuncio previo del día, negativa o clasificador).
4. Casos límite que se mantienen por recall: "Línea Internet Fibra y Firewall" (CPV 48732000, software de seguridad),
   "Subministrament d'equipament informàtic i llicència d'Autocad" (mixto con licencia).

## Lectura de pliegos por el agente (29/11/2026)
Sin clave de API, Claude Code hizo el papel de Haiku (dudosas) y Sonnet (pliegos) sobre las páginas exportadas con
`--paso exportar-agente`; `--paso importar-agente` lo valida con el mismo validador de citas.
- **Dudosas**: 2026/EA15/00002788 (apoyo logístico) y 34/2026 (material informático y electrodomésticos) → descartadas;
  300/2026/00590 (plataforma de gestión de clubs) y 962/2026 → incluidas.
- **Excluidas tras leer el pliego**: S-04790-2026 (línea de fibra con firewall, telecom) y 962/2026 (mantenimiento de
  equipos físicos). Quedan en el resultado marcadas como excluidas, con su motivo.
- **Resultado**: 16 licitaciones TI; 15 con los 4 bloques del pliego y **0 citas sin verificar**. El validador
  rechazó en la primera pasada una baja temeraria parafraseada y dos citas del objeto poco literales; se corrigieron
  con el texto exacto.
- **PcPG/2026/829652 (AMTEGA)**: los pliegos están en contratosdegalicia.gal tras un reCAPTCHA; no se sortea. Se
  muestran los datos del anuncio y el enlace para descargarlos a mano.
- Dos PCAP (6284, 6369) son plantillas genéricas que remiten a anexos no publicados: los campos que no constan quedan
  vacíos y el cierre sale del anuncio, marcado «(anuncio)».

## Revisión final (03/12/2026)
Se repasó la lista contra el enunciado con un recuento aparte (sin usar el código del proyecto) y una descarga nueva de
PLACSP. Las cifras de esta sección sustituyen a las anteriores.
- **Recuento**: 575 licitaciones con primer anuncio (DOC_CN) del 24/11, todas en la base de datos. La descarga nueva no
  trae licitaciones nuevas ni cambios en las incluidas. Se leyeron los títulos de los 269 descartes < 70.000 € y se
  buscaron señales en los pliegos de los dudosos.
- **Añadida 2026-02** (Mobility Lab, 42.000 €): faltaba porque el título solo dice «entorno digital». El PPT pide
  desarrollar y mantener la web y el cuadro de características lleva los CPV 72413000 y 72421000. Nuevas palabras
  clave: «web» y «entorno digital» (es/ca/eu/gl).
- **Vuelve 962/2026** (Parlamento Vasco, 45.700 €): se había excluido por ser sobre todo hardware, pero el PPT se titula
  «mantenimiento hardware y servicios software» y el PCAP lleva el CPV 72267100. Ante la duda se incluye (principio V).
- **Sigue fuera S-04790-2026** (línea de fibra: telecomunicaciones).
- **Fichas completadas** con el cuadro de características o la carátula, que iban en un anexo: 26/ANT/59252 y 310/26.
- **Fórmulas** que en el PDF son una imagen o salen partidas: transcritas mirando la página y señaladas en «cómo se
  calcula» u observaciones (300/2026/00590, 914787/26, 006_26001719, 8004330008, 0098-26, PcPG/2026/829652, 2026-02).
- **PcPG/2026/829652 (AMTEGA)**: los pliegos se descargaron a mano de la ficha oficial; ya tiene los 4 bloques.
- **Cierre**: si el pliego solo da un plazo («15 días desde…»), se muestra delante la fecha exacta del anuncio.
- **Resultado**: 18 incluidas, las 18 con los pliegos leídos, 1 excluida, 87 descartes, 0 datos sin verificar. Las 228
  citas se comprobaron también con un programa aparte: 228 coinciden con la página citada (±1).

## Pendiente
- **Contraste manual contra el buscador de PLACSP** (fecha de publicación 24/11/2026, CPV 72/48, cualquier tipo de
  contrato): lo hace una persona; anotar aquí las diferencias.
