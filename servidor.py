#!/usr/bin/env python3
"""Buscador de empleo local para cualquier profesión: busca ofertas, las puntúa según tus prioridades y propone un CV para cada una.

  python servidor.py            # abre http://localhost:8765
  python servidor.py --puerto 9000

Nada se envía solo: el CV y la carta se generan para que los revises, y el envío lo haces tú.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import threading
import traceback
import unicodedata
import urllib.parse
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import analisis
import ats
import fuentes

RAIZ = Path(__file__).resolve().parent
WEB = RAIZ / "web"
DATOS = RAIZ / "datos"
PROPUESTAS = RAIZ / "propuestas"
PERFIL = RAIZ / "perfil.json"
PREFS = RAIZ / "preferencias.json"
PREFS_EJEMPLO = RAIZ / "preferencias.ejemplo.json"
DB = DATOS / "ofertas.db"
BLOQUEO = threading.Lock()
ESTADOS = ["nueva", "analizada", "descartada", "propuesta", "enviada", "entrevista", "rechazada", "cerrada"]


def cargar_env():
    env = RAIZ / ".env"
    if env.exists():
        for linea in env.read_text(encoding="utf-8").splitlines():
            if "=" in linea and not linea.lstrip().startswith("#"):
                k, v = linea.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def guardar_json(ruta, datos):
    ruta.write_text(json.dumps(datos, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def prefs():
    return analisis.leer_json(PREFS) or analisis.leer_json(PREFS_EJEMPLO, {})


def perfil():
    return analisis.leer_json(PERFIL, {})


# ---------------------------------------------------------------- Base de datos

def db():
    DATOS.mkdir(exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("""CREATE TABLE IF NOT EXISTS ofertas (
        id TEXT PRIMARY KEY, fuente TEXT, url TEXT, titulo TEXT, empresa TEXT, ubicacion TEXT,
        remoto_fuente INTEGER, descripcion TEXT, publicada TEXT, salario_min REAL, salario_max REAL,
        encontrada TEXT, analisis TEXT, puntuacion REAL, veto TEXT, desglose TEXT,
        estado TEXT DEFAULT 'nueva', abierta INTEGER, comprobada TEXT, cv TEXT, notas TEXT, actualizada TEXT,
        contrato_fuente TEXT)""")
    return con


def fila(r):
    o = dict(r)
    for k in ("analisis", "desglose", "cv"):
        o[k] = json.loads(o[k]) if o.get(k) else None
    return o


def ahora():
    return dt.datetime.now().isoformat(timespec="seconds")


def insertar(ofertas):
    """Guarda las ofertas nuevas. Las que no pasan el prefiltro entran ya descartadas, con el motivo."""
    p = prefs()
    nuevas = descartadas = 0
    with db() as con:
        for o in ofertas:
            veto = analisis.prefiltro(o, p)
            cur = con.execute(
                """INSERT OR IGNORE INTO ofertas (id, fuente, url, titulo, empresa, ubicacion, remoto_fuente,
                   descripcion, publicada, salario_min, salario_max, encontrada, actualizada, estado, veto,
                   contrato_fuente) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (o["id"], o["fuente"], o["url"], o["titulo"], o["empresa"], o["ubicacion"],
                 None if o["remoto_fuente"] is None else int(o["remoto_fuente"]), o["descripcion"],
                 o["publicada"], o["salario_min"], o["salario_max"], ahora(), ahora(),
                 "descartada" if veto else "nueva", veto, o["contrato_fuente"]))
            nuevas += cur.rowcount
            descartadas += cur.rowcount if veto else 0
    return {"nuevas": nuevas - descartadas, "descartadas": descartadas}


def repuntuar(con, o, p):
    punt, veto, desglose = analisis.puntuar(o, o.get("analisis"), p)
    estado = o["estado"]
    # "descartada" sin veto es que la descartaste tú: no se toca
    if o.get("analisis") and (estado in ("nueva", "analizada") or (estado == "descartada" and o.get("veto"))):
        estado = "descartada" if veto else "analizada"
    con.execute("UPDATE ofertas SET puntuacion=?, veto=?, desglose=?, estado=? WHERE id=?",
                (punt, veto, json.dumps(desglose, ensure_ascii=False), estado, o["id"]))


# ---------------------------------------------------------------- Acciones

def accion_buscar(_):
    p = prefs()
    b, donde = p.get("busqueda", {}), analisis.donde(p)
    consultas = b.get("consultas")
    if not consultas:
        raise RuntimeError("Di primero qué buscas: Preferencias > Búsqueda, o pulsa allí «Sugerir según mi perfil»")
    informe = {}
    for nombre in b.get("fuentes") or ["eures"]:
        try:
            lista = fuentes.FUENTES[nombre](consultas, donde)
            informe[nombre] = {"encontradas": len(lista), **insertar(lista)}
        except Exception as e:
            informe[nombre] = {"error": str(e)[:300]}
    return informe


