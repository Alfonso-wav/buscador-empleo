"""Control ATS de un CV generado.

Un ATS es el programa con el que muchas empresas filtran los CV antes de que los lea nadie. Se comprueba lo que mira:
  - palabras clave de la oferta presentes en el CV, escritas igual que en la oferta;
  - estructura que el parser entiende: una columna, sin tablas ni imágenes, títulos de sección estándar,
    contacto en el cuerpo, fechas legibles;
  - que el PDF tenga texto extraíble y en el orden correcto (con pdftotext, si está instalado).

Las palabras clave que faltan se separan en dos grupos: las que el perfil respalda (hay que meterlas) y las que el
perfil no tiene (carencias: no se inventan).
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

from texto import contiene, normalizar

UMBRAL = 75  # % mínimo de palabras clave respaldadas por el perfil que deben aparecer en el CV

TITULOS = {
    "es": {"res": "Resumen profesional", "exp": "Experiencia profesional", "proy": "Proyectos",
           "hab": "Habilidades", "form": "Formación", "idi": "Idiomas", "cert": "Certificaciones y licencias"},
    "en": {"res": "Professional Summary", "exp": "Work Experience", "proy": "Projects", "hab": "Skills",
           "form": "Education", "idi": "Languages", "cert": "Certifications"},
}
TITULOS["de"] = {"res": "Profil", "exp": "Berufserfahrung", "proy": "Projekte", "hab": "Kenntnisse",
                 "form": "Ausbildung", "idi": "Sprachen", "cert": "Zertifikate"}
TITULOS["fr"] = {"res": "Profil", "exp": "Expérience professionnelle", "proy": "Projets", "hab": "Compétences",
                 "form": "Formation", "idi": "Langues", "cert": "Certifications"}
TITULOS["it"] = {"res": "Profilo", "exp": "Esperienza professionale", "proy": "Progetti", "hab": "Competenze",
                 "form": "Formazione", "idi": "Lingue", "cert": "Certificazioni"}
TITULOS["pt"] = {"res": "Resumo profissional", "exp": "Experiência profissional", "proy": "Projetos",
                 "hab": "Competências", "form": "Formação", "idi": "Idiomas", "cert": "Certificações"}
TITULOS["ca"] = {"res": "Resum professional", "exp": "Experiència professional", "proy": "Projectes",
                 "hab": "Habilitats", "form": "Formació", "idi": "Idiomes", "cert": "Certificacions"}


def _palabras(k):
    """Una palabra clave puede venir como "Prevención de Riesgos Laborales (PRL)": vale cualquiera de las dos formas."""
    m = re.match(r"^(.*?)\s*\((.*?)\)\s*$", k)
    return [m.group(1), m.group(2)] if m else [k]


def texto_cv(cv):
    partes = [cv.get("titular"), cv.get("resumen")]
    for e in cv.get("experiencia") or []:
        partes += [e.get("puesto"), e.get("empresa")] + list(e.get("puntos") or [])
    for p in cv.get("proyectos") or []:
        partes += [p.get("nombre"), p.get("rol"), p.get("descripcion")] + list(p.get("puntos") or []) + list(p.get("herramientas") or [])
    for h in cv.get("habilidades") or []:
        partes += [h.get("grupo")] + list(h.get("items") or [])
    for f in cv.get("formacion") or []:
        partes += [f.get("titulo"), f.get("centro")]
    partes += [f"{i.get('idioma')} {i.get('nivel')}" for i in cv.get("idiomas") or []]
    partes += list(cv.get("certificaciones") or [])
    return " ".join(str(x) for x in partes if x)


def cobertura(cv, perfil):
    """(cubiertas, faltan_respaldadas, carencias) de las palabras clave de la oferta."""
    texto = normalizar(texto_cv(cv))
    texto_perfil = normalizar(json.dumps({k: v for k, v in perfil.items() if k != "contacto"}, ensure_ascii=False))
    cubiertas, faltan, carencias = [], [], []
    for item in cv.get("palabras_clave") or []:
        k = item.get("termino") if isinstance(item, dict) else item
        respaldada = isinstance(item, dict) and item.get("respaldada") is True
        if not k:
            continue
        formas = _palabras(k)
        if any(contiene(texto, f) for f in formas):
            cubiertas.append(k)
        elif respaldada or any(contiene(texto_perfil, f) for f in formas):
            faltan.append(k)
        else:
            carencias.append(k)
    return cubiertas, faltan, carencias


def buscar_pdftotext(config=None):
    cands = [(config or {}).get("pdftotext"), shutil.which("pdftotext"),
             r"C:\Program Files\Git\ucrt64\bin\pdftotext.exe", r"C:\Program Files\Git\mingw64\bin\pdftotext.exe"]
    return next((c for c in cands if c and Path(c).exists()), None)


def texto_pdf(ruta_pdf, config=None):
    exe = buscar_pdftotext(config)
    if not exe or not Path(ruta_pdf).exists():
        return None
    r = subprocess.run([exe, "-enc", "UTF-8", str(ruta_pdf), "-"], capture_output=True, timeout=60)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def revisar(cv, perfil, html=None, ruta_pdf=None, config=None):
    """Devuelve el informe ATS que se guarda en cv["ats"]."""
    idioma = cv.get("idioma") if cv.get("idioma") in TITULOS else "en"
    t = TITULOS[idioma]
    avisos = []
    contacto = perfil.get("contacto") or {}

    cubiertas, faltan, carencias = cobertura(cv, perfil)
    respaldadas = len(cubiertas) + len(faltan)
    pct = round(100 * len(cubiertas) / respaldadas) if respaldadas else 100
    if not cv.get("palabras_clave"):
        avisos.append("No hay palabras clave de la oferta: vuelve a generar el CV.")
    if faltan:
        avisos.append("Palabras clave que tienes y no salen en el CV: " + ", ".join(faltan))

    if not contacto.get("email"):
        avisos.append("Falta el email en Perfil > Contacto: el ATS lo usa para crear tu ficha.")
    if not contacto.get("telefono"):
        avisos.append("Falta el teléfono en Perfil > Contacto.")
    if not cv.get("experiencia"):
        avisos.append("El CV no tiene sección de experiencia.")
    if not cv.get("habilidades"):
        avisos.append("El CV no tiene sección de habilidades: es donde el ATS busca las palabras clave sueltas.")
    for e in cv.get("experiencia") or []:
        if not re.search(r"(19|20)\d\d", str(e.get("fechas") or "")):
            avisos.append(f"Fechas sin año en {e.get('empresa')}: el ATS no podrá calcular los años de experiencia.")

    if html is not None:
        if re.search(r"<(table|img|svg|canvas|iframe)\b", html, re.I):
            avisos.append("El HTML lleva tablas o imágenes: muchos ATS las leen mal.")
        if re.search(r"column-count|columns:|grid-template-columns", html, re.I):
            avisos.append("El diseño usa varias columnas: el ATS puede mezclar el texto.")
        for clave in ("exp", "hab"):
            if t[clave] not in html:
                avisos.append(f"Falta el título estándar de sección \"{t[clave]}\".")

    paginas = None
    if ruta_pdf:
        txt = texto_pdf(ruta_pdf, config)
        if txt is None:
            avisos.append("Texto del PDF sin comprobar: no está instalado pdftotext (es opcional).")
        else:
            paginas = txt.count("\f") or 1
            plano = normalizar(txt)
            if len(plano) < 400:
                avisos.append("El PDF casi no tiene texto extraíble: un ATS lo vería vacío.")
            if contacto.get("nombre") and not contiene(plano, contacto["nombre"]):
                avisos.append("El nombre no se lee en el texto del PDF.")
            if contacto.get("email") and contacto["email"].lower() not in txt.lower():
                avisos.append("El email no se lee en el texto del PDF.")
            perdidas = [k for k in cubiertas if not any(contiene(plano, f) for f in _palabras(k))]
            if perdidas:
                avisos.append("Palabras clave que no se leen en el PDF: " + ", ".join(perdidas))
            if "\ufb01" in txt or "\ufb02" in txt:
                avisos.append("El PDF tiene ligaduras (fi/fl): algunos ATS rompen esas palabras.")
            if paginas > 2:
                avisos.append(f"El PDF tiene {paginas} páginas: mejor 1-2.")

    ok = pct >= UMBRAL and not any(a.startswith(("El PDF casi", "El HTML lleva", "El diseño", "No hay palabras"))
                                   for a in avisos)
    return {"cobertura": pct, "cubiertas": cubiertas, "faltan": faltan, "carencias": carencias,
            "paginas": paginas, "avisos": avisos, "ok": ok}
