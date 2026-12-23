"""Convierte totales en percentiles comparables dentro de cada puesto."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import date

from .config import AMBITOS, CONTADORES, METRICAS, PESOS
from .paises import en_espanol

# Peso del promedio del puesto al evaluar muestras chicas.
PARTIDOS_DE_REFERENCIA = 3
INTENTOS_DE_REFERENCIA = 20
PASES_PARA_PIERNA = 50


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
        self._evaluar()
        self.equipos = sorted({e for c in self.campanas.values() for e in c["equipos"]})
        self.nacionalidades = sorted({c["nacionalidad"] for c in self.campanas.values()
                                      if c["nacionalidad"]})
        self.competiciones = sorted({x for c in self.campanas.values() for x in c["competiciones"]})

    def _leer(self, con):
        sumas = ", ".join(f"sum(s.{c}) {c}" for c in (*CONTADORES, "xg", "minutosJugados"))
        # Un renglón por jugador, ámbito, equipo, competición y puesto; se juntan abajo.
        consulta = f"""
            select j.idJugador, j.nombre, j.nombreCompleto, j.nacionalidad, j.fechaNacimiento,
                   j.estatura, t.ambito, e.nombre equipo, c.nombre || ' ' || t.temporada competicion,
                   s.puesto, count(*) partidos, max(p.fecha) hasta, {sumas}
            from estadisticas_jugador_partido s
            join jugadores j using (idJugador)
            join partidos p using (idPartido)
            join temporadas t using (idTemporada)
            join competiciones c using (idCompeticion)
            join equipos e on e.idEquipo = s.idEquipo
            group by j.idJugador, t.ambito, s.idEquipo, t.idTemporada, s.puesto"""
        grupos = defaultdict(list)
        for f in con.execute(consulta):
            grupos[f["idJugador"], f["ambito"]].append(f)
        for (id_jugador, ambito), filas in grupos.items():
            minutos = {k: defaultdict(int) for k in ("puesto", "equipo", "competicion")}
            for f in filas:
                for k, cuenta in minutos.items():
                    cuenta[f[k]] += f["minutosJugados"]
            orden = {k: sorted(v, key=v.get, reverse=True) for k, v in minutos.items()}
            totales = {c: sum(f[c] for f in filas) for c in (*CONTADORES, "xg")}
            totales["remates"] = totales["atajadas"] + totales["golesRecibidos"]
            j = filas[0]
            clave = f"{id_jugador}-{ambito}"
            self.campanas[clave] = {
                "id": clave, "idJugador": id_jugador, "nombre": j["nombre"],
                "nombreCompleto": j["nombreCompleto"], "nacionalidad": en_espanol(j["nacionalidad"]),
                "ambito": ambito, "equipos": orden["equipo"], "competiciones": orden["competicion"],
                "puesto": orden["puesto"][0],
                "edad": _edad(j["fechaNacimiento"], max(f["hasta"] for f in filas)),
                "estatura": j["estatura"],
                "pierna": pierna_habil(totales["pasesDerecha"], totales["pasesIzquierda"]),
                "partidos": sum(f["partidos"] for f in filas),
                "minutos": sum(f["minutosJugados"] for f in filas),
                "totales": totales,
            }

    def _evaluar(self):
        grupos = defaultdict(list)
        for c in self.campanas.values():
            c["valores"] = {m: self._valor(c, m) for m in METRICAS}
            c["evaluada"] = c["minutos"] >= AMBITOS[c["ambito"]]["minutos"]
            c["percentiles"], c["general"] = {}, None
            if c["evaluada"]:
                grupos[c["ambito"], c["puesto"]].append(c)
        for grupo in grupos.values():
            for m in METRICAS:
                self._percentiles(grupo, m)
            for c in grupo:
                c["general"] = promedio(c["percentiles"], PESOS[c["puesto"]])

    @staticmethod
    def _valor(c, metrica):
        """Lo que se muestra: cada 90 minutos, o porcentaje."""
        _, arriba, abajo, _ = METRICAS[metrica]
        t = c["totales"]
        if abajo:
            return 100 * t[arriba] / t[abajo] if t[abajo] else None
        return 90 * t[arriba] / c["minutos"]

    @staticmethod
    def _percentiles(grupo, metrica):
        _, arriba, abajo, mas_es_mejor = METRICAS[metrica]
        base = (lambda c: c["totales"][abajo]) if abajo else (lambda c: c["minutos"] / 90)
        referencia = INTENTOS_DE_REFERENCIA if abajo else PARTIDOS_DE_REFERENCIA
        media = sum(c["totales"][arriba] for c in grupo) / (sum(map(base, grupo)) or 1)
        ajustados = [(c["totales"][arriba] + referencia * media) / (base(c) + referencia) for c in grupo]
        orden = sorted(ajustados)
        for c, v in zip(grupo, ajustados):
            # Punto medio de los empates: un grupo entero en cero queda en 50, no en 0 ni en 100.
            p = 50 * (bisect_left(orden, v) + bisect_right(orden, v)) / len(orden)
            c["percentiles"][metrica] = p if mas_es_mejor else 100 - p

    def metricas_de(self, puesto):
        return list(PESOS[puesto])


def promedio(percentiles, pesos):
    return sum(percentiles[m] * p for m, p in pesos.items()) / sum(pesos.values())

