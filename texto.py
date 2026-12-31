"""Comparación de textos sin depender del idioma ni del oficio: tildes, género, plural y zonas."""
import re
import unicodedata

VACIAS = set("de del la las el los y e o a en para por con the of and for in to und der die das im fur mit et du des le d l "
             "m w f x h i".split())
PREFIJOS_ZONA = re.compile(r"^(comunidad de|comunitat|provincia de|principado de|region de|comunidad foral de) ")


def normalizar(texto):
    """minúsculas, sin tildes, signos como espacios (salvo + y # de C++ / C#), con un espacio a cada lado."""
    t = unicodedata.normalize("NFKD", str(texto or "")).casefold()
    t = "".join(c for c in t if not unicodedata.combining(c))
    palabras = re.sub(r'[^\w+#]+|_', ' ', t).split()
    return f" {' '.join(palabras)} "


def contiene(texto_norm, palabra):
    p = normalizar(palabra).strip()
    if not p:
        return False
    return f" {p} " in texto_norm or f" {p.replace(' ', '')} " in texto_norm


def raiz(p):
    """arquitecto, arquitecta, arquitectos -> arquitect"""
    for fin in ("os", "as", "es", "s", "o", "a", "e"):
        if p.endswith(fin) and len(p) - len(fin) >= 3:
            return p[:-len(fin)]
    return p


def coincide(expresion, titulo):
    """¿Están todas las palabras de la expresión en el título, en cualquier orden, género o número?

    "arquitecta técnica" coincide con "Arquitecto/a Técnico/a"; "obra" no coincide con "Colaborador".
    """
    palabras = [p for p in normalizar(expresion).split() if p not in VACIAS]
    raices = [raiz(p) for p in normalizar(titulo).split()]

    def esta(p):
        r = raiz(p)
        return any(t == r or (len(r) >= 5 and t.startswith(r)) for t in raices)
    return bool(palabras) and all(esta(p) for p in palabras)


def en_zona(lugar, zonas):
    """¿El lugar ("Getafe, Comunidad de Madrid") está en alguna zona ("Madrid")?

    La última parte suele ser la región y se compara entera, para que "León" no incluya toda "Castilla y León".
    """
    partes = [normalizar(p).strip() for p in re.split(r"[,/()|;]", str(lugar or "")) if p.strip()]
    partes = [PREFIJOS_ZONA.sub("", p) for p in partes]
    for z in zonas:
        z = PREFIJOS_ZONA.sub("", normalizar(z).strip())
        if not z:
            continue
        if z in partes or any(f" {z} " in f" {p} " for p in (partes[:-1] if len(partes) > 1 else partes)):
            return True
    return False
