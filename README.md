# Tech Networking 2026

Pipeline local para encontrar ingenieros de software en EE. UU., preparar invitaciones y registrar el seguimiento.

## Abrir la cola

Desde el repositorio:

    uv sync --locked
    uv run flask --app networking.app run --host 127.0.0.1 --port 8765

Abre [la cola local](http://127.0.0.1:8765/). Para encontrar perfiles, usa la sección **Búsqueda** o sigue el [procedimiento de trabajo](docs/workflow.md).

- Si el perfil ya tiene una invitación pendiente o es una conexión, regístralo en **Ya había contactado a esta persona**.
- Para una invitación nueva, abre el perfil y copia la nota desde la ficha. Pégala en el formulario de LinkedIn y envíala tú.
- Después de enviar, revisa la nota registrada. Bórrala si enviaste la invitación sin nota. Pulsa **Ya envié la invitación**.
- Cuando veas la aceptación o una respuesta, regístrala en la ficha.

El contador muestra las invitaciones nuevas que confirmas aquí, según el día y la semana de Tijuana. La meta inicial es cinco por día laborable. Consulta el saldo de notas en tu cuenta de LinkedIn.

## Búsqueda programada

El [procedimiento por hora](docs/hourly-discovery.md) incluye la instrucción y el setup de la tarea en T3 Code. Los resultados verificados aparecen en la cola y quedan listos para revisión.

## Datos locales

La base SQLite se crea en `.local/networking.sqlite3`. El repositorio público contiene el código y el procedimiento. Guarda los lotes JSON, el historial y cualquier copia de la base en `.local/`.

Puedes usar `NETWORKING_DB` para indicar una base distinta. Por ejemplo, usa una base temporal para probar el flujo con perfiles ficticios. Para respaldar la base, detén el servidor y copia el archivo SQLite a un destino privado.

## Pruebas

    uv run pytest

Las pruebas usan bases temporales. Cubren importación, duplicados, cambios de estado, edición, registro de mensajes, filtros y conteo con la hora de Tijuana.