def cribar_pendientes(perf, maximo=150):
    with db() as con:
        filas = [fila(r) for r in con.execute("SELECT * FROM ofertas WHERE analisis IS NULL AND estado='nueva' AND "
                                              "fuente<>'manual' ORDER BY publicada DESC LIMIT ?", (maximo,))]
    if not filas:
        return
    try:
        fuera = analisis.cribar(filas, perf)
    except Exception:  # es solo un ahorro: si falla, se analizan todas
        return traceback.print_exc()
    with db() as con:
        con.executemany("UPDATE ofertas SET estado='descartada', veto='Es de otra profesión' WHERE id=?",
                        [(i,) for i in fuera])


def accion_analizar(cuerpo):
    lote = int(cuerpo.get("lote") or 8)
    maximo = int(cuerpo.get("max") or 24)
    p, perf = prefs(), perfil()
    if not cuerpo.get("ids"):
        if not (perf.get("titular") or perf.get("experiencia") or perf.get("formacion")):
            raise RuntimeError("Rellena antes tu perfil (pestaña Perfil): las ofertas se comparan con él")
        cribar_pendientes(perf)
    with db() as con:
        if cuerpo.get("ids"):
            marcas = ",".join("?" * len(cuerpo["ids"]))
            pendientes = [fila(r) for r in con.execute(f"SELECT * FROM ofertas WHERE id IN ({marcas})", cuerpo["ids"])]
        else:
            pendientes = [fila(r) for r in con.execute(
                "SELECT * FROM ofertas WHERE analisis IS NULL AND estado='nueva' ORDER BY publicada DESC LIMIT ?",
                (maximo,))]
    hechas, errores = 0, []
    for i in range(0, len(pendientes), lote):
        grupo = pendientes[i:i + lote]
        try:
            res = analisis.analizar_lote(grupo, perf, p)
        except Exception as e:
            errores.append(str(e)[:300])
            continue
        with db() as con:
            for o in grupo:
                a = res.get(o["id"])
                if not a:
                    continue
                o["analisis"] = a
                titulo, empresa = o["titulo"] or a.get("titulo"), o["empresa"] or a.get("empresa")
                con.execute("UPDATE ofertas SET analisis=?, titulo=?, empresa=?, actualizada=? WHERE id=?",
                            (json.dumps(a, ensure_ascii=False), titulo, empresa, ahora(), o["id"]))
                repuntuar(con, o, p)
                hechas += 1
    with db() as con:
        quedan = con.execute("SELECT COUNT(*) FROM ofertas WHERE analisis IS NULL AND estado='nueva'").fetchone()[0]
    return {"analizadas": hechas, "pendientes": quedan, "errores": errores}


def accion_repuntuar(_=None):
    p = prefs()
    with db() as con:
        for r in con.execute("SELECT * FROM ofertas WHERE analisis IS NOT NULL").fetchall():
            repuntuar(con, fila(r), p)
        # Lo que decidió el prefiltro se revisa con las preferencias nuevas
        for r in con.execute("SELECT * FROM ofertas WHERE analisis IS NULL AND (estado='nueva' OR "
                             "(estado='descartada' AND veto IS NOT NULL AND veto<>'Es de otra profesión'))").fetchall():
            veto = analisis.prefiltro(dict(r), p)
            con.execute("UPDATE ofertas SET estado=?, veto=? WHERE id=?",
                        ("descartada" if veto else "nueva", veto, r["id"]))
    return {"ok": True}


def accion_manual(cuerpo):
    url, texto = (cuerpo.get("url") or "").strip(), (cuerpo.get("texto") or "").strip()
    if not texto and url:
        try:
            texto = fuentes.leer_url(url)
        except Exception as e:
            raise RuntimeError(f"No he podido leer la página ({e}). Copia el texto de la oferta y pégalo.")
    if not texto:
        raise RuntimeError("Pon una URL o pega el texto de la oferta")
    oid = "manual:" + hashlib.sha1((url or texto[:2000]).encode("utf-8")).hexdigest()[:12]
    o = fuentes._oferta(id=oid, fuente="manual", url=url, titulo=cuerpo.get("titulo", ""),
                        empresa=cuerpo.get("empresa", ""), descripcion=texto)
    o["descripcion"] = texto[:20000]
    insertar([o])
    return {"id": oid, **accion_analizar({"ids": [oid], "lote": 1})}


