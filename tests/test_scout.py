import gzip
import json
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

from scout import buscador, carga, perfiles
from scout.base import abrir, leer_ajuste
from scout.config import CONTADORES
from scout.consulta import interpretar
from scout.puntajes import Indice, pierna_habil
from scout.servidor import Aplicacion, crear
from scout.statsbomb import extraer


def tramo(posicion, desde="00:00", hasta=None, p1=1, p2=None):
    return {"position_id": posicion, "from": desde, "to": hasta, "from_period": p1, "to_period": p2}


def jugador(id_, nombre, *tramos, apodo=None):
    return {"player_id": id_, "player_name": nombre, "player_nickname": apodo,
            "country": {"name": "Argentina"}, "positions": list(tramos)}


def evento(tipo, id_=1, periodo=1, lugar=(60, 40), **extra):
    return {"type": {"name": tipo}, "period": periodo, "player": {"id": id_}, "location": list(lugar), **extra}


def equipo(*jugadores):
    return [{"team_id": 9, "lineup": list(jugadores)}]


class Extraccion(unittest.TestCase):
    def sacar(self, *eventos, tramos=(tramo(14),)):
        base = [evento("Half End", periodo=2)]
        return extraer([*base, *eventos], equipo(jugador(1, "Uno", *tramos)))[0]

    def test_minutos_no_cuentan_descuento_y_suman_tramos(self):
        self.assertEqual(self.sacar()["minutosJugados"], 90)
        f = self.sacar(tramos=(tramo(14, "00:00", "47:30", 1, 1), tramo(21, "45:00", "70:00", 2, 2)))
        self.assertEqual((f["minutosJugados"], f["puesto"]), (70, "mediocentro"))
        self.assertEqual(self.sacar(tramos=(tramo(14, "93:00", None, 2),))["minutosJugados"], 1)

    def test_alargue_llega_a_120_y_suplente_sin_jugar_no_aparece(self):
        filas = extraer([evento("Half End", periodo=4)],
                        equipo(jugador(1, "Uno", tramo(1)), jugador(2, "Banco")))
        self.assertEqual([(f["idJugador"], f["minutosJugados"]) for f in filas], [(1, 120)])

    def test_goles_y_definicion_por_penales(self):
        def tiro(periodo, tipo):
            return evento("Shot", periodo=periodo, shot={"outcome": {"name": "Goal"}, "type": {"name": tipo},
                                                          "statsbomb_xg": 0.3})
        f = self.sacar(tiro(1, "Open Play"), tiro(2, "Penalty"), tiro(5, "Penalty"))
        self.assertEqual((f["goles"], f["golesSinPenal"], f["tiros"], f["xg"]), (2, 1, 1, 0.3))
        self.assertEqual(f["minutosJugados"], 90)

    def test_pases(self):
        f = self.sacar(
            evento("Pass", **{"pass": {"end_location": [90, 40], "goal_assist": True, "body_part": {"name": "Left Foot"}}}),
            evento("Pass", **{"pass": {"end_location": [90, 40], "outcome": {"name": "Incomplete"}}}),
            evento("Pass", **{"pass": {"end_location": [50, 40]}}))
        self.assertEqual([f[k] for k in ("pasesIntentados", "pasesCompletados", "pasesProgresivos", "asistencias",
                                         "pasesClave", "pasesIzquierda")], [3, 2, 1, 1, 1, 1])

    def test_duelos_suman_aereos_entradas_y_regates(self):
        f = self.sacar(
            evento("Duel", duel={"type": {"name": "Aerial Lost"}}),
            evento("Clearance", clearance={"aerial_won": True}),
            evento("Duel", duel={"type": {"name": "Tackle"}, "outcome": {"name": "Success In Play"}}),
            evento("Dribble", dribble={"outcome": {"name": "Incomplete"}}))
        self.assertEqual([f[k] for k in ("duelosDisputados", "duelosGanados", "aereosDisputados", "aereosGanados",
                                         "entradasGanadas", "despejes")], [4, 2, 2, 1, 1, 1])

    def test_recuperacion_fallida_no_cuenta(self):
        f = self.sacar(evento("Ball Recovery"), evento("Ball Recovery", ball_recovery={"recovery_failure": True}))
        self.assertEqual(f["recuperaciones"], 1)


