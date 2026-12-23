"""Pierna hábil, valor de mercado y contrato, desde el conjunto público de Transfermarkt."""
import csv
import gzip
import io
from collections import defaultdict

from .paises import igual_pais
from .texto import clave

PIERNAS = {"left": "izquierda", "right": "derecha", "both": "ambas"}


def leer(comprimido):
    texto = gzip.decompress(comprimido).decode("utf-8")
    return [f for f in csv.DictReader(io.StringIO(texto)) if f["date_of_birth"]]


def cruzar(con, perfiles):
    """Suma el perfil a los jugadores cargados. Devuelve cuántos encontró.

    Las fuentes no comparten identificadores. Se acepta el cruce si coinciden la fecha de
    nacimiento y algún apellido o, cuando falta la fecha, si nombre, nacionalidad, edad posible
    y puesto señalan a una única persona. Mejor "sin dato" que un dato ajeno.
    """
    por_nombre, por_fecha = defaultdict(list), defaultdict(list)
    for f in perfiles:
        por_nombre[clave(f["name"]), igual_pais(f["country_of_citizenship"])].append(f)
        por_fecha[f["date_of_birth"][:10]].append(f)
    jugadores = con.execute(
        """select j.idJugador, j.nombre, j.nombreCompleto, j.nacionalidad, j.nacimientoFuente,
                  min(p.fecha) desde, max(p.fecha) hasta, max(e.puesto = 'arquero') arquero
           from jugadores j join estadisticas_jugador_partido e using (idJugador)
           join partidos p using (idPartido) group by j.idJugador""").fetchall()
    propuestas = defaultdict(list)
    for j in jugadores:
        candidatos = {f["player_id"]: f for f in _candidatos(j, por_nombre, por_fecha)}
        if len(candidatos) == 1:
            (id_tm, f), = candidatos.items()
            propuestas[id_tm, j["idJugador"] >= 1_000_000_000].append((j["idJugador"], f))
    aceptadas = [p[0] for p in propuestas.values() if len(p) == 1]
    with con:
        con.execute("""update jugadores set idTransfermarkt = null, piernaHabil = null, valorMercado = null,
                       finContrato = null, fechaNacimiento = nacimientoFuente, estatura = estaturaFuente""")
        for id_jugador, f in aceptadas:
            altura = float(f["height_in_cm"] or 0) / 100
            con.execute(
                """update jugadores set idTransfermarkt = ?, piernaHabil = ?, valorMercado = ?, finContrato = ?,
                   fechaNacimiento = coalesce(fechaNacimiento, ?), estatura = coalesce(?, estatura),
                   nacionalidad = coalesce(nacionalidad, ?) where idJugador = ?""",
                (int(f["player_id"]), PIERNAS.get(f["foot"]),
                 int(float(f["market_value_in_eur"])) if f["market_value_in_eur"] else None,
                 f["contract_expiration_date"][:10] or None, f["date_of_birth"][:10],
                 altura if 1.5 <= altura <= 2.2 else None, f["country_of_citizenship"], id_jugador))
    return len(aceptadas)


def _candidatos(j, por_nombre, por_fecha):
    if j["nacimientoFuente"]:
        palabras = set(clave(f"{j['nombre']} {j['nombreCompleto']}").split())
        for f in por_fecha.get(j["nacimientoFuente"], ()):
            nombre = clave(f["name"]).split()
            apellidos = {p for p in nombre[1:] if len(p) > 2} or set(nombre)
            if apellidos & palabras and (f["position"] == "Goalkeeper") == bool(j["arquero"]):
                yield f
        return
    for nombre in {clave(j["nombre"]), clave(j["nombreCompleto"])}:
        for f in por_nombre.get((nombre, igual_pais(j["nacionalidad"])), ()):
            nacio = int(f["date_of_birth"][:4])
            if int(j["hasta"][:4]) - 45 <= nacio <= int(j["desde"][:4]) - 15 \
                    and (f["position"] == "Goalkeeper") == bool(j["arquero"]):
                yield f
