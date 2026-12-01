<p align="center"><img src="docs/cover.png" alt="Gestor de entregas del campus" width="100%"></p>

# Gestor de entregas del campus

Herramienta de línea de comandos para estudiantes que ordena todas las actividades de un curso por módulo (enunciado, entrega y material de apoyo), da de alta sola cada tarea nueva del campus virtual (Moodle) y genera un panel con lo que vence.

![Licencia MIT](https://img.shields.io/badge/licencia-MIT-blue)
![Python](https://img.shields.io/badge/python-3.9%2B-3776AB)
![Sin dependencias](https://img.shields.io/badge/dependencias-ninguna-lightgrey)
![Estado](https://img.shields.io/badge/estado-funcional-brightgreen)

Lo hice durante el máster de FP en IA y Big Data para no perder ninguna entrega: los enunciados estaban en el campus, las entregas repartidas entre las Descargas de dos ordenadores y cada trabajo tenía tres o cuatro versiones con « (1)», « (2)»... Todos los datos de este repositorio son inventados.

## Qué hace

- **Una carpeta por actividad**, agrupadas por módulo, con `1 · Enunciado`, `2 · Entrega`, `3 · Apoyo` y `4 · Vídeo explicativo`. Cada actividad declara sus ficheros con patrones (`Informe KNN*.pdf`) y el gestor busca en el buzón, en lo importado y en las carpetas que le digas; de varias copias coge **la más nueva** y le quita el « (n)» del nombre.
- **Alta automática desde el campus**: cada tarea nueva de Moodle aparece en la lista con su módulo, su fecha de cierre, el enunciado en texto y los adjuntos bajados; si el campus ya la da por entregada, cambia el estado.
- **Panel HTML** de un solo fichero: próximas entregas con los días que quedan (o los que lleva vencida), resumen por estado, filtros, ficheros enlazados a su carpeta y los que faltan marcados en rojo.
- **Por clasificar**: lo que parece de clase y no está en ninguna actividad se aparta en su propia carpeta, adivinando el módulo por el nombre y por el texto de la primera página (PDF, Word, PowerPoint).
- **Importación por SSH** de otro equipo (por ejemplo, las Descargas del portátil de clase) y **subida a Google Drive** con `rclone copy --update`, que nunca borra ni pisa lo que se haya editado allí.
- **Modo demo** con un curso y un campus inventados, para verlo funcionar sin credenciales.

## Capturas

Capturas reales del modo demo (actividades, módulos y ficheros inventados).

| Panel: resumen y próximas entregas | Actividades por módulo |
|---|---|
| ![Panel](docs/screenshots/panel.png) | ![Módulos](docs/screenshots/modulos.png) |

| Filtro de pendientes (con un fichero que falta) | Línea de comandos |
|---|---|
| ![Filtro](docs/screenshots/filtro-pendientes.png) | ![Terminal](docs/screenshots/terminal.png) |

<p align="center"><img src="docs/screenshots/movil.png" alt="Vista móvil" width="300"></p>

## Arquitectura

```mermaid
flowchart LR
    subgraph Fuentes
        E[datos/entrada<br/>buzón]
        I[datos/importados<br/>otro equipo por SSH]
        F[GESTOR_FUENTES<br/>p. ej. Descargas]
        C[(Campus Moodle<br/>o campus demo)]
    end
    M[actividades.json<br/>módulo, estado, fecha,<br/>patrones de ficheros]
    G[gestor.py]
    A[datos/arbol<br/>módulo / actividad /<br/>1 Enunciado, 2 Entrega...]
    P[INDICE.html<br/>panel]
    D[(Google Drive<br/>rclone)]

    C -- tareas nuevas, enunciados, adjuntos --> G
    E --> G
    I --> G
    F --> G
    M <--> G
    G --> A
    G --> P
    A --> D
```

- `gestor.py`: la CLI. `actualizar` encadena importar, mirar el campus, colocar ficheros, rehacer el panel y subir.
- `campus.py`: conectores con la misma interfaz (`tareas`, `enunciado`, `descargar`). `DemoCampus` lee un JSON; `MoodleCampus` usa la API REST de servicios web de Moodle con un token.
- `panel.py`: genera el panel HTML (CSS y JS en línea, sin dependencias) y un `actividades.json` con el resultado.
- `config.py`: lee las variables de entorno y el `.env` sin librerías externas.

## Tecnologías

- Python 3.9+ (solo biblioteca estándar)
- API REST de servicios web de Moodle
- HTML y CSS para el panel, `http.server` para servirlo
- `rclone` (opcional) para Google Drive, `ssh`/`scp` (opcional) para importar, `pdftotext` (opcional) para leer PDF
- Playwright y Chromium headless para las capturas y la portada

## Puesta en marcha

Requisitos: Python 3.9 o superior. Nada más para el modo demo.

```bash
git clone https://github.com/pau-olive/gestor-entregas-campus.git
cd gestor-entregas-campus

# Modo demo: prepara ./datos con un curso y un campus inventados
python3 gestor.py demo
python3 gestor.py actualizar
python3 gestor.py servir          # panel en http://127.0.0.1:8000/INDICE.html
```

`python3 gestor.py demo --reiniciar` vuelve a dejar la demo como al principio. Las fechas de la demo se desplazan al día de hoy para que siempre haya entregas próximas y alguna vencida.

Tests:

```bash
python3 -m unittest discover -s tests -v
```

### Con tus datos

```bash
cp .env.example .env              # y edítalo
```

| Variable | Para qué |
|---|---|
| `GESTOR_DATOS` | carpeta de datos (por defecto `datos/`) |
| `GESTOR_NOMBRE` | nombre de la carpeta raíz y del panel |
| `GESTOR_FUENTES` | carpetas extra donde buscar ficheros, separadas por `:` |
| `GESTOR_CAMPUS` | `demo`, `moodle` u `off` |
| `MOODLE_URL`, `MOODLE_TOKEN` | URL del campus y token de servicios web (Preferencias > Claves de seguridad) |
| `GESTOR_IMPORT_SSH`, `GESTOR_IMPORT_PUERTO`, `GESTOR_IMPORT_CLAVE`, `GESTOR_IMPORT_RUTA` | equipo y carpeta de la que importar por SSH |
| `GESTOR_RCLONE`, `GESTOR_DRIVE_DIR` | remoto de rclone y carpeta de destino en Drive |

Para empezar de cero sin la demo, crea `datos/actividades.json` con `{"actividades": []}` y ve añadiendo con `nueva`.

## Uso

```bash
# Dar de alta y mover actividades
python3 gestor.py nueva "MP3 · Programación de inteligencia artificial" "RA4 · Detector de spam" Pendiente 20/01
python3 gestor.py marcar "Detector de spam" "Hecha, sin entregar"
python3 gestor.py fecha "Detector de spam" 27/01        # sin año: la próxima vez que toque
python3 gestor.py hecha "Detector de spam" 2027-01-18

# Consultar
python3 gestor.py pendientes      # lo que falta por entregar, por fecha
python3 gestor.py estado          # todas, con estado y fechas

# Sincronizar
python3 gestor.py campus          # solo dar de alta lo nuevo del campus
python3 gestor.py importar        # solo traer lo nuevo del otro equipo
python3 gestor.py actualizar      # todo: importar, campus, árbol, panel y Drive
```

Cada actividad del `actividades.json` lista sus ficheros por partes:

```json
{
  "modulo": "MP3 · Programación de inteligencia artificial",
  "actividad": "RA1 · Clasificador KNN desde cero",
  "estado": "Entregada",
  "fecha": "2026-11-06",
  "campus_id": "1105",
  "enunciado": ["MP3_RA1_KNN*.pdf"],
  "entrega": ["Informe KNN - Pau Olive*.pdf", "knn*.py"],
  "apoyo": []
}
```

Estados: `Pendiente`, `Hecha, sin entregar`, `Entregada`, `No evaluable`, `Apuntes`. Para tenerlo al día basta con un cron diario de `python3 gestor.py actualizar`.

## Estructura del repositorio

```
gestor.py              CLI: órdenes, colocación de ficheros, alta desde el campus, modo demo
campus.py              conectores DemoCampus y MoodleCampus
panel.py               panel HTML de un solo fichero
config.py              variables de entorno y .env
demo/                  curso y campus inventados (actividades.json, campus.json, ficheros)
tests/                 pruebas con unittest sobre la demo
herramientas/
  generar_demo.py      regenera los ficheros de ejemplo de demo/
  capturas.py          capturas y portada con Playwright
docs/                  portada y capturas del README
.env.example           configuración de ejemplo
```

## Decisiones técnicas

- **Patrones en vez de rutas.** Las entregas se guardan como `Informe KNN*.pdf` y no como una ruta concreta: así da igual en qué carpeta acabe el fichero o cuántas copias « (n)» haga el navegador. Se elige la versión con fecha de modificación más reciente y se copia con el nombre limpio.
- **El árbol se regenera entero cada vez.** `datos/arbol` es una vista derivada de `actividades.json` y de las fuentes, nunca se edita a mano. Eso hace la operación idempotente y evita estados a medias; la subida a Drive usa `copy --update` y no `sync` para no borrar nada que se haya tocado directamente allí.
- **Primera pasada del campus sin altas.** La primera vez que se conecta al campus solo marca las tareas como vistas: las actividades que ya estaban en la lista con otro nombre no se duplican. A partir de ahí, solo lo nuevo se da de alta, y si el enunciado no se puede leer se reintenta en la siguiente pasada en vez de quedar vacío.
- **Conectores intercambiables.** El gestor solo conoce `tareas()`, `enunciado()` y `descargar()`. El modo demo implementa lo mismo con un JSON, por eso todas las pruebas recorren el flujo completo sin red ni credenciales.
- **Sin dependencias.** Solo biblioteca estándar (urllib, http.server, zipfile...). Se instala con un `git clone` y funciona igual en un servidor con cron que en un portátil.

## Estado y siguientes pasos

Funcional. Lo usé a diario durante el curso; esta versión pública sustituye el acceso al campus que yo usaba (a través del navegador con mi sesión) por la API REST estándar de Moodle.

- El conector `MoodleCampus` sigue la documentación de la API de servicios web de Moodle, pero en este repositorio solo está probado el modo demo: si tu campus no permite crear tokens, habrá que usar otro conector.
- Entregar desde la CLI (subir el fichero a la tarea del campus) no está en esta versión.
- La subida a Drive y la importación por SSH dependen de tener `rclone` y acceso SSH configurados; no se prueban en los tests.

## Licencia

MIT. Ver [LICENSE](LICENSE).

## Autor

Pau Olivé - https://pau-olive.github.io - https://github.com/pau-olive