def fila(id_, nombre, puesto="mediocentro", minutos=90, equipo_=1, pais="Argentina", completo=None, **datos):
    base = dict.fromkeys(CONTADORES, 0) | {"pasesIntentados": 40, "pasesCompletados": 30, "pasesDerecha": 30}
    return base | {"idJugador": id_, "idEquipo": equipo_, "nombre": nombre, "nombreCompleto": completo or nombre,
                   "nacionalidad": pais, "puesto": puesto, "minutosJugados": minutos, "xg": 0.0} | datos


def partido(id_, version="v1"):
    def lado(l, i, nombre):
        return {f"{l}_team_id": i, f"{l}_team_name": nombre, "country": {"name": "Spain"}}
    return {"match_id": id_, "match_date": "2016-01-10", "home_score": 1, "away_score": 0,
            "match_status": "available", "last_updated": version,
            "home_team": lado("home", 1, "Leicester City"), "away_team": lado("away", 2, "Real Madrid")}


PLANTEL = [
    fila(1, "N'Golo Kanté", recuperaciones=12, intercepciones=5, pais="France"),
    fila(2, "Zurdo Quitador", recuperaciones=10, intercepciones=4, pasesIzquierda=30, pasesDerecha=0),
    fila(3, "Zurdo Tranquilo", recuperaciones=2, pasesIzquierda=30, pasesDerecha=0, perdidas=3),
    fila(4, "Diestro Medio", recuperaciones=6, intercepciones=2),
    fila(5, "Goleador Nato", "delantero", goles=2, golesSinPenal=2, xg=1.0, equipo_=2),
    fila(6, "Punta Flojo", "delantero", equipo_=2, perdidas=4),
    fila(7, "Sergio Ramos", "central", equipo_=2, aereosDisputados=5, aereosGanados=5, duelosDisputados=5, duelosGanados=5),
    fila(8, "Central Bajo", "central", aereosDisputados=5, duelosDisputados=5),
]


def base_de_prueba(ruta=":memory:"):
    con = abrir(ruta)
    datos = {"nombre": "La Liga", "pais": "España", "temporada": "2015/16", "ambito": "ligas"}
    temporada = carga._registrar_competicion(con, (11, 27), datos)
    for n in range(12):
        filas = PLANTEL + ([fila(99, "Pocos Minutos", recuperaciones=50)] if n == 0 else [])
        carga.guardar_partido(con, temporada, partido(n), filas)
    return con


