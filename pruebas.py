"""python -m unittest pruebas"""
import json
import unittest
from pathlib import Path

import analisis
import fuentes
from texto import coincide, en_zona


def prefs(consultas=(), excluir=(), zonas=()):
    p = json.loads((Path(__file__).parent / "preferencias.ejemplo.json").read_text(encoding="utf-8"))
    p["busqueda"].update(consultas=list(consultas), excluir=list(excluir))
    analisis.criterios_de(p)["modalidad"]["zonas"] = list(zonas)
    return p


def oferta(titulo, ubicacion="", remoto=False):
    return fuentes._oferta(id="eures:1", fuente="eures", titulo=titulo, ubicacion=ubicacion, remoto_fuente=remoto)


class Pruebas(unittest.TestCase):
    def test_titulos_de_cualquier_oficio(self):
        for busca, titulo in [("arquitecto", "ARQUITECTO/A SENIOR"), ("arquitecta técnica", "Técnico - Arquitecto/a Técnico/a"),
                              ("enfermera", "Enfermeros/as para residencia"), ("jefe de obra", "JEFE/A DE OBRA"),
                              ("profesor", "Profesoras de inglés"), ("camarero", "2 camareras"), ("architekt", "Architektin (m/w/d)"),
                              ("nurse", "Night Nurses"), ("C++", "Programador C++")]:
            self.assertTrue(coincide(busca, titulo), (busca, titulo))
        for busca, titulo in [("obra", "Colaborador"), ("arquitecto técnico", "Arquitecto senior"), ("", "Cocinero")]:
            self.assertFalse(coincide(busca, titulo), (busca, titulo))

    def test_zonas(self):
        for lugar, zona in [("Getafe, Madrid", "madrid"), ("Madrid, Comunidad de Madrid", "Madrid"), ("Málaga, Andalucía", "Malaga"),
                            ("Bizkaia/Vizcaya, País Vasco", "Vizcaya"), ("Frankfurt am Main", "Frankfurt"),
                            ("Alcobendas, Comunidad de Madrid", "Madrid")]:
            self.assertTrue(en_zona(lugar, [zona]), (lugar, zona))
        self.assertFalse(en_zona("Burgos, Castilla y León", ["León"]))
        self.assertFalse(en_zona("Barcelona, Cataluña", ["Madrid"]))

    def test_regiones_eures(self):
        self.assertEqual(fuentes._codigos_zona("ES", ["Madrid"]), ["es30"])
        self.assertEqual(fuentes._codigos_zona("ES", ["Madrid", "Getafe"]), ["es"])
        self.assertEqual(fuentes._codigos_zona("ES", []), ["es"])

    def test_remoto_por_pais(self):
        self.assertFalse(fuentes.remoto_admite("USA Only", "ES", "España", "Spain"))
        self.assertTrue(fuentes.remoto_admite("USA Only", "US", "Estados Unidos", "United States"))
        self.assertTrue(fuentes.remoto_admite("Europe, USA", "ES"))
        self.assertFalse(fuentes.remoto_admite("Europe", "MX"))
        self.assertTrue(fuentes.remoto_admite("LATAM", "MX"))

    def test_prefiltro(self):
        p = prefs(["arquitecto"], ["software"], ["Madrid"])
        self.assertIsNone(analisis.prefiltro(oferta("Arquitecta", "Madrid, Comunidad de Madrid"), p))
        self.assertIsNone(analisis.prefiltro(oferta("Arquitecta", "España"), p))
        self.assertIn("software", analisis.prefiltro(oferta("Arquitecto de Software", "Madrid"), p))
        self.assertIn("está en", analisis.prefiltro(oferta("Arquitecto", "Sevilla, Andalucía"), p))
        self.assertIn("título", analisis.prefiltro(oferta("Cocinero", "Madrid"), p))

    def test_puntuacion(self):
        p = prefs(["arquitecto"], zonas=["Madrid"])
        a = {"modalidad": "presencial", "ciudad": "Getafe", "provincia": "Madrid", "encaje": 90, "tipo_contrato": "indefinido",
             "jornada": "completa", "idioma_trabajo": "es", "tipo_empresa": "directa", "titulo": "Arquitecto"}
        o = oferta("Arquitecto", "Madrid")
        nota, veto, _ = analisis.puntuar(o, a, p)
        self.assertIsNone(veto)
        self.assertGreater(nota, 75)
        self.assertLess(analisis.puntuar(o, {**a, "encaje": 20}, p)[0], nota)
        self.assertIn("fuera de", analisis.puntuar(oferta("Arquitecto"), {**a, "ciudad": "Vigo", "provincia": "Pontevedra"}, p)[1])
        analisis.criterios_de(p)["empresa"]["vetadas"] = ["Estudio Malo"]
        self.assertIn("vetada", analisis.puntuar(o, {**a, "empresa": "Estudio Malo S.L."}, p)[1])

    def test_no_se_inventa_nada(self):
        perfil = {"experiencia": [{"empresa": "Hospital Norte"}], "proyectos": []}
        cv = analisis.validar_cv({"experiencia": [{"empresa": "Hospital Norte"}, {"empresa": "Inventada"}],
                                  "proyectos": [{"nombre": "Falso"}]}, perfil)
        self.assertEqual([e["empresa"] for e in cv["experiencia"]], ["Hospital Norte"])
        self.assertEqual(cv["proyectos"], [])


if __name__ == "__main__":
    unittest.main()
