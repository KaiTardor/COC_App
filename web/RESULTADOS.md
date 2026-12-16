# Resultados · publicador analítico local

**Decisión:** avanzar en fase 3 con Static Assets como camino principal. El prototipo íntegro cabe a escala actual, pero **su reparto de búsqueda y rankings no está listo para producción**. Reservar un Worker de lectura para el caso en que el índice estático refinado siga sin alcanzar el presupuesto móvil. Las mediciones no justifican usarlo para fichas, historial, cobertura ni consultas analíticas.

## Paquetes y presupuesto

Mediciones en WSL con Python 3.12.3, DuckDB 2.0.1, PyArrow 26.0.1, pandas 3.1.2. Los tamaños comprimidos son la suma de **gzip nivel 6 por archivo**, sin cabeceras, TLS ni caché. Los archivos empaquetados son JSON; no se publican copias `.gz` como assets adicionales. Los tiempos dependen del paralelismo local y no son tiempos de Cloudflare Builds.

| Snapshot local fijado | Filas Gold | Archivos | JSON (bytes) | gzip (bytes) | Generación |
|---|---:|---:|---:|---:|---:|
| PRO `20261208T052129Z-fa47f3f0` | 5.686.777 | 9.442 | 755.222.343 | 210.150.544 | 178 s |
| PRO anterior `20261208T021449Z-ea04aa91` | 5.644.254 | 9.442 | 748.857.213 | 209.180.089 | 176 s |
| DEV `20261206T175618Z-49a848df` | 2.787.143 | 8.528 | 388.406.367 | 93.726.550 | 88 s |

El par PRO tiene **18.885 archivos** con puntero, **1.504.079.703 B JSON / 419.330.774 B gzip**; con una reserva de 200 archivos para frontend y bundles anteriores son **19.085**, con **915** de margen. Cada proyecto DEV/PRO lleva su propio presupuesto; para dos DEV del tamaño medido serían **17.257** con puntero y reserva (proyección, no un segundo empaquetado DEV). El asset PRO más grande ocupa **1,73 MiB sin comprimir**, por debajo del límite de 25 MiB. El inicio de datos (`current.json` + manifiesto + `global.json`) suma **823 B gzip**; no mide JS, fuentes, imágenes ni la futura vista previa de ranking de la portada. Preparar esa vista previa separadamente evitaría descargar un fragmento pesado al entrar.

| Familia PRO | Archivos | JSON / gzip, MiB aprox. | p95 / máximo gzip por archivo |
|---|---:|---:|---:|
| Inicial y cobertura (sin inventario ni puntero) | 3 | 0,22 / 0,02 | 18 / 18 KiB |
| Búsqueda: clanes y jugadores | 4.990 | 241 / 102 | 57 / 149 KiB |
| Fichas de clan y jugador | 1.024 | 43 / 23 | ≈40 / 42 KiB |
| Historial de clanes | 1.024 | 22 / 8 | 14 / 23 KiB |
| Participaciones de jugadores | 1.024 | 322 / 39 | 42 / 45 KiB |
| Detalle de ataque | 1.024 | 69 / 21 | 24 / 26 KiB |
| Selectores y candidatos de ranking | 352 | 22 / 8 | ver desglose abajo |
| Inventario de integridad | 1 | 1,25 / 0,46 | ≈472 / 472 KiB |

En las visitas de ficha PRO verificadas, **cabecera + participaciones** son como máximo unos **82 KiB gzip de datos**, usando la suma de los máximos observados por separado; añadir detalle de ataques puede llevar esa interacción a **106 KiB**. Son cotas sobre la muestra de acciones, no el tamaño de toda ficha. Agregados, cobertura y detalle se solicitan por separado. El inventario se verifica en el publicador y no se descarga al navegar.

## Búsqueda

| Alternativa | Disposición física PRO | Una búsqueda fría |
|---|---|---|
| **Hash de tag → ficha de léxico** | 512 fragmentos de tags entre las dos entidades, más las páginas compartidas del léxico. | `#20YYQLCY8`: ≈50 KiB y 4 peticiones al consultar ambos tipos. No recorre el catálogo. Un tag sin `#` también puede coincidir por nombre. |
| **Hash + escaneo de léxico** | 1.918 archivos con la tabla de mayúsculas/minúsculas; **50 MiB JSON / 19 MiB gzip**. Partición gzip: media ≈10 KiB, p95 ≈26 KiB, máx. ≈34 KiB. | Referencia estática de subcadena. Consultar un nombre en ambos catálogos: **≈12,8 MiB, 1.408 peticiones**, ~0,9 s de mediana local para un solo tipo en el conjunto de nombres. Útil como control, no como camino web. |
| **Hash + búsqueda corta + trigrama + léxico** | 4.990 archivos; **241 MiB JSON / 102 MiB gzip**. Partición gzip: media ≈21 KiB, p95 ≈57 KiB, máx. ≈149 KiB. | En 21 búsquedas conjuntas por nombre: **mediana 98 KiB y 5 peticiones, p95 284 KiB y 19 peticiones, máximo 325 KiB**. Mediana local de **5,4 ms** para un solo tipo en el conjunto de nombres. |