def accion_estado(oid, cuerpo):
    estado = cuerpo.get("estado")
    if estado not in ESTADOS:
        raise RuntimeError(f"Estado no válido: {estado}")
    with db() as con:
        con.execute("UPDATE ofertas SET estado=?, notas=COALESCE(?, notas), actualizada=?, "
                    "veto=NULL WHERE id=?",  # decisión tuya: se borra el motivo automático
                    (estado, cuerpo.get("notas"), ahora(), oid))
    return {"ok": True}


def accion_comprobar(oid, _):
    with db() as con:
        o = fila(con.execute("SELECT * FROM ofertas WHERE id=?", (oid,)).fetchone())
        abierta = fuentes.comprobar_abierta(o["url"])
        estado = "cerrada" if abierta is False else o["estado"]
        con.execute("UPDATE ofertas SET abierta=?, comprobada=?, estado=? WHERE id=?",
                    (None if abierta is None else int(abierta), ahora(), estado, oid))
    return {"abierta": abierta, "estado": estado}


def carpeta_propuesta(oid):
    return PROPUESTAS / oid.replace(":", "_")


def nombre_pdf(oid):
    nombre = (perfil().get("contacto") or {}).get("nombre") or "CV"
    with db() as con:
        fila = con.execute("SELECT empresa FROM ofertas WHERE id=?", (oid,)).fetchone()
    partes = [nombre, "CV"] + ([fila[0]] if fila and fila[0] else [])
    limpio = lambda x: re.sub(r"[^A-Za-z0-9]+", "_", unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode()).strip("_")
    return "_".join(limpio(x) for x in partes if limpio(x)) + ".pdf"


def escribir_cv(oid, cv):
    perf = perfil()
    carpeta = carpeta_propuesta(oid)
    carpeta.mkdir(parents=True, exist_ok=True)
    cv["generado"] = ahora()
    guardar_json(carpeta / "cv.json", cv)
    (carpeta / "cv.html").write_text(analisis.render_cv(cv, perf), encoding="utf-8")
    (carpeta / "carta.txt").write_text(cv.get("carta") or "", encoding="utf-8")
    pdf_error = None
    try:
        analisis.html_a_pdf(carpeta / "cv.html", carpeta / "cv.pdf")
    except Exception as e:
        pdf_error = str(e)
    cv["ats"] = ats.revisar(cv, perf, html=(carpeta / "cv.html").read_text(encoding="utf-8"),
                            ruta_pdf=carpeta / "cv.pdf", config=analisis.config())
    guardar_json(carpeta / "cv.json", cv)
    with db() as con:
        con.execute("UPDATE ofertas SET cv=?, estado=CASE WHEN estado IN ('nueva','analizada','descartada') "
                    "THEN 'propuesta' ELSE estado END, actualizada=? WHERE id=?",
                    (json.dumps(cv, ensure_ascii=False), ahora(), oid))
    return {"ok": True, "pdf_error": pdf_error}


def accion_cv(oid, _):
    perf = perfil()
    if not perf.get("experiencia") and not perf.get("proyectos"):
        raise RuntimeError("El perfil está vacío. Rellénalo en la pestaña Perfil.")
    with db() as con:
        o = fila(con.execute("SELECT * FROM ofertas WHERE id=?", (oid,)).fetchone())
    cv = analisis.generar_cv(o, o.get("analisis"), perf)
    return escribir_cv(oid, cv)


def accion_cv_editado(oid, cuerpo):
    return escribir_cv(oid, analisis.validar_cv(cuerpo, perfil()))


def accion_importar(cuerpo):
    datos = analisis.perfil_desde_texto(cuerpo.get("texto") or "")
    perf = perfil()
    for k in ("titular", "resumen", "experiencia", "proyectos", "formacion", "certificaciones", "idiomas", "habilidades"):
        if datos.get(k):
            perf[k] = datos[k]
    contacto = perf.setdefault("contacto", {})
    for k, v in (datos.get("contacto") or {}).items():
        if v and not contacto.get(k):
            contacto[k] = v
    guardar_json(PERFIL, perf)
    return perf


def accion_sugerir(_):
    perf = perfil()
    if not (perf.get("titular") or perf.get("experiencia") or perf.get("formacion")):
        raise RuntimeError("Rellena antes tu perfil (pestaña Perfil)")
    return analisis.sugerir_busqueda(perf, prefs())


# ---------------------------------------------------------------- HTTP

