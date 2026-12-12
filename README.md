# Hirschberg–Sinclair: elección en un anillo bidireccional (SDIS 2026/27, trabajo 3)

Grupo 5: Eva Deibe de Bernardo y Manuela Outeiro Otero

## Algoritmo
Los procesos forman un anillo bidireccional y cada uno tiene un ID distinto. Gana el ID más alto.
El algoritmo funciona por fases. En la fase k, cada candidato envía un token *out* con su ID en los
dos sentidos y con un alcance de 2^k saltos:

* Si el token llega a un proceso con un ID mayor, ese proceso lo descarta y el candidato queda eliminado.
* Si el token agota su alcance, vuelve al candidato como token *in*. Con las dos respuestas, el
  candidato pasa a la fase k+1, en la que su alcance se duplica.
* Si el token *out* de un candidato da la vuelta completa al anillo, ese candidato es el líder.

Coste teórico: O(n log n) mensajes, como máximo 8n⌈log₂n⌉ − 2n según la fuente, y O(n) de tiempo.

## Pregunta de investigación e hipótesis
**Pregunta.** ¿Cómo cambia el coste en mensajes de la elección con el tamaño del anillo y con el orden de los IDs?

**Hipótesis.**
* Los mensajes crecen como n·log n. Por tanto, al pasar de 8 a 16 nodos se multiplican por unos
  2,5 (16·5 / 8·4), y no por 2 (crecimiento lineal) ni por 4 (crecimiento cuadrático).
* El orden de los IDs cambia el número de mensajes, pero no el tiempo, porque el tiempo depende solo del recorrido del máximo.
* Con los IDs ordenados, solo el máximo supera la fase 0, así que hacen falta menos mensajes que con un orden aleatorio.

## Implementación reutilizada
* **Fuente del curso:** «Hirschberg–Sinclair», https://algorithm.tamnd.com/hirschberg-sinclair/
  (pseudocódigo, cotas y simulador en Python con licencia MIT).
* **Referencia secundaria:** M. Bampi, `hs-algorithm` (Go), https://github.com/mbampi/hs-algorithm,
  basado en N. A. Lynch, *Distributed Algorithms* (1996), §3.4. El artículo original es D. S. Hirschberg
  y J. B. Sinclair, *CACM* 23(11), 1980.
* **Supuestos:** canales fiables, todos los procesos son iniciadores, IDs distintos y los procesos no conocen n.

`hs_sim.py` aplica las reglas de mensajes de la fuente **sin modificar el protocolo**. Lo que añade
alrededor de esas reglas es un motor de eventos discretos con semillas (para que las ejecuciones sean
reproducibles), el control del tamaño y del orden de los IDs, los contadores y la comprobación de corrección.

**Validación** (`test_hs_sim.py`):
* El ejemplo de la fuente (IDs 3, 7, 1, 5, 2) da las mismas cifras: 55 mensajes de elección,
  5 de anuncio y 19 rondas.
* Se prueban todos los órdenes posibles con n = 3…8, más 5 anillos aleatorios para cada n = 3…69.
  En todos los casos el líder es el máximo, se cumple la cota de mensajes y el tiempo coincide con la fórmula exacta.

## Experimentos (`config.json`)
| Configuración | n | Orden de los IDs (sentido horario) |
|---|---|---|
| Base | 8 | aleatorio |
| Escenario 1 | 16 | aleatorio (solo cambia el tamaño) |
| Escenario 2 | 8 | ordenado 0, 1, …, 7 (solo cambia el orden) |
| Extra (no exigido) | 8 | inversión de bits: 0, 4, 2, 6, 1, 5, 3, 7 |

* Cada configuración se ejecuta 5 veces, con las semillas 1–5.
* El retardo es fijo: 1 unidad de tiempo por salto.
* La semilla solo afecta al orden aleatorio. Por eso las 5 ejecuciones de los órdenes fijos son
  idénticas, y el tiempo tiene desviación 0 en todas las configuraciones.
* Además se hace un barrido con n = 4…128 y los tres órdenes, para ver la tendencia de crecimiento.

## Cómo se mide
* **Mensajes:** mensajes de elección (tokens *out* + *in*). Cada salto cuenta como un mensaje enviado
  y se cuentan desde t = 0 hasta que se declara el líder. Como no hay pérdidas, enviados = entregados.
  El anuncio opcional del líder (`--announce`) añadiría n mensajes más.