Ejemplos de acción conjunta, con caché fría, sin bundle ni imágenes: `War` ≈86 KiB/5 peticiones, `an` ≈92 KiB/5, `sajad` ≈136 KiB/6, `Clash` ≈273 KiB/11, `Dragon` ≈252 KiB/11. Son términos elegidos para el ensayo; no hay telemetría de popularidad. La consulta sintética sin coincidencias que obliga a leer el mayor fragmento de trigramas de jugador transfirió **190 KiB en 3 peticiones**. Se excluye `(vacío)` de los presupuestos: la interfaz actual no lo acepta y el lector solo lo usa para comprobar la consulta de referencia. Los tiempos del lector son de lectura de archivos, parseo y selección en Python; no incluyen la red ni son una predicción de latencia móvil.

La generación del índice y las fichas tomó **79 s PRO / 30 s DEV**, incluida la compresión instrumental; la generación de candidatos y la prueba de formatos, **13,5 s PRO / 8,6 s DEV**. El tiempo total del publicador incluye también validación, cobertura e historial.

**Duplicación medida en PRO.** La lista corta de jugadores incluye **1.521.577 fichas** para **352.101 tags distintos**; las listas de trigramas contienen **3.534.378 entradas de nombre** para **497.155 nombres distintos**. Como contrapartida, la lista corta evita buscar fichas en múltiples archivos. Una siguiente iteración debe medir un directorio compacto para elegir el trigrama más selectivo, aislar fragmentos calientes, y saltarse el acceso por tag cuando un término no pueda ser un tag de ese catálogo. No se propone cambiar el criterio a prefijos.

## Rankings, paridad y formatos

En PRO se publicaron **347.006 candidatos distribuidos en 2.312 cohortes de jugadores** y **11.280 en 141 cohortes de clanes**; el máximo de jugadores fue **27.687 en una cohorte**. Una petición a un fragmento de candidatos de jugador llegó a **≈614 KiB gzip**. Aislar el archivo de la cohorte reduce parte de la colisión, pero su contenido propio aún llega a **≈567 KiB**. En cambio, `rank_layout` evaluó las **12 cohortes más grandes de cada tipo** (42 pares cohorte/métrica) materializando la respuesta **después de cada mínimo 5–100**, y guardando solo cambios entre mínimos contiguos. El mayor de esos archivos alternativos fue **8,1 KiB gzip**; el de 27.687 candidatos, **1,94 KiB** para triples. No se sustituyeron los candidatos del paquete base ni se midió un despliegue. Esta variante puede reservarse a cohortes calientes para no pagar un archivo por cada combinación.

La población de destrucción tiene **1.156 cohortes PRO idénticas** a su correspondiente población general: **173.503 filas de candidatos repetidas**. Los snapshots usados no contienen destrucción nula en ataques; deduplicar ambas poblaciones es correcto solo si la igualdad se comprueba por cohorte. La prueba sintética sí incluye destrucción nula, estrellas nulas, cero real, un empate cortado por el límite y medias/denominadores distintos.

| Formato medido, mismas 2.453 cohortes lógicas PRO | Sin comprimir | gzip | Decisión |
|---|---:|---:|---|
| JSON compacto, objetos por candidato | 64,17 MiB | 9,32 MiB | Fácil de inspeccionar; repite claves. |
| JSON compacto, filas posicionales + esquema compartido | 21,52 MiB | 7,88 MiB | Elegido para el prototipo: reduce ~19 % gzip frente a objetos. |
| JSON compacto, arrays por columna | 21,18 MiB | 7,88 MiB | Sin ahorro gzip global relevante; no compensa añadir decodificación distinta. |

No se introducen binarios en el navegador: no hay evidencia de que otro códec o Parquet resuelva el tamaño de una consulta antes de corregir el reparto y la duplicación.

