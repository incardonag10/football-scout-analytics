"""Suma nacimiento y altura desde el conjunto público de Transfermarkt.

Las dos fuentes no comparten identificadores. Solo se acepta un cruce cuando el
nombre y la nacionalidad señalan a una única persona: mejor "sin dato" que un dato ajeno.
"""
import csv
import gzip
import io
from collections import defaultdict

from .config import TRANSFERMARKT
from .texto import clave

# Países que cada fuente escribe distinto.
_PAISES = {
    "korea south": "south korea", "korea republic": "south korea",
    "cote d ivoire": "ivory coast", "cote divoire": "ivory coast",
    "turkiye": "turkey", "bosnia herzegovina": "bosnia and herzegovina",
    "united states": "usa", "united states of america": "usa",
    "dr congo": "congo dr", "congo kinshasa": "congo dr", "czechia": "czech republic",
    "the gambia": "gambia", "ireland": "republic of ireland", "north macedonia": "macedonia",
    "macedonia republic of": "macedonia", "cabo verde": "cape verde",
    "cape verde islands": "cape verde", "iran islamic republic of": "iran",
    "curacao": "curacao", "venezuela bolivarian republic": "venezuela",
}


def _pais(nombre):
    n = clave(nombre or "")
    return _PAISES.get(n, n)


def enriquecer(con, filas):
    """Cruza filas de Transfermarkt con los jugadores cargados. Devuelve cuántos cruzó."""
    por_nombre = defaultdict(list)
    for f in filas:
        if f.get("date_of_birth"):
            por_nombre[clave(f["name"]), _pais(f.get("country_of_citizenship"))].append(f)

    jugadores = con.execute(
        """select j.idJugador, j.nombre, j.nombreCompleto, j.nacionalidad,
                  min(p.fecha) desde, max(p.fecha) hasta, max(e.puesto = 'arquero') arquero
           from jugadores j join estadisticas_jugador_partido e using (idJugador)
           join partidos p using (idPartido) group by j.idJugador""").fetchall()
    propuestas = defaultdict(list)
    for j in jugadores:
        pais = _pais(j["nacionalidad"])
        candidatos = {}
        for nombre in {clave(j["nombre"]), clave(j["nombreCompleto"])}:
            for f in por_nombre.get((nombre, pais), ()):
                nacio = int(f["date_of_birth"][:4])
                edad_posible = int(j["hasta"][:4]) - 45 <= nacio <= int(j["desde"][:4]) - 15
                es_arquero = f.get("position") == "Goalkeeper"
                if edad_posible and es_arquero == bool(j["arquero"]):
                    candidatos[f["player_id"]] = f
        if len(candidatos) == 1:
            (id_tm, f), = candidatos.items()
            propuestas[id_tm].append((j["idJugador"], f))

    cruces = [p[0] for p in propuestas.values() if len(p) == 1]
    with con:
        con.execute("update jugadores set fechaNacimiento = null, estatura = null")
        for id_jugador, f in cruces:
            altura = float(f.get("height_in_cm") or 0) / 100
            con.execute("update jugadores set fechaNacimiento = ?, estatura = ? where idJugador = ?",
                        (f["date_of_birth"][:10], altura if 1.5 <= altura <= 2.2 else None, id_jugador))
    return len(cruces)


def actualizar(con, descargar):
    texto = gzip.decompress(descargar(TRANSFERMARKT)).decode("utf-8")
    return enriquecer(con, csv.DictReader(io.StringIO(texto)))
