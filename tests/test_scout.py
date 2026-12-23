import csv
import gzip
import io
import json
import sqlite3
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date, timedelta
from unittest import mock

from scout import buscador, carga, espn, transfermarkt
from scout.base import abrir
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
                   "nacionalidad": pais, "puesto": puesto, "titular": 1, "minutosJugados": minutos,
                   "minutosDetalle": minutos, "xg": 0.0} | datos


def partido(id_, fecha="2016-01-10", **datos):
    return {"id": id_, "fecha": fecha, "localId": 1, "localNombre": "Leicester City", "localGoles": 1,
            "visitanteId": 2, "visitanteNombre": "Real Madrid", "visitanteGoles": 0, "version": "v1"} | datos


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
    datos = {"nombre": "Copa América", "pais": None, "ambito": "selecciones"}
    carga._temporada(con, 5, datos, "2024", [])
    for n in range(12):
        filas = PLANTEL + ([fila(99, "Pocos Minutos", recuperaciones=50)] if n == 0 else [])
        carga._guardar_partido(con, 5, partido(n), filas)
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

    def test_liga_que_no_esta_se_avisa(self):
        for texto in ("delantero de la segunda de Chile", "delantero de la liga uruguaya"):
            r = interpretar(texto, self.i)
            self.assertEqual((r["ambitos"], r["nacionalidades"]), ([], []))
            self.assertEqual(r["noEntendido"], ["esa liga (la fuente no la tiene)"])

    def test_minimos_y_maximos(self):
        def con(**rangos):
            return {x["nombre"] for x in buscador.buscar(self.i, "mediocampista", rangos=rangos)["resultados"]}
        self.assertEqual(con(recuperaciones=(6, None)), {"N'Golo Kanté", "Zurdo Quitador", "Diestro Medio"})
        self.assertEqual(con(recuperaciones=(6, 10)), {"Zurdo Quitador", "Diestro Medio"})
        self.assertEqual(con(recuperaciones=(6, 10), intercepciones=(None, 2)), {"Diestro Medio"})
        self.assertEqual(con(minutos=(2000, None)), set())
        r = buscador.buscar(self.i, "delantero", rangos={"total.goles": (20, None)})
        self.assertEqual([x["nombre"] for x in r["resultados"]], ["Goleador Nato"])
        self.assertIn("Goles desde 20", r["interpretacion"])

    def test_opciones_de_rangos(self):
        o = {x["clave"]: x for x in buscador.opciones_de_rangos(self.i)["soloCopa"]}
        self.assertEqual((o["recuperaciones"]["min"], o["recuperaciones"]["max"]), (0, 12))

    def test_edad_sin_dato_se_excluye_y_avisa(self):
        r = buscador.buscar(self.i, "mediocampista sub 23")
        self.assertEqual((r["total"], r["sinDato"]), (0, 4))

    def test_equipo_jugador_y_pais(self):
        self.assertEqual(self.nombres("Sergio Ramos"), ["Sergio Ramos"])
        self.assertIn("Goleador Nato", self.nombres("delanteros del Real Madrid"))
        self.assertEqual(self.nombres("mediocentro francés"), ["N'Golo Kanté"])

    def test_ficha_y_comparacion(self):
        f = buscador.ficha(self.i, "1-selecciones")
        self.assertEqual((f["minutos"], f["partidos"]), (1080, 12))
        self.assertTrue(f["parecidos"])
        self.assertIsNone(buscador.ficha(self.i, "nada"))
        self.assertIsNone(buscador.comparar(self.i, "1-selecciones", None))
        self.assertIsNone(buscador.comparar(self.i, "1-selecciones", "7-selecciones")["parecido"])
        self.assertEqual(buscador.ficha(self.i, "99-selecciones")["claves"][0]["percentil"], None)


