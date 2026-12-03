# Procedimiento de búsqueda y contacto

## Preparar el lote

1. Consulta la cola y las fichas existentes. Si la persona ya tiene una invitación o es una conexión, conserva su historial.
2. Busca perfiles de EE. UU. en [Exalumnos del Tec](https://www.linkedin.com/school/tecdemonterrey/people/), en el directorio de [EXATEC](https://tec.mx/es/exatec/asociaciones-y-clubes) y en fuentes públicas como biografías de ponentes, páginas personales o entrevistas. En LinkedIn, usa la búsqueda normal del sitio.
3. Empieza por Amazon/AWS, Google y Microsoft. Amplía a NVIDIA y Meta si buscas más perfiles de IA, inferencia, datos o infraestructura de modelos.
4. Lee el cargo y la trayectoria. Considera *Software Engineer*, *Software Development Engineer*, *Machine Learning Engineer*, *Data Engineer* y puestos de plataforma, backend o infraestructura. Incluye a un reclutador solo si hay una vacante concreta por consultar.
5. Da prioridad a quien tenga experiencia reciente en su primer puesto en EE. UU. y un vínculo con el Tec. Dentro de ese grupo, busca también experiencia en Tijuana o Baja California. Si el lote queda corto, incluye a ingenieros con una trayectoria documentada en México. Usa estudios, empleo u otra evidencia publicada para reconstituir la trayectoria. Evita deducir ciudadanía, origen o visa del nombre.
6. Registra la fuente, la fecha en que la consultaste, el nombre, el cargo, la empresa y la ubicación que allí se indican. Si las fuentes discrepan o el puesto actual es incierto, deja la ficha **Por revisar** y explica qué dato falta.
7. Escribe una nota casual de hasta 200 caracteres en español. Menciona un detalle real y termina con una pregunta conversacional sobre buscar trabajo desde México sin ciudadanía estadounidense. Por ejemplo, «Hola Alex! Yo también soy del Tec. Vi que estás en Azure. Cómo ves ahorita buscar trabajo allá desde México si no eres ciudadano de EUA?»
8. Prepara un seguimiento distinto. Pregunta cómo consiguió su primer puesto en EE. UU. o qué parte del proceso le ayudó. Pregunta por la TN más adelante y confirma cualquier opción con el reclutador de la vacante.

Consultas iniciales:

- `"Tecnológico de Monterrey" "Software Development Engineer" "Amazon" "Seattle"`
- `"Tecnológico de Monterrey" "Software Engineer" "Google" "Mountain View"`
- `"Tecnológico de Monterrey" "Software Engineer" "Microsoft" "Redmond"`
- `"Tijuana" "Software Engineer" ("Amazon" OR "Google" OR "Microsoft") ("San Diego" OR "Seattle")`

## Agregar varios perfiles

Guarda una lista JSON en `.local/`. Cada elemento usa esta estructura con datos ficticios:

    {
      "profile_url": "https://www.linkedin.com/in/example-engineer",
      "name": "Alex Ejemplo",
      "company": "Empresa Ejemplo",
      "role": "Software Engineer",
      "location": "Seattle, WA",
      "lane": "tec_mexico",
      "source_url": "https://example.org/bio",
      "checked_on": "2026-12-03",
      "evidence": "La biografía indica estudios en el Tec y un puesto en Seattle.",
      "note": "Hola, Alex. También estudié en el Tec. Vi que trabajas como ingeniero en Seattle. ¿Qué tan difícil ves hoy conseguir un puesto de software en EE. UU. sin ciudadanía estadounidense?",
      "followup": "Gracias por conectar. ¿Cómo conseguiste tu primer puesto de software en EE. UU.?"
    }

Usa `tec_tijuana`, `tec_mexico`, `tec`, `tijuana` o `mexico` para `lane`. Se prefiere el primer grupo que describa la evidencia. Importa el lote:

    uv run flask --app networking.app import-batch .local/lote.json

Los perfiles se guardan **Por revisar**. Agrega `--ready` solo para un lote cuyas fuentes y borradores ya revisaste. La aplicación vuelve a validar los datos antes de guardar el lote. Si una fila falla, la importación revierte ese lote. Una URL de perfil conocida conserva su ficha y su historial. Si la misma persona cambia su URL, edita la ficha existente. La aplicación conserva la URL anterior para detectar duplicados.

## Revisar anuncios, enviar y dar seguimiento

- Abre el perfil para confirmar que el empleo siga vigente. Revisa **Mi red → Invitaciones → Enviadas** y verifica si ya es un contacto. La vista local no puede verificar tu cuenta. [Ayuda de LinkedIn](https://www.linkedin.com/help/linkedin/answer/a567313)
- Usa la vista local para revisar el texto y copiarlo. LinkedIn restringe herramientas que automatizan su sitio. Usa su formulario normal para pegar, revisar y enviar. Si el sitio pide datos que faltan, guarda la ficha y pasa al siguiente perfil. [Actividad automatizada en LinkedIn](https://www.linkedin.com/help/linkedin/answer/a1341543)
- Si mandas una invitación sin nota, conserva el borrador para después y registra el envío con el campo de nota enviada vacío. Si cambias el texto en LinkedIn, pega aquí el que enviaste.
- Tras la aceptación, envía una pregunta breve sobre su experiencia. Registra el primer seguimiento y la respuesta por separado.
- Mantén la meta inicial de cinco invitaciones por día laborable. Los indicadores de la cola son metas propias. LinkedIn aplica sus propios límites. [Límites de LinkedIn](https://www.linkedin.com/help/linkedin/answer/a551527)
