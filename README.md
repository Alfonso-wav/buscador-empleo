# Buscador de empleo

Un buscador de empleo que funciona en tu ordenador y vale para **cualquier profesión**: arquitectura, enfermería,
hostelería, docencia, derecho, oficios, informática...

1. Le das tu CV.
2. Busca ofertas en varios portales y las puntúa según **tus** prioridades.
3. Para cada oferta que te interese, te propone un CV y una carta adaptados, solo con datos reales tuyos.

No envía nada por su cuenta: revisas el CV, lo adjuntas tú en la web de la oferta y la marcas como enviada.

## Instalación

Necesitas tres cosas:

- **Python 3.10 o superior**: [python.org/downloads](https://www.python.org/downloads/). En Windows, marca
  "Add python.exe to PATH" al instalarlo. No hace falta instalar ninguna librería.
- **Chrome o Edge**, para sacar el CV en PDF.
- **Una IA**, que es quien lee las ofertas y escribe los CV. Elige una:
  - [Claude Code](https://claude.com/claude-code): instálalo, ábrelo una vez e inicia sesión. No hay que configurar nada más.
  - Otra (OpenAI, Gemini, Ollama en tu propio ordenador...): copia `.env.ejemplo` como `.env` y rellena `IA_URL`,
    `IA_CLAVE` e `IA_MODELO`.

Descarga el proyecto (botón verde **Code > Download ZIP** y descomprímelo, o `git clone`) y arráncalo:

- **Windows**: doble clic en `iniciar.bat`.
- **Mac y Linux**: `sh iniciar.sh` en una terminal.

Se abre solo en <http://localhost:8765>. Para pararlo, cierra la ventana negra.

## Primer uso

1. **Perfil**: pega el texto de tu CV o de tu LinkedIn y pulsa *Importar*. Revisa los datos, añade lo que falte (logros,
   obras o proyectos, colegiación, carnés...) y pulsa *Guardar perfil*. Los CV salen solo de aquí.
2. **Preferencias**:
   - Pulsa *Sugerir según mi perfil* y tendrás las búsquedas, los puestos y las palabras que excluir de tu profesión.
   - Pon tu país y las provincias donde puedes trabajar.
   - Ordena los criterios con las flechas: el de arriba pesa más. "Nunca" descarta la oferta.
   - *Guardar y repuntuar*.
3. **Ofertas**: *1. Buscar ofertas* y después *2. Analizar pendientes* (de 24 en 24). Salen ordenadas por puntuación, con
   lo que tienes a favor y lo que te falta.
4. En la oferta que te guste, *Proponer CV*. Revísalo, abre el PDF, copia la carta y envíalo tú.

¿Has visto una oferta en LinkedIn, InfoJobs o la web de una empresa? *Añadir oferta a mano*: pega la URL o el texto.

## De dónde salen las ofertas

| Fuente | Qué tiene | Clave |
|---|---|---|
| EURES | Todos los oficios en la UE, Noruega, Islandia, Liechtenstein y Suiza. Incluye los servicios públicos de empleo (en España, el SEPE) | No |
| Adzuna | Todos los oficios en 19 países, entre ellos España, Reino Unido, EE. UU. y México | Gratis, en `.env` |
| Himalayas, Jobicy | Trabajo en remoto | No |
| Remotive | Remoto, sobre todo tecnología | No |
| Arbeitnow | Alemania | No |

Recomendado: saca la [clave gratuita de Adzuna](https://developer.adzuna.com), que añade muchas ofertas de empresas
privadas. Si vives fuera de Europa es la fuente principal; donde no llegue ninguna, añade las ofertas a mano.

## Qué hace el CV

- Usa solo hechos de tu perfil. Si la IA mete una empresa o un proyecto que no está, se quita solo.
- Va en el idioma de la oferta y con sus mismas palabras cuando describen algo que tienes. Muchas empresas filtran los CV
  con un programa (ATS) antes de leerlos: el PDF está pensado para que lo lea bien y verás qué palabras cubres.
- Te dice qué piden que no tienes, cómo defenderlo en la entrevista y cómo prepararlo.

Aun así, **revísalo siempre antes de enviarlo**: una IA puede equivocarse.

## Privacidad

Tu perfil, las ofertas y los CV se guardan solo en esta carpeta (`perfil.json`, `preferencias.json`, `datos/`,
`propuestas/`) y git los ignora. A la IA que elijas se le envían el texto que importas, que suele incluir tus datos de
contacto, y tu perfil junto a cada oferta, ya sin ellos. A los portales solo les llegan las palabras de búsqueda, el país y la zona.

## Ajustes

`config.json`: `paginas_cv` (1 por defecto; ponlo a 2 si tienes mucha trayectoria), los modelos de IA (`modelo_analisis`,
`modelo_cv`) y las rutas de `claude`, `chrome` y `pdftotext` si no los encuentra.

Pruebas: `python -m unittest pruebas`.
