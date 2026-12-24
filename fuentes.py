"""Fuentes de ofertas. Cada fuente recibe (consultas, donde) y devuelve una lista de dicts con el mismo formato.

  donde = {"pais": "ES", "nombre": "España", "ingles": "Spain", "zonas": ["Madrid"], "moneda": "EUR"}

Solo se usan APIs públicas o con clave propia. LinkedIn, InfoJobs y similares no se raspan (va contra sus
condiciones): sus ofertas se añaden a mano pegando el texto.
"""
import datetime as dt
import hashlib
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from texto import coincide, en_zona, normalizar

UA = "buscador-empleo/1.0"
REGIONES_UE = json.loads((Path(__file__).resolve().parent / "regiones_ue.json").read_text(encoding="utf-8"))
A_DISTANCIA = re.compile(r"teletrabajo|remot[oea]|h[ií]brid|hybrid|home ?office|t[ée]l[ée]travail|teletrabalho|"
                         r"smart working|thuiswerk", re.I)


def http_get(url, cabeceras=None, timeout=30, datos=None):
    req = urllib.request.Request(url, data=datos, headers={"User-Agent": UA, **(cabeceras or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def limpiar_html(texto):
    texto = re.sub(r"(?is)<(script|style).*?</\1>", " ", texto or "")
    texto = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>", "\n", texto)
    texto = re.sub(r"<[^>]+>", " ", texto)
    texto = html.unescape(texto)
    texto = re.sub(r"[ \t\r\f\v]+", " ", texto)
    return re.sub(r"\n\s*\n+", "\n", texto).strip()


def _oferta(**k):
    base = dict(id="", fuente="", url="", titulo="", empresa="", ubicacion="", remoto_fuente=None,
                descripcion="", publicada="", salario_min=None, salario_max=None,
                contrato_fuente="")  # tipo de contrato o jornada según el portal
    base.update(k)
    fuente, _, clave = base["id"].partition(":")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", clave):  # ids seguros para URL y nombre de carpeta
        base["id"] = f"{fuente}:{hashlib.sha1(clave.encode('utf-8')).hexdigest()[:12]}"
    if not re.match(r"https?://", base["url"] or ""):
        base["url"] = ""
    base["titulo"] = limpiar_html(base["titulo"])
    base["descripcion"] = limpiar_html(base["descripcion"])[:20000]
    return base


def _fecha(segundos):
    return dt.datetime.fromtimestamp(segundos).date().isoformat() if segundos else ""


# ---------------------------------------------------------------- Todos los oficios

def eures(consultas, donde, paginas=2, por_pagina=50):
    """Portal público de empleo de la UE (incluye servicios públicos como el SEPE). Sin clave."""
    pais = {"GR": "EL"}.get(donde["pais"], donde["pais"])
    if pais not in REGIONES_UE:
        raise RuntimeError(f"EURES no cubre {donde['nombre']}: solo la UE, Noruega, Islandia, Liechtenstein y Suiza")
    vistas, salida = set(), []
    for q in consultas:
        for p in range(1, paginas + 1):
            peticion = {
                "resultsPerPage": por_pagina, "page": p,
                "sortSearch": "BEST_MATCH" if " " in q.strip() else "MOST_RECENT",
                "keywords": [{"keyword": q, "specificSearchCode": "TITLE"}], "publicationPeriod": None,
                "occupationUris": [], "skillUris": [], "requiredExperienceCodes": [], "positionScheduleCodes": [],
                "sectorCodes": [], "educationAndQualificationLevelCodes": [], "positionOfferingCodes": [],
                "locationCodes": _codigos_zona(pais, donde.get("zonas") or []), "euresFlagCodes": [],
                "otherBenefitsCodes": [], "requiredLanguages": [], "minNumberPost": None,
                "sessionId": "buscador", "requestLanguage": "en"}
            ofertas = json.loads(http_get(
                "https://europa.eu/eures/api/jv-searchengine/public/jv-search/search", timeout=60,
                cabeceras={"Content-Type": "application/json"}, datos=json.dumps(peticion).encode())).get("jvs") or []
            for j in ofertas:
                if j["id"] in vistas:
                    continue
                vistas.add(j["id"])
                codigos = [c for c in (j.get("locationMap") or {}).get(pais) or [] if c]
                texto = f"{j.get('title')} {j.get('description')}"
                salida.append(_oferta(
                    id=f"eures:{j['id']}", fuente="eures",
                    url=f"https://europa.eu/eures/portal/jv-se/jv-details/{urllib.parse.quote(j['id'])}?lang=en",
                    titulo=j.get("title") or "", empresa=(j.get("employer") or {}).get("name") or "",
                    ubicacion=_nombre_zona(codigos[0]) if codigos else donde["nombre"],
                    remoto_fuente=None if A_DISTANCIA.search(texto) else False,
                    descripcion=j.get("description") or "", publicada=_fecha((j.get("creationDate") or 0) / 1000),
                    contrato_fuente=", ".join(j.get("positionScheduleCodes") or [])))
            time.sleep(0.5)
            if len(ofertas) < por_pagina:
                break
    return salida


def _nombre_zona(codigo):
    """ES511 -> "Barcelona, Cataluña" """
    nombres = [REGIONES_UE.get(c) for c in (codigo, codigo[:4]) if len(c) > 2]
    return ", ".join(dict.fromkeys(n for n in nombres if n)) or codigo


def _codigos_zona(pais, zonas):
    """Regiones de EURES que cubren las zonas. Si alguna zona no se reconoce (p. ej. un pueblo), todo el país."""
    codigos = set()
    for z in zonas:
        de_z = {c[:4].lower() for c, n in REGIONES_UE.items() if c.startswith(pais) and len(c) >= 4 and en_zona(n, [z])}
        if not de_z:
            return [pais.lower()]
        codigos |= de_z
    return sorted(codigos) or [pais.lower()]


ADZUNA = {"ES": "EUR", "FR": "EUR", "DE": "EUR", "IT": "EUR", "NL": "EUR", "BE": "EUR", "AT": "EUR", "GB": "GBP",
          "US": "USD", "CA": "CAD", "AU": "AUD", "NZ": "NZD", "BR": "BRL", "MX": "MXN", "CH": "CHF", "PL": "PLN",
          "IN": "INR", "SG": "SGD", "ZA": "ZAR"}


def adzuna(consultas, donde, paginas=2):
    """https://developer.adzuna.com — necesita ADZUNA_APP_ID y ADZUNA_APP_KEY en .env (gratis)."""
    app_id, app_key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not (app_id and app_key):
        raise RuntimeError("faltan ADZUNA_APP_ID y ADZUNA_APP_KEY en .env")
    if donde["pais"] not in ADZUNA:
        raise RuntimeError(f"Adzuna no cubre {donde['nombre']}")
    misma_moneda = ADZUNA[donde["pais"]] == donde["moneda"]
    vistas, salida = set(), []
    for q in consultas:
        for zona in donde.get("zonas") or [""]:
            for p in range(1, paginas + 1):
                params = {"app_id": app_id, "app_key": app_key, "what": q, "results_per_page": 50,
                          "content-type": "application/json", **({"where": zona} if zona else {})}
                url = (f"https://api.adzuna.com/v1/api/jobs/{donde['pais'].lower()}/search/{p}?"
                       + urllib.parse.urlencode(params))
                ofertas = json.loads(http_get(url)).get("results", [])
                for j in ofertas:
                    if j["id"] in vistas:
                        continue
                    vistas.add(j["id"])
                    salida.append(_oferta(
                        id=f"adzuna:{j['id']}", fuente="adzuna", url=j.get("redirect_url", ""),
                        titulo=j.get("title", ""), empresa=(j.get("company") or {}).get("display_name", ""),
                        ubicacion=(j.get("location") or {}).get("display_name", ""), remoto_fuente=None,
                        descripcion=j.get("description", ""), publicada=(j.get("created") or "")[:10],
                        contrato_fuente=" ".join(filter(None, [j.get("contract_type"), j.get("contract_time")])),
                        salario_min=j.get("salary_min") if misma_moneda else None,
                        salario_max=j.get("salary_max") if misma_moneda else None))
                if len(ofertas) < 50:
                    break
    return salida


# ---------------------------------------------------------------- Remoto

def himalayas(consultas, donde, paginas=2):
    """https://himalayas.app/jobs/api — solo las que admiten a alguien de tu país."""
    vistas, salida, ingles = set(), [], donde["ingles"]
    for q in consultas:
        for p in range(1, paginas + 1):
            url = "https://himalayas.app/jobs/api/search?" + urllib.parse.urlencode(
                {"q": q, "country": donde["pais"], "page": p})
            for j in json.loads(http_get(url)).get("jobs", []):
                if j["guid"] in vistas:
                    continue
                vistas.add(j["guid"])
                paises = j.get("locationRestrictions") or []
                ubic = ("Worldwide" if not paises else ingles if paises == [ingles] else
                        f"{ingles} y {len(paises) - 1} países más" if ingles in paises else ", ".join(paises[:5]))
                anual = j.get("salaryPeriod") in (None, "", "annual", "year", "yearly")
                sirve = anual and j.get("currency") == donde["moneda"]
                salida.append(_oferta(
                    id=f"himalayas:{j['guid']}", fuente="himalayas", url=j.get("applicationLink", ""),
                    titulo=j.get("title", ""), empresa=j.get("companyName", ""), ubicacion=ubic, remoto_fuente=True,
                    descripcion=j.get("description", ""), contrato_fuente=j.get("employmentType") or "",
                    publicada=_fecha(j.get("pubDate")), salario_min=j.get("minSalary") if sirve else None,
                    salario_max=j.get("maxSalary") if sirve else None))
    return salida


def jobicy(consultas, donde):
    """https://jobicy.com/api/v2/remote-jobs — filtrado por país."""
    geo = {"GB": "uk", "US": "usa", "TR": "turkiye"}.get(donde["pais"], donde["ingles"].lower().replace(" ", "-"))
    try:
        crudo = http_get(f"https://jobicy.com/api/v2/remote-jobs?count=100&geo={urllib.parse.quote(geo)}")
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            raise RuntimeError(f"Jobicy no tiene ofertas para {donde['nombre']}")
        raise
    salida = []
    for j in json.loads(crudo).get("jobs", []):
        if not any(coincide(q, j.get("jobTitle")) for q in consultas):
            continue
        tipo = j.get("jobType") or ""
        salida.append(_oferta(
            id=f"jobicy:{j['id']}", fuente="jobicy", url=j.get("url", ""), titulo=j.get("jobTitle", ""),
            empresa=j.get("companyName", ""), ubicacion=j.get("jobGeo", ""), remoto_fuente=True,
            descripcion=j.get("jobDescription", ""), publicada=(j.get("pubDate") or "")[:10],
            contrato_fuente=", ".join(tipo) if isinstance(tipo, list) else tipo))
    return salida


def remotive(consultas, donde):
    """https://remotive.com/api — pide no llamar más de unas pocas veces al día."""
    vistas, salida = set(), []
    for q in consultas:
        url = "https://remotive.com/api/remote-jobs?" + urllib.parse.urlencode({"search": q, "limit": 50})
        for j in json.loads(http_get(url)).get("jobs", []):
            if j["id"] in vistas:
                continue
            vistas.add(j["id"])
            salida.append(_oferta(
                id=f"remotive:{j['id']}", fuente="remotive", url=j.get("url", ""), titulo=j.get("title", ""),
                empresa=j.get("company_name", ""), ubicacion=j.get("candidate_required_location", ""),
                remoto_fuente=True, descripcion=j.get("description", ""),
                publicada=(j.get("publication_date") or "")[:10], contrato_fuente=j.get("job_type") or ""))
    return salida


def arbeitnow(consultas, donde, paginas=3):
    """https://www.arbeitnow.com/api/job-board-api — sobre todo Alemania; marca si es remoto."""
    salida = []
    for p in range(1, paginas + 1):
        for j in json.loads(http_get(f"https://www.arbeitnow.com/api/job-board-api?page={p}")).get("data", []):
            if not any(coincide(q, j.get("title")) for q in consultas):
                continue
            salida.append(_oferta(
                id=f"arbeitnow:{j.get('slug')}", fuente="arbeitnow", url=j.get("url", ""),
                titulo=j.get("title", ""), empresa=j.get("company_name", ""), ubicacion=j.get("location", ""),
                remoto_fuente=bool(j.get("remote")), descripcion=j.get("description", ""),
                publicada=_fecha(j.get("created_at"))))
    return salida


FUENTES = {"eures": eures, "adzuna": adzuna, "himalayas": himalayas, "jobicy": jobicy, "remotive": remotive,
           "arbeitnow": arbeitnow}


# ---------------------------------------------------------------- Páginas sueltas

def comprobar_abierta(url):
    """True si responde, False si 404/410 (oferta retirada), None si no se puede saber."""
    if not re.match(r"https?://", url or ""):
        return None
    m = re.search(r"europa\.eu/eures/portal/jv-se/jv-details/([^?/]+)", url)
    if m:  # la página de EURES siempre responde; la que sabe si la oferta existe es la API
        url = f"https://europa.eu/eures/api/jv-searchengine/public/jv/id/{m.group(1)}?requestLang=en"
    try:
        http_get(url, timeout=20)
        return True
    except urllib.error.HTTPError as e:
        return False if e.code in (404, 410) else None
    except Exception:
        return None


def leer_url(url):
    """Texto de una página de oferta para añadirla a mano. Muchos portales bloquean: entonces pega el texto."""
    if not re.match(r"https?://", url):
        raise ValueError("la URL tiene que empezar por http:// o https://")
    return limpiar_html(http_get(url))[:20000]


# ---------------------------------------------------------------- ¿Una oferta remota admite mi país?

_EUROPA = set("ES PT FR IT DE AT CH BE NL LU IE GB DK SE NO FI IS PL CZ SK HU RO BG GR HR SI EE LV LT MT CY".split())
_LATAM = set("MX AR CL CO PE UY PY BO EC VE BR CR PA GT HN SV NI DO CU PR".split())
_ASIA = set("IN CN JP KR SG PH ID MY TH VN HK TW PK BD LK".split())
AMBITOS = [("worldwide|anywhere|global|mundial", None), ("europe|europa|eu|european union|cet|cest", _EUROPA),
           ("emea", _EUROPA | {"AE", "SA", "QA", "IL", "TR", "EG", "MA", "ZA", "NG", "KE"}),
           ("usa|us|united states|u s", {"US"}), ("north america", {"US", "CA", "MX"}),
           ("latam|latin america|south america", _LATAM), ("americas", {"US", "CA"} | _LATAM),
           ("canada", {"CA"}), ("uk|united kingdom", {"GB"}), ("apac|asia", _ASIA | {"AU", "NZ"}),
           ("australia", {"AU"}), ("india", {"IN"}), ("brazil", {"BR"}), ("mexico", {"MX"}), ("philippines", {"PH"})]


def remoto_admite(ubicacion, pais, nombre="", ingles=""):
    """False solo si la oferta nombra otras zonas conocidas y ninguna incluye el país."""
    texto, alguna = normalizar(ubicacion), False
    if any(n and normalizar(n) in texto for n in (nombre, ingles)):
        return True
    for claves, paises in AMBITOS:
        if any(f" {c} " in texto for c in claves.split("|")):
            if paises is None or pais in paises:
                return True
            alguna = True
    return not alguna