class Busqueda(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = base_de_prueba()
        cls.i = Indice(cls.con)

    def nombres(self, texto, **filtros):
        return [r["nombre"] for r in buscador.buscar(self.i, texto, filtros)["resultados"]]

    def test_ordena_por_lo_pedido(self):
        self.assertEqual(self.nombres("mediocampista zurdo con muchas recuperaciones"), ["Zurdo Quitador", "Zurdo Tranquilo"])
        self.assertEqual(self.nombres("DELANTERO GOLEADOR")[0], "Goleador Nato")
        self.assertEqual(self.nombres("volante que no pierda la pelota")[-1], "Zurdo Tranquilo")

    def test_pocos_minutos_no_se_evalua_pero_se_informa(self):
        r = buscador.buscar(self.i, "mediocampista")
        self.assertNotIn("Pocos Minutos", [x["nombre"] for x in r["resultados"]])
        self.assertEqual(r["pocosMinutos"], 1)

    def test_vacia_devuelve_todos(self):
        self.assertEqual(len(self.nombres("")), 8)

    def test_parecidos_no_incluye_al_mismo(self):
        r = self.nombres("parecido a kante")
        self.assertEqual(r[0], "Zurdo Quitador")
        self.assertNotIn("N'Golo Kanté", r)
        self.assertEqual(self.nombres("como Kante pero zurdo")[0], "Zurdo Quitador")

    def test_filtros_pisan_al_texto(self):
        self.assertEqual(set(self.nombres("delantero", puestos=["central"])), {"Sergio Ramos", "Central Bajo"})

    def test_edad_sin_dato_se_excluye_y_avisa(self):
        r = buscador.buscar(self.i, "mediocampista sub 23")
        self.assertEqual((r["total"], r["sinDato"]), (0, 4))

    def test_equipo_jugador_y_pais(self):
        self.assertEqual(self.nombres("Sergio Ramos"), ["Sergio Ramos"])
        self.assertIn("Goleador Nato", self.nombres("delanteros del Real Madrid"))
        self.assertEqual(self.nombres("mediocentro francés"), ["N'Golo Kanté"])

    def test_ficha_y_comparacion(self):
        f = buscador.ficha(self.i, "1-ligas")
        self.assertEqual((f["minutos"], f["partidos"]), (1080, 12))
        self.assertTrue(f["parecidos"])
        self.assertIsNone(buscador.ficha(self.i, "nada"))
        self.assertIsNone(buscador.comparar(self.i, "1-ligas", None))
        self.assertIsNone(buscador.comparar(self.i, "1-ligas", "7-ligas")["parecido"])
        self.assertEqual(buscador.ficha(self.i, "99-ligas")["claves"][0]["percentil"], None)


class Interpretacion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.i = Indice(base_de_prueba())

    def test_casos(self):
        casos = {
            "defensor central de más de 1,85": {"puestos": ["central"], "alturaMin": 1.85, "edadMin": None},
            "central de mas de 185 cm": {"alturaMin": 1.85, "edadMin": None},
            "extremo menor de 23 años": {"puestos": ["extremo"], "edadMax": 22},
            "lateral entre 20 y 25 años": {"edadMin": 20, "edadMax": 25},
            "delantero con más de 10 goles": {"minimos": {"goles": 11}, "metricas": []},
            "arquero que salga del arco": {"puestos": ["arquero"], "metricas": ["salidas"]},
            "mediocampista defensivo": {"puestos": ["mediocentro"], "metricas": []},
            "central fuerte de arriba y con buen pie": {"metricas": ["aereos", "volumenAereo", "precisionPase"]},
            "volante con recuperasiones": {"metricas": ["recuperaciones"]},
            "extremo de la Premier League": {"competicion": "Premier League"},
            "enganche brasileño del mundial": {"nacionalidades": ["Brasil"], "competicion": "Mundial"},
        }
        for texto, esperado in casos.items():
            with self.subTest(texto):
                r = interpretar(texto, self.i)
                self.assertEqual({k: r[k] for k in esperado}, esperado)
                self.assertEqual(r["noEntendido"], [])

    def test_lo_que_no_entiende_se_informa(self):
        self.assertEqual(interpretar("mediocampista rubio", self.i)["noEntendido"], ["rubio"])
        self.assertEqual(interpretar("parecido a Riquelme", self.i)["noEntendido"], ["riquelme"])
        r = interpretar("volante sin goles", self.i)
        self.assertEqual((r["metricas"], r["noEntendido"]), ([], ["sin goles"]))


class Carga(unittest.TestCase):
    COMPETICION = {(11, 27): {"nombre": "La Liga", "pais": "España", "temporada": "2015/16", "ambito": "ligas"}}

    def correr(self, con, partidos, falla=()):
        pedidos = []

        def bajar(url, intentos=4):
            pedidos.append(url)
            if "/matches/" in url:
                return json.dumps(partidos).encode()
            if any(f"/{f}.json" in url for f in falla):
                raise urllib.error.URLError("sin red")
            if "/events/" in url:
                return json.dumps([evento("Half End", periodo=2)]).encode()
            if "/lineups/" in url:
                return json.dumps([{"team_id": 1, "lineup": [jugador(1, "Uno", tramo(14))]}]).encode()
            return gzip.compress(b"player_id,name,date_of_birth\n")
        with mock.patch.object(carga, "descargar", bajar):
            return carga.actualizar(con, competiciones=self.COMPETICION), pedidos

    def test_incremental_retoma_y_corrige(self):
        con = abrir(":memory:")
        r, _ = self.correr(con, [partido(1), partido(2)], falla=(2,))
        self.assertEqual((r["partidos"], len(r["errores"])), (1, 1))
        self.assertTrue(carga.esta_vencida(con))
        r, _ = self.correr(con, [partido(1), partido(2)])
        self.assertEqual((r["partidos"], r["errores"]), (1, []))
        self.assertFalse(carga.esta_vencida(con))
        r, _ = self.correr(con, [partido(1, "v2"), partido(2)])
        self.assertEqual(r["partidos"], 1)
        self.assertEqual(con.execute("select count(*) from estadisticas_jugador_partido").fetchone()[0], 2)
        self.assertIsNotNone(leer_ajuste(con, "actualizado"))


class Perfiles(unittest.TestCase):
    def tm(self, id_, nombre, pais="Argentina", nacio="1990-05-01", posicion="Midfield"):
        return {"player_id": id_, "name": nombre, "country_of_citizenship": pais, "date_of_birth": nacio,
                "height_in_cm": "180", "position": posicion}

    def test_solo_cruza_si_hay_un_unico_candidato(self):
        con = base_de_prueba()
        n = perfiles.enriquecer(con, [
            self.tm("a", "N’Golo Kanté".replace("’", "'"), "France", "1991-03-29"),
            self.tm("b", "Diestro Medio"), self.tm("c", "Diestro Medio", nacio="1988-01-01"),
            self.tm("d", "Zurdo Quitador", "Spain"),
            self.tm("e", "Goleador Nato", nacio="2010-01-01"),
            self.tm("f", "Sergio Ramos", posicion="Goalkeeper")])
        self.assertEqual(n, 1)
        c = Indice(con).campanas
        self.assertEqual((c["1-ligas"]["edad"], c["1-ligas"]["estatura"]), (24, 1.8))
        self.assertTrue(all(c[f"{i}-ligas"]["edad"] is None for i in range(2, 9)))


class Varios(unittest.TestCase):
    def test_pierna(self):
        self.assertEqual([pierna_habil(*x) for x in ((90, 10), (10, 90), (50, 50), (5, 0))],
                         ["derecha", "izquierda", "ambas", None])

    def test_base_vacia(self):
        i = Indice(abrir(":memory:"))
        self.assertEqual(buscador.buscar(i, "delantero")["total"], 0)

    def test_servidor(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            base_de_prueba(Path(d) / "x.db").close()
            s = crear(Aplicacion(Path(d) / "x.db"), 0)
            threading.Thread(target=s.serve_forever, daemon=True).start()
            self.addCleanup(s.server_close)
            self.addCleanup(s.shutdown)

            def pedir(ruta):
                try:
                    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(
                            f"http://127.0.0.1:{s.server_port}{ruta}") as r:
                        return r.status, r.read()
                except urllib.error.HTTPError as e:
                    with e:
                        return e.code, e.read()
            self.assertEqual(json.loads(pedir("/api/buscar?q=delantero")[1])["total"], 2)
            self.assertEqual(pedir("/api/buscar?edadMax=abc")[0], 400)
            self.assertEqual(pedir("/api/ficha?id=zzz")[0], 404)
            self.assertEqual(pedir("/../config.py")[0], 404)
            self.assertIn(b"Buscador", pedir("/")[1])


if __name__ == "__main__":
    unittest.main()