**Oráculo y cobertura de pruebas.** Búsqueda y perfiles se comparan con `app/queries/profiles.py`; agregados con `overview.py` y `analysis.normal_war_coverage`; rankings y selector TH con `analysis.py`. **Por entorno:** 6 salidas de agregados, 60 casos de búsqueda (cada uno con dos estrategias), 48 pruebas de ficha/historial, 73 rankings (57 jugadores, 16 clanes) y 48 selectores TH, todos en paridad. Se comprobaron 8 IDs de ficha superiores a `2^53` por entorno. En ranking se observaron 2.538 filas con posición compartida y 38 casos sin muestra suficiente. Se verificaron posiciones, orden, valores, muestras, denominadores y top 100; CWL y normales; dos temporadas CWL, divisiones y sin división, cruces distintos y mínimos 5/7/17/100. También pasaron 11 casos sintéticos de ranking y 10 comparaciones adicionales de rankings materializados contra DuckDB en PRO. Los informes detallados quedan en `parity.json`; pasaron los 5 tests de bordes y los 23 de la app existente.

## Crecimiento

La fila **1×** es el paquete PRO medido, con dos copias equivalentes para modelar. Las demás son **extrapolaciones**, no mediciones de snapshots nuevos: el multiplicador principal se aplica a jugadores; las pendientes respecto al incremento son 40 % para clanes, 55 % guerras, 80 % participaciones, 70 % ataques, 65 % candidatos elegibles y 35 % vocabulario corto. Se mantienen los buckets fijos donde corresponde y se aumenta el número de páginas del léxico. **La simulación de repartición** de la última columna sube en cambio el número de archivos para mantener la carga base por archivo de cada familia; no garantiza el mismo costo por interacción.

| Escenario | JSON / gzip, aprox. | Archivos, 1 versión | Dos versiones + 200, reparto fijo | Dos versiones + 200, carga por archivo constante |
|---|---:|---:|---:|---:|
| 1× | 0,70 / 0,20 GiB | 9.442 | 19.084 | 19.084 |
| 3× | 1,78 / 0,49 GiB | 12.201 | 24.602 | 44.676 |
| 5× | 2,85 / 0,78 GiB | 14.959 | 30.118 | 70.258 |
| 10× | 5,53 / 1,50 GiB | 21.855 | 43.910 | 134.210 |

El puntero real añade un archivo a las proyecciones. Subir todos los volúmenes de forma uniforme da **24.704 / 30.324 / 44.374** archivos para dos versiones a 3×/5×/10×, antes del puntero. En el modelo no uniforme, el p95 de un fragmento de trigramas de jugador pasa de **≈90 KiB** a **269/448/895 KiB**. Los modelos conservan la forma de la distribución; no representan una acumulación excepcional de un clan o trigrama, ni cambios en compresibilidad. Lo primero que falla es el presupuesto de descarga y la **cantidad de archivos**, no el límite individual de 25 MiB. Un Worker que lea el mismo layout no resuelve el límite de archivos.

## Qué llevar a fase 3

1. **Static Assets para cobertura y perfiles** y para la interfaz aprobada React/TypeScript/Vite/Tailwind. Probar también el ranking estático híbrido, usando resultados por mínimo para las grandes cohortes y evitando duplicar poblaciones idénticas. No hace falta un proceso analítico por visita.
2. **Poner una puerta a la búsqueda estática:** medir bytes totales de búsquedas conjuntas y tiempo de usuario en móvil, con términos calientes y dos versiones empaquetadas. El objetivo debe medirse por acción, no por archivo aislado. Reducir el número de assets PRO por debajo del conteo actual antes de incorporar rutas o pestañas adicionales; la meta de 10.000 por versión deja de ser suficiente si entran dos versiones y el frontend.
3. **Si tras ese refinamiento el p95 de búsqueda sigue fuera de presupuesto**, probar un Worker público que devuelva solo las filas de búsqueda sobre un índice preparado. Medir su CPU y subsolicitudes antes de adoptarlo: en Free hay **10 ms CPU, 128 MB por isolate y 100.000 solicitudes/día por cuenta**. Mantener el Worker administrativo separado. A 3× o más, decidir también cómo empaquetar o distribuir los datos de las dos versiones; activar un Worker por sí solo no aumenta la cuota.
4. Probar por separado la propagación y el rollback del par en DEV. Documentar la automatización pendiente de `export_gold` para DEV en un trabajo futuro. Esta fase deja Render, Streamlit privado, Databricks y Medallion en sus rutas actuales.