class Interpretacion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.i = Indice(base_de_prueba())

    def test_casos(self):
        casos = {
            "defensor central de más de 1,85": {"puestos": ["central"], "rangos": {"estatura": (1.85, None)}},
            "central de mas de 185 cm": {"rangos": {"estatura": (1.85, None)}},
            "extremo menor de 23 años": {"puestos": ["extremo"], "rangos": {"edad": (None, 22)}},
            "lateral entre 20 y 25 años": {"rangos": {"edad": (20, 25)}},
            "delantero con más de 10 goles": {"rangos": {"total.goles": (11, None)}, "metricas": []},
            "delantero con entre 5 y 10 goles sub 23": {"rangos": {"total.goles": (5, 10), "edad": (None, 23)}},
            "extremo con más de 1,5 tiros por partido": {"rangos": {"tiros": (1.5, None)}, "metricas": []},
            "volante con menos de 5 amarillas": {"rangos": {"total.amarillas": (None, 4)}},
            "arquero que salga del arco": {"puestos": ["arquero"], "metricas": ["salidas"]},
            "mediocampista defensivo": {"puestos": ["mediocentro"], "metricas": []},
            "central fuerte de arriba y con buen pie": {"metricas": ["aereos", "volumenAereo", "precisionPase"]},
            "volante con recuperasiones": {"metricas": ["recuperaciones"]},
            "delantero efectivo con tiros al arco": {"metricas": ["tirosAlArco", "conversion"]},
            "extremo de la liga argentina": {"ambitos": ["argentina"], "nacionalidades": []},
            "enganche uruguayo del Brasileirão": {"nacionalidades": ["Uruguay"], "ambitos": ["brasil"]},
            "lateral de la liga de Perú": {"ambitos": ["peru"], "nacionalidades": []},
            "arquero de la primera división chilena": {"ambitos": ["chile"], "nacionalidades": []},
            "delantero chileno": {"ambitos": [], "nacionalidades": ["Chile"]},
            "central de la segunda división argentina": {"ambitos": ["argentina2"], "nacionalidades": []},
            "central del Brasileirão Serie B": {"ambitos": ["brasil2"]},
            "delantero del ascenso": {"ambitos": ["argentina2", "brasil2"]},
            "delantero de la serie A de Ecuador": {"ambitos": ["ecuador"]},
            "delantero de la Sudamericana": {"ambitos": ["sudamericana"]},
            "extremo entre 1 y 3 millones": {"rangos": {"valorMercado": (1e6, 3e6)}},
            "extremo de la Copa Libertadores": {"ambitos": ["libertadores"]},
            "delantero hasta 3 millones": {"rangos": {"valorMercado": (None, 3e6)}},
            "lateral de menos de 500 mil euros": {"rangos": {"valorMercado": (None, 5e5)}},
            "delantero con goles y asistencias": {"metricas": ["participacion"]},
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


MIL = espn.DESPLAZAMIENTO
JUEGO = partido(MIL + 10, "2026-02-01", localId=MIL + 1, localNombre="Boca Juniors", localGoles=2,
                visitanteId=MIL + 2, visitanteNombre="River Plate", visitanteGoles=1)


def en_lista(id_, puesto="CD", titular=True, **stats):
    base = {"totalShots": 1, "shotsOnTarget": 1, "goalAssists": 0} | stats
    return {"athlete": {"id": str(id_), "displayName": f"J{id_}"}, "starter": titular, "subbedIn": not titular,
            "position": {"abbreviation": puesto}, "stats": [{"name": k, "value": v} for k, v in base.items()]}


def suceso(tipo, minuto, equipo_, *quienes):
    return {"type": {"text": tipo}, "clock": {"value": minuto * 60}, "team": {"id": str(equipo_)},
            "scoringPlay": "Goal" in tipo or "Scored" in tipo, "participants": [{"athlete": {"id": str(q)}} for q in quienes]}


def resumen_espn(sin_stats=False, quitar=None):
    locales = [en_lista(1, "F", goalAssists=1, totalShots=3)] + [en_lista(n) for n in range(2, 12)] + [en_lista(50, "SUB", False)]
    visitantes = [en_lista(20, "G", saves=4)] + [en_lista(n) for n in range(21, 31)]
    for j in (*locales, *visitantes) if sin_stats else ():
        j["stats"] = []
    sucesos = [suceso("Penalty - Scored", 20, 1, 1), suceso("Goal - Header", 50, 1, 3, 1), suceso("Substitution", 60, 1, 50, 1),
               suceso("Red Card", 70, 2, 21), suceso("Own Goal", 80, 2, 4)]
    return {"rosters": [{"team": {"id": "1"}, "roster": locales}, {"team": {"id": "2"}, "roster": visitantes}],
            "keyEvents": [e for e in sucesos if e["type"]["text"] != quitar]}


def perfil(id_, nombre, pais="Argentina", nacio="1990-05-01", posicion="Midfield"):
    return {"player_id": str(id_), "name": nombre, "country_of_citizenship": pais, "date_of_birth": nacio + " 00:00:00",
            "height_in_cm": "180", "position": posicion, "foot": "left", "market_value_in_eur": "2000000",
            "contract_expiration_date": "2026-12-31 00:00:00"}


class Espn(unittest.TestCase):
    def test_minutos_goles_y_goles_en_contra(self):
        filas = {f["nombre"]: f for f in espn.extraer(resumen_espn(), JUEGO)}
        self.assertEqual(len(filas), 23)
        self.assertEqual([filas[f"J{n}"]["minutosJugados"] for n in (1, 50, 3, 21)], [60, 30, 90, 70])
        self.assertEqual([filas["J1"][k] for k in ("goles", "golesSinPenal", "asistencias", "tiros")], [1, 0, 1, 2])
        self.assertEqual((filas["J3"]["goles"], filas["J4"]["goles"]), (1, 0))  # el gol en contra no suma
        self.assertEqual([filas[f"J{n}"]["golesRecibidos"] for n in (1, 50, 3, 20)], [0, 1, 1, 2])
        self.assertEqual((filas["J50"]["puesto"], filas["J50"]["titular"]), ("delantero", 0))
        self.assertEqual((filas["J21"]["rojas"], filas["J20"]["atajadas"]), (1, 4))
        self.assertIsNone(filas["J1"]["pasesIntentados"])

    def test_sin_detalle_no_inventa_ceros(self):
        f = espn.extraer(resumen_espn(sin_stats=True), JUEGO)[0]
        self.assertEqual((f["tiros"], f["minutosDetalle"], f["asistencias"]), (None, 0, 1))

    def test_partido_incompleto_se_descarta(self):
        for falta in ("Goal - Header", "Substitution"):
            self.assertEqual(espn.extraer(resumen_espn(quitar=falta), JUEGO), [])
        self.assertEqual(espn.extraer({}, JUEGO), [])

    def test_periodo(self):
        self.assertEqual(espn.periodo(["2026-01-22", "2026-05-05"]), "ene–may 2026")
        self.assertEqual(espn.periodo(["2025-07-12", "2026-05-05"]), "jul 2025–may 2026")


class Perfiles(unittest.TestCase):
    def test_solo_cruza_si_hay_un_unico_candidato(self):
        con = base_de_prueba()
        with con:
            con.execute("update jugadores set nacimientoFuente = '1999-09-09' where nombre in ('Zurdo Tranquilo', 'Punta Flojo')")
        n = transfermarkt.cruzar(con, [
            perfil(1, "N'Golo Kanté", "France", "1991-03-29"), perfil(2, "Diestro Medio"),
            perfil(3, "Diestro Medio", nacio="1988-01-01"), perfil(4, "Zurdo Quitador", "Spain"),
            perfil(5, "Goleador Nato", nacio="2010-01-01"), perfil(6, "Sergio Ramos", posicion="Goalkeeper"),
            perfil(7, "Z. Tranquilo", "Chile", "1999-09-09"), perfil(8, "Punta Otro", nacio="1999-09-09")])
        self.assertEqual(n, 2)  # Kanté por nombre y país; Tranquilo por fecha de nacimiento y apellido
        c = {x["nombre"]: x for x in Indice(con).campanas.values()}
        self.assertEqual([c["N'Golo Kanté"][k] for k in ("edad", "estatura", "pierna", "valorMercado", "finContrato")],
                         [24, 1.8, "izquierda", 2000000, "2026-12-31"])
        self.assertEqual({n for n, x in c.items() if x["valorMercado"]}, {"N'Golo Kanté", "Zurdo Tranquilo"})


class Fuentes(unittest.TestCase):
    """Convivencia de una liga (datos básicos) con la Copa América (completos)."""

    @classmethod
    def setUpClass(cls):
        con = base_de_prueba()
        juegos = [{**JUEGO, "id": MIL + n} for n in range(12)]
        carga._temporada(con, MIL, {"nombre": "Liga Profesional", "pais": "Argentina", "ambito": "argentina"}, "2026", juegos)
        for n, j in enumerate(juegos):
            carga._guardar_partido(con, MIL, j, espn.extraer(resumen_espn(sin_stats=n > 3), j))
        with con:
            con.execute("update jugadores set nombre = 'Diestro Medio', nombreCompleto = 'Diestro Medio', "
                        "nacionalidad = 'Argentina' where nombre = 'J2'")
        transfermarkt.cruzar(con, [perfil(1, "Diestro Medio")])
        cls.i = Indice(con)

    def test_misma_persona_en_las_dos_fuentes(self):
        f = buscador.ficha(self.i, buscador.sugerencias(self.i, "diestro medio")[0]["id"])
        self.assertEqual(len(f["otrasCampanas"]), 1)

    def test_metrica_que_la_liga_no_mide_se_avisa(self):
        r = buscador.buscar(self.i, "central con recuperaciones")
        self.assertEqual({x["ambito"] for x in r["resultados"]}, {"selecciones"})
        self.assertEqual(r["sinMetrica"], [{"metrica": "recuperaciones", "ambitos": ["Liga Profesional (Argentina)"]}])

    def test_detalle_en_pocos_partidos_no_se_usa(self):
        c = next(c for c in self.i.campanas.values() if c["nombre"] == "J1")
        self.assertIsNone(c["valores"]["tiros"])
        self.assertEqual(c["valores"]["asistencias"], 1.5)

    def test_parecidos_no_mezcla_fuentes(self):
        liga = next(c["id"] for c in self.i.campanas.values() if c["nombre"] == "J3")
        self.assertEqual({p["ambito"] for p in buscador.parecidos(self.i, liga)}, {"argentina"})
        self.assertIsNone(buscador.comparar(self.i, liga, "7-selecciones")["parecido"])

    def test_filtro_de_valor_y_equipo(self):
        self.assertEqual(buscador.buscar(self.i, "central de Boca hasta 1 millon")["total"], 0)
        self.assertEqual(buscador.buscar(self.i, "central de Boca hasta 2 millones")["total"], 1)


class Carga(unittest.TestCase):
    LIGA = {"arg.1": {"id": 1, "nombre": "Liga Profesional", "pais": "Argentina", "ambito": "argentina", "minimo": 2}}

    def correr(self, con, partidos, falla=(), vacios=()):
        """partidos: {id: (fecha, goles del local)}"""
        pedidos = []

        def bajar(url):
            pedidos.append(url)
            if "scoreboard" in url:
                lado = lambda l, i, g: {"homeAway": l, "score": str(g), "team": {"id": i, "displayName": f"E{i}"}}
                return json.dumps({"events": [
                    {"id": str(i), "date": f + "T20:00Z", "status": {"type": {"completed": True}},
                     "competitions": [{"competitors": [lado("home", "1", g), lado("away", "2", 1)]}]}
                    for i, (f, g) in partidos.items() if f[:4] in url.split("dates=")[1]]}).encode()
            if "summary" in url:
                id_ = int(url.split("=")[-1])
                if id_ in falla:
                    raise OSError("sin red")
                return json.dumps({} if id_ in vacios else resumen_espn()).encode()
            if url.endswith("/teams"):
                return json.dumps({"sports": [{"leagues": [{"teams": [{"team": {"id": "1"}}]}]}]}).encode()
            if "roster" in url:
                return json.dumps({"athletes": [{"id": "3", "citizenship": "Peru", "dateOfBirth": "2000-01-05T08:00Z",
                                                 "height": 70.0}]}).encode()
            texto = io.StringIO()
            w = csv.DictWriter(texto, perfil(1, "x").keys())
            w.writeheader()
            w.writerow(perfil(9, "J3", "Peru", "2000-01-05"))
            return gzip.compress(texto.getvalue().encode())

        with mock.patch.object(carga, "descargar", bajar):
            r = carga.actualizar(con, ligas=self.LIGA, competiciones={})
        return r, [int(u.split("=")[-1]) for u in pedidos if "summary" in u]

    def test_incremental_retoma_y_corrige(self):
        con = abrir(":memory:")
        anio = espn.anios()[0]
        viejos = {1: (f"{anio}-01-02", 2), 2: (f"{anio}-01-03", 2)}
        r, _ = self.correr(con, viejos, falla=(2,))
        self.assertEqual((r["partidos"], len(r["errores"])), (1, 1))
        self.assertTrue(carga.esta_vencida(con))
        r, pedidos = self.correr(con, viejos)
        self.assertEqual((r, pedidos), ({"partidos": 1, "errores": []}, [2]))
        self.assertFalse(carga.esta_vencida(con))
        self.assertEqual(self.correr(con, viejos)[1], [])
        j = con.execute("select * from jugadores where nombre = 'J3'").fetchone()
        self.assertEqual((j["nacionalidad"], j["fechaNacimiento"], j["estatura"], j["piernaHabil"]),
                         ("Peru", "2000-01-05", 1.8, "izquierda"))

    def test_sin_formacion_reintenta_solo_si_es_reciente(self):
        con = abrir(":memory:")
        hoy = date.today()
        ayer, antes = (hoy - timedelta(days=1)).isoformat(), (hoy - timedelta(days=60)).isoformat()
        partidos = {1: (ayer, 2), 2: (antes, 2), 3: (antes, 2)}
        with mock.patch.object(espn, "anios", lambda: (ayer[:4], antes[:4])):
            self.LIGA["arg.1"]["minimo"] = 1
            if ayer[:4] != antes[:4]:
                self.skipTest("los dos partidos caen en años distintos")
            self.correr(con, partidos, vacios=(1, 2))
            self.assertEqual(self.correr(con, partidos)[1], [1])

    def test_base_de_una_version_anterior_se_rehace(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "vieja.db"
            vieja = sqlite3.connect(ruta)
            vieja.executescript("create table equipos (idEquipo integer primary key, nombre text, pais text);"
                                "create table partidos (idPartido integer primary key, x references equipos);"
                                "insert into equipos values (1, 'a', 'b'); insert into partidos values (1, 1);")
            vieja.close()
            con = abrir(ruta)
            self.assertEqual(con.execute("select count(*) from equipos").fetchone()[0], 0)
            con.execute("select conEstadisticas from partidos")
            con.close()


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
            self.assertEqual(pedir("/api/buscar?min.edad=abc")[0], 400)
            self.assertEqual(json.loads(pedir("/api/buscar?q=delantero&min.total.goles=5")[1])["total"], 1)
            self.assertEqual(json.loads(pedir("/api/buscar?ambitos=argentina")[1])["total"], 0)
            self.assertEqual(pedir("/api/ficha?id=zzz")[0], 404)
            self.assertEqual(pedir("/../config.py")[0], 404)
            self.assertIn(b"Buscador", pedir("/")[1])


if __name__ == "__main__":
    unittest.main()