* **Tiempo:** tiempo simulado, no tiempo real, hasta que se declara el líder. Una unidad equivale a un
  salto y el procesamiento no consume tiempo, igual que las rondas síncronas de la fuente.
* **Fases:** número de fases iniciadas (la fase más alta + 1).
* **Corrección:** en cada ejecución se comprueba que exactamente un proceso se declara líder y que
  es el de ID más alto. Las 20 ejecuciones (4 configuraciones × 5) y las 90 del barrido son correctas.

## Resultados (`results/summary.md`)
| Configuración | Mensajes (media ± sd) | Mín–máx | Msgs/nodo | Tiempo | Fases | Cota 8n⌈log n⌉−2n | Correctas |
|---|---|---|---|---|---|---|---|
| Base (8, aleatorio) | 84,2 ± 5,4 | 76–89 | 10,5 | 22 | 4 | 176 | 5/5 |
| Escenario 1 (16, aleatorio) | 207,8 ± 10,0 | 192–218 | 13,0 | 46 | 5 | 480 | 5/5 |
| Escenario 2 (8, ordenado) | 64 | 64 | 8,0 | 22 | 4 | 176 | 5/5 |
| Extra (8, inversión de bits) | 88 | 88 | 11,0 | 22 | 4 | 176 | 5/5 |

* **Tamaño:** al pasar de 8 a 16 nodos, los mensajes se multiplican por 2,47, lo que confirma la
  hipótesis de n·log n. Los mensajes por nodo crecen como log n (de 10,5 a 13,0). El tiempo pasa de
  22 a 46, que es exactamente la fórmula 2(2^⌈log n⌉ − 1) + n (3n − 2 cuando n es potencia de 2).
* **Orden:** con los IDs ordenados se envían un 24 % menos de mensajes (64 frente a 84,2), porque
  solo el máximo supera la fase 0. El tiempo no cambia (22).
* **Cota:** todas las ejecuciones respetan la cota teórica y gastan, como mucho, en torno a la mitad (89/176 y 218/480).
* **Inversión de bits:** deja el máximo número de supervivientes por fase (n/2^k), pero no es el
  peor caso. Probando los 5040 órdenes posibles con n = 8, el máximo real es 89 mensajes, y las semillas 1 y 4 lo alcanzan.
* **Barrido** (`fig_sweep.png`): las tres curvas son paralelas a la cota n·log n. A partir de
  n = 64, HS envía menos mensajes que el peor caso de Chang–Roberts, que es ½n(n+1), sea cual sea el orden de los IDs (con n = 32 ya ocurre con el orden aleatorio y con el ordenado).

Gráficas: `results/fig_scenarios.png` (comparación principal) y `results/fig_sweep.png` (barrido).

## Cómo repetir las ejecuciones
Requiere Python ≥ 3.9 y matplotlib (`pip install matplotlib`).

```bash
python3 test_hs_sim.py                           # pruebas de validación
python3 run_experiments.py                       # todos los experimentos -> results/
python3 hs_sim.py --ids 3,6,1,5,7,0,4,2 --trace > results/example_trace_n8.txt  # ejemplo explicado
python3 hs_sim.py --ids 3,7,1,5,2 --announce     # ejemplo de la fuente
```

## Archivos
* `hs_sim.py`: simulador y cotas teóricas.
* `run_experiments.py`: ejecuta los experimentos, escribe las tablas y genera las gráficas.
* `config.json`: configuración de los experimentos.
* `test_hs_sim.py`: pruebas de validación.
* `results/runs.csv`: una fila por ejecución.
* `results/summary.csv` y `results/summary.md`: tabla de resultados.
* `results/sweep.csv`: datos del barrido.
* `results/fig_*.png`: gráficas.
* `results/example_trace_n8.txt`: traza completa del ejemplo con 8 nodos.

## Limitaciones
* La simulación es local y con retardos fijos. Existe la opción `--jitter` para retardos aleatorios,
  pero no se usa en los experimentos.
* El simulador mantiene los canales FIFO, aunque HS no lo necesita.
* No hay fallos de procesos ni de canales, porque el enunciado no los pide.

## IA generativa
Partes del simulador, del runner, de las pruebas y de esta documentación se prepararon con ayuda de
Claude (Anthropic). El equipo las ha revisado.
