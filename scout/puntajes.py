"""Convierte totales en percentiles comparables dentro de cada puesto."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import date

from .config import (AMBITOS, CON_DETALLE, CONTADORES, METRICAS, MINUTOS_MINIMOS, PARTE_MINIMA,
                     PESOS)
from .paises import en_espanol

# Peso del promedio del puesto al evaluar muestras chicas.
PARTIDOS_DE_REFERENCIA = 3
INTENTOS_DE_REFERENCIA = 20
PASES_PARA_PIERNA = 50
# Corre los identificadores de Transfermarkt para que no choquen con los de las otras fuentes.
PERSONA = 5_000_000_000


def pierna_habil(derecha, izquierda):
    total = derecha + izquierda
    if total < PASES_PARA_PIERNA:
        return None
    parte = izquierda / total
    return "izquierda" if parte > 0.65 else "derecha" if parte < 0.35 else "ambas"


def _edad(nacimiento, cuando):
    if not nacimiento:
        return None
    n, c = date.fromisoformat(nacimiento), date.fromisoformat(cuando)
    return c.year - n.year - ((c.month, c.day) < (n.month, n.day))


class Indice:
    """Todas las campañas en memoria. Una campaña es un jugador en un ámbito."""

    def __init__(self, con):
        self.campanas = {}
        self._leer(con)
        self._minimos()
        self._evaluar()
        self.tamanio_equipo = Counter(e for c in self.campanas.values() for e in c["equipos"])
        self.equipos = sorted(self.tamanio_equipo)
        self.nacionalidades = sorted({c["nacionalidad"] for c in self.campanas.values()
                                      if c["nacionalidad"]})
        self.competiciones = sorted({x for c in self.campanas.values() for x in c["competiciones"]})

    def _leer(self, con):
        sumas = ", ".join(f"sum(s.{c}) {c}" for c in (*CONTADORES, "xg", "minutosJugados"))
        # Un renglón por jugador, ámbito, equipo, competición y puesto; se juntan abajo.
        # Un jugador cruzado entre las dos fuentes es la misma persona.
        consulta = f"""
            select coalesce(j.idTransfermarkt + {PERSONA}, j.idJugador) persona,
                   j.nombre, j.nombreCompleto, j.nacionalidad, j.fechaNacimiento, j.estatura, j.piernaHabil,
                   j.valorMercado, j.finContrato, t.ambito, s.titular, e.nombre equipo, c.nombre || ' ' || t.temporada competicion,
                   s.puesto, count(*) partidos, max(p.fecha) hasta, {sumas}
            from estadisticas_jugador_partido s
            join jugadores j using (idJugador)
            join partidos p using (idPartido)
            join temporadas t using (idTemporada)
            join competiciones c using (idCompeticion)
            join equipos e on e.idEquipo = s.idEquipo
            group by j.idJugador, t.ambito, s.idEquipo, t.idTemporada, s.puesto, s.titular"""
        grupos = defaultdict(list)
        for f in con.execute(consulta):
            grupos[f["persona"], f["ambito"]].append(f)
        jugados = {(f["ambito"], f["nombre"]): f["n"] for f in con.execute(
            """select t.ambito, e.nombre, count(distinct s.idPartido) n from estadisticas_jugador_partido s
               join partidos p using (idPartido) join temporadas t using (idTemporada)
               join equipos e using (idEquipo) group by 1, 2""")}
        self.cobertura = {f["ambito"]: (f["con"], f["total"]) for f in con.execute(
            """select ambito, sum(conEstadisticas) con, count(*) total from partidos
               join temporadas using (idTemporada) group by ambito""")}
        self.partidos = defaultdict(int)
        for (ambito, _), n in jugados.items():
            self.partidos[ambito] = max(n, self.partidos[ambito])
        for (id_jugador, ambito), filas in grupos.items():
            minutos = {k: defaultdict(int) for k in ("puesto", "equipo", "competicion")}
            for f in filas:
                for k, cuenta in minutos.items():
                    # El puesto lo definen los partidos de titular: el suplente entra donde hace falta.
                    peso = 10 if k == "puesto" and f["titular"] else 1
                    cuenta[f[k]] += peso * f["minutosJugados"]
            orden = {k: sorted(v, key=v.get, reverse=True) for k, v in minutos.items()}
            totales = {c: _suma(f[c] for f in filas) for c in (*CONTADORES, "xg", "partidos")}
            totales["minutos"] = sum(f["minutosJugados"] for f in filas)
            totales["minutosEquipo"] = max(totales["minutos"], 90 * sum(jugados[ambito, e] for e in minutos["equipo"]))
            # Con menos de la mitad de los minutos medidos, el detalle no representa al jugador.
            if totales["minutosDetalle"] * 2 < totales["minutos"]:
                totales.update(dict.fromkeys(CON_DETALLE))
            if orden["puesto"][0] != "arquero":
                totales.update(atajadas=None, vallasInvictas=None, salidas=None)
            totales["remates"] = None if totales["atajadas"] is None \
                else _suma((totales["atajadas"], totales["golesRecibidos"]))
            totales["aportes"] = _suma((totales["golesSinPenal"], totales["asistencias"]))
            totales["tarjetas"] = _suma((totales["amarillas"], totales["rojas"]))
            j = filas[0]
            totales["valorMercado"] = j["valorMercado"]
            clave = f"{id_jugador}-{ambito}"
            self.campanas[clave] = {
                "id": clave, "idJugador": id_jugador, "nombre": j["nombre"],
                "nombreCompleto": j["nombreCompleto"], "nacionalidad": en_espanol(j["nacionalidad"]),
                "ambito": ambito, "equipos": orden["equipo"], "competiciones": orden["competicion"],
                "puesto": orden["puesto"][0],
                "edad": _edad(j["fechaNacimiento"], max(f["hasta"] for f in filas)),
                "estatura": j["estatura"],
                "pierna": j["piernaHabil"]
                or pierna_habil(totales["pasesDerecha"] or 0, totales["pasesIzquierda"] or 0),
                "valorMercado": j["valorMercado"], "finContrato": j["finContrato"],
                "partidos": totales["partidos"],
                "titular": sum(f["partidos"] for f in filas if f["titular"]), "minutos": totales["minutos"],
                "totales": totales,
            }

    def _minimos(self):
        self.minimos = {a: max(MINUTOS_MINIMOS, round(PARTE_MINIMA * 90 * self.partidos[a])) for a in AMBITOS}

    def _evaluar(self):
        grupos = defaultdict(list)
        for c in self.campanas.values():
            c["valores"] = {m: self._valor(c, m) for m in METRICAS}
            c["evaluada"] = c["minutos"] >= self.minimos[c["ambito"]]
            c["percentiles"], c["general"] = {}, None
            if c["evaluada"]:
                grupos[c["ambito"], c["puesto"]].append(c)
        for grupo in grupos.values():
            for m in METRICAS:
                self._percentiles(grupo, m)
            for c in grupo:
                c["general"] = promedio(c["percentiles"], PESOS[c["ambito"]][c["puesto"]])

    @staticmethod
    def _valor(c, metrica):
        """Lo que se muestra: cada 90 minutos, o porcentaje."""
        _, arriba, abajo, _ = METRICAS[metrica]
        t = c["totales"]
        if t[arriba] is None or metrica == "valor":
            return t[arriba]
        if abajo:
            return 100 * t[arriba] / t[abajo] if t[abajo] else None
        return 90 * t[arriba] / _minutos(c, arriba)

    @staticmethod
    def _percentiles(grupo, metrica):
        _, arriba, abajo, mas_es_mejor = METRICAS[metrica]
        grupo = [c for c in grupo if c["valores"][metrica] is not None or (abajo and c["totales"][abajo] == 0)]
        if not grupo:
            return
        base = (lambda c: c["totales"][abajo]) if abajo else (lambda c: _minutos(c, arriba) / 90)
        referencia = INTENTOS_DE_REFERENCIA if abajo else PARTIDOS_DE_REFERENCIA
        media = sum(c["totales"][arriba] for c in grupo) / (sum(map(base, grupo)) or 1)
        ajustados = [(c["totales"][arriba] + referencia * media) / (base(c) + referencia) for c in grupo]
        if metrica == "valor":
            ajustados = [c["totales"][arriba] for c in grupo]
        orden = sorted(ajustados)
        for c, v in zip(grupo, ajustados):
            # Punto medio de los empates: un grupo entero en cero queda en 50, no en 0 ni en 100.
            p = 50 * (bisect_left(orden, v) + bisect_right(orden, v)) / len(orden)
            c["percentiles"][metrica] = p if mas_es_mejor else 100 - p


def _minutos(c, contador):
    return c["totales"]["minutosDetalle"] if contador in CON_DETALLE else c["minutos"]


def _suma(valores):
    """Suma lo medido; si no hay nada medido, no inventa un cero."""
    valores = [v for v in valores if v is not None]
    return sum(valores) if valores else None


def promedio(percentiles, pesos):
    """Promedio ponderado de las métricas que tienen dato."""
    con_dato = {m: p for m, p in pesos.items() if m in percentiles}
    return sum(percentiles[m] * p for m, p in con_dato.items()) / sum(con_dato.values()) if con_dato else 50