class Manejador(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(WEB), **k)

    def log_message(self, *_):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")  # que el navegador no sirva un app.js viejo
        super().end_headers()

    def responder(self, datos, codigo=200):
        cuerpo = json.dumps(datos, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        if codigo >= 400:  # puede quedar cuerpo sin leer: no se reutiliza la conexión
            self.send_header("Connection", "close")
        self.end_headers()
        self.enviar(cuerpo)

    def enviar(self, datos):
        """En trozos: en Windows, un envío grande de una vez se queda a veces a medias."""
        for i in range(0, len(datos), 65536):
            self.wfile.write(datos[i:i + 65536])

    def cuerpo(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def ruta(self):
        return urllib.parse.unquote(urllib.parse.urlparse(self.path).path)

    def ajena(self):
        """Corta las peticiones que otra web abierta en el navegador haga a este servidor (leería tu perfil)."""
        local = {f"{h}:{self.server.server_port}" for h in ("localhost", "127.0.0.1")}
        origen = self.headers.get("Origin")
        if self.headers.get("Host") in local and (not origen or origen.removeprefix("http://") in local):
            return False
        self.responder({"error": "origen no permitido"}, 403)
        return True

    def do_GET(self):
        if self.ajena():
            return
        ruta = self.ruta()
        try:
            if ruta == "/api/preferencias":
                return self.responder(prefs())
            if ruta == "/api/perfil":
                return self.responder(perfil())
            if ruta == "/api/ofertas":
                with db() as con:
                    filas = [fila(r) for r in con.execute(
                        "SELECT * FROM ofertas ORDER BY puntuacion IS NULL, puntuacion DESC, encontrada DESC")]
                for o in filas:
                    o["descripcion"] = (o["descripcion"] or "")[:6000]
                return self.responder({"ofertas": filas, "estados": ESTADOS})
            if ruta.startswith("/propuesta/"):  # /propuesta/<id>/cv.pdf
                _, _, oid, archivo = ruta.split("/", 3)
                destino = carpeta_propuesta(oid) / archivo
                if archivo in ("cv.html", "cv.pdf", "carta.txt") and destino.exists():
                    tipo = {"html": "text/html", "pdf": "application/pdf", "txt": "text/plain"}[archivo.rsplit(".", 1)[1]]
                    datos = destino.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", tipo + "; charset=utf-8")
                    self.send_header("Content-Length", str(len(datos)))
                    if archivo == "cv.pdf":  # nombre con el que se guarda: los ATS y los reclutadores lo ven
                        self.send_header("Content-Disposition", f'inline; filename="{nombre_pdf(oid)}"')
                    self.end_headers()
                    return self.enviar(datos)
                return self.responder({"error": "no existe"}, 404)
        except Exception as e:
            traceback.print_exc()
            return self.responder({"error": str(e)}, 500)
        return super().do_GET()

    def do_PUT(self):
        if self.ajena():
            return
        ruta = self.ruta()
        try:
            if ruta == "/api/preferencias":
                guardar_json(PREFS, self.cuerpo())
                return self.responder(accion_repuntuar())
            if ruta == "/api/perfil":
                guardar_json(PERFIL, self.cuerpo())
                return self.responder({"ok": True})
            if ruta.startswith("/api/ofertas/") and ruta.endswith("/cv"):
                return self.responder(accion_cv_editado(ruta.split("/")[3], self.cuerpo()))
        except Exception as e:
            traceback.print_exc()
            return self.responder({"error": str(e)}, 500)
        self.responder({"error": "no existe"}, 404)

    def do_POST(self):
        if self.ajena():
            return
        ruta = self.ruta()
        simples = {"/api/buscar": accion_buscar, "/api/analizar": accion_analizar, "/api/manual": accion_manual,
                   "/api/perfil/importar": accion_importar, "/api/sugerir": accion_sugerir}
        por_oferta = {"estado": accion_estado, "comprobar": accion_comprobar, "cv": accion_cv}
        try:
            cuerpo = self.cuerpo()
            if ruta in simples:
                with BLOQUEO:  # una tarea pesada a la vez
                    return self.responder(simples[ruta](cuerpo))
            partes = ruta.split("/")
            if len(partes) == 5 and partes[2] == "ofertas" and partes[4] in por_oferta:
                return self.responder(por_oferta[partes[4]](partes[3], cuerpo))
        except Exception as e:
            traceback.print_exc()
            return self.responder({"error": str(e)}, 500)
        self.responder({"error": "no existe"}, 404)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puerto", type=int, default=8765)
    ap.add_argument("--sin-navegador", action="store_true")
    args = ap.parse_args()
    cargar_env()
    db().close()
    url = f"http://localhost:{args.puerto}"
    srv = ThreadingHTTPServer(("127.0.0.1", args.puerto), Manejador)
    print(f"Abierto en {url}  (Ctrl+C para parar)")
    if not args.sin_navegador:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
