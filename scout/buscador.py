"""Búsqueda, ficha, parecidos y comparación sobre el índice."""
from math import sqrt

from .config import AMBITOS, METRICAS, PESOS, PUESTOS
from .consulta import contiene, interpretar
from .puntajes import promedio
from .texto import clave

# Cuánto pesa lo pedido frente al nivel general en el puesto.
PARTE_PEDIDA = 0.8
FILTROS = ("puestos", "pierna", "ambito", "nacionalidades", "equipo", "edadMin",
           "edadMax", "alturaMin", "alturaMax", "valorMax", "minutos",
           "metricas")


def buscar(indice, texto="", filtros=None, limite=50):
    """Ordena las campañas por cuánto encajan con el pedido. Los filtros pisan al texto."""
    pedido = interpretar(texto, indice)
    pedido["minutos"] = pedido["minimos"].pop("minutos", None)
    for k, v in (filtros or {}).items():
        if k in FILTROS and v not in (None, "", []):
            pedido[k] = v
    referencia = indice.campanas.get(pedido["parecidoA"])
    if referencia and not referencia["evaluada"]:
        referencia = None
        pedido["noEntendido"].append("jugador de referencia con pocos minutos")
    if referencia:
        pedido["puestos"] = [referencia["puesto"]]

    encontrados, sin_dato, pocos_minutos, sin_metrica = [], 0, 0, {}
    for c in indice.campanas.values():
        if referencia and (c["idJugador"] == referencia["idJugador"] or not _comparables(c, referencia)):
            continue
        cumple = _cumple(c, pedido)
        if cumple is None:
            sin_dato += c["evaluada"]
        elif cumple and not c["evaluada"]:
            pocos_minutos += 1
        elif cumple and (faltan := [m for m in pedido["metricas"] if m not in c["percentiles"]]):
            for m in faltan:
                sin_metrica.setdefault(METRICAS[m][0].lower(), set()).add(AMBITOS[c["ambito"]])
        elif cumple:
            encontrados.append(_resultado(c, pedido["metricas"], referencia))
    encontrados.sort(key=lambda r: (-r["puntaje"], -r["minutos"]))
    return {"total": len(encontrados), "resultados": encontrados[:limite],
            "interpretacion": _describir(pedido, referencia),
            "noEntendido": pedido["noEntendido"], "sinDato": sin_dato, "pocosMinutos": pocos_minutos,
            "sinMetrica": [{"metrica": m, "ambitos": sorted(a)} for m, a in sin_metrica.items()]}


def _cumple(c, p):
    """True, False, o None si cumple todo lo demás pero falta un dato del perfil."""
    if p["puestos"] and c["puesto"] not in p["puestos"] \
            or p["ambito"] and c["ambito"] != p["ambito"] \
            or p["nacionalidades"] and c["nacionalidad"] not in p["nacionalidades"] \
            or p["equipo"] and p["equipo"] not in c["equipos"] \
            or p["minutos"] and c["minutos"] < p["minutos"] \
            or p["nombre"] and not contiene(c, p["nombre"], entera=True):
        return False
    for k, minimo in p["minimos"].items():
        if (c["totales"][k] or 0) < minimo:
            return False
    falta = False
    for valor, minimo, maximo in ((c["edad"], p["edadMin"], p["edadMax"]),
                                  (c["estatura"], p["alturaMin"], p["alturaMax"]),
                                  (c["valorMercado"], None, p["valorMax"])):
        if minimo is None and maximo is None:
            continue
        if valor is None:
            falta = True
        elif minimo is not None and valor < minimo or maximo is not None and valor > maximo:
            return False
    if p["pierna"]:
        if c["pierna"] is None:
            falta = True
        elif c["pierna"] != p["pierna"]:
            return False
    return None if falta else True


def _resultado(c, pedidas, referencia=None):
    pesos = _pesos(c)
    puntaje = c["general"]
    if referencia:
        puntaje = parecido(c, referencia)
        if pedidas:
            puntaje = (puntaje + promedio(c["percentiles"], dict.fromkeys(pedidas, 1))) / 2
    elif pedidas:
        puntaje = PARTE_PEDIDA * promedio(c["percentiles"], dict.fromkeys(pedidas, 1)) \
            + (1 - PARTE_PEDIDA) * c["general"]
    motivos = list(pedidas)[:4]
    fuertes = sorted((m for m in pesos if m not in motivos and m in c["percentiles"]), key=lambda m: -c["percentiles"][m])
    motivos += fuertes[:max(0, 3 - len(motivos))]
    return {**resumen(c), "puntaje": round(puntaje), "motivos": [_metrica(c, m) for m in motivos],
            "pedidas": len(pedidas)}


def _pesos(c):
    return PESOS[c["ambito"]][c["puesto"]]


def _comparables(a, b):
    """Dos campañas se comparan por estilo solo si sus fuentes miden lo mismo."""
    return PESOS[a["ambito"]] is PESOS[b["ambito"]]


def _metrica(c, m):
    nombre, _, abajo, mas = METRICAS[m]
    valor = c["valores"][m]
    return {"clave": m, "nombre": nombre, "valor": None if valor is None else round(valor, 2),
            "unidad": "€" if m == "valor" else "%" if abajo else "cada 90'", "menosEsMejor": not mas,
            "percentil": round(c["percentiles"][m]) if m in c["percentiles"] else None}


def resumen(c):
    return {k: c[k] for k in ("id", "nombre", "nacionalidad", "ambito", "equipos", "competiciones", "puesto",
                              "edad", "estatura", "pierna", "valorMercado", "finContrato", "partidos", "minutos", "evaluada")} | {
        "puestoNombre": PUESTOS[c["puesto"]], "ambitoNombre": c["competiciones"][0],
        "general": None if c["general"] is None else round(c["general"])}


def ficha(indice, id_campana):
    c = indice.campanas.get(id_campana)
    if not c:
        return None
    propias = [m for m in _pesos(c) if c["valores"][m] is not None]
    otras = [m for m in METRICAS if m not in propias and c["valores"][m] is not None
             and (c["puesto"] == "arquero" or m not in ("atajadas", "vallas", "salidas"))]
    t = c["totales"]
    return {**resumen(c), "nombreCompleto": c["nombreCompleto"],
            "completa": c["ambito"] == "selecciones",
            "goles": t["goles"], "asistencias": t["asistencias"],
            "claves": [_metrica(c, m) for m in propias], "otras": [_metrica(c, m) for m in otras],
            "minimoMinutos": indice.minimos[c["ambito"]],
            "otrasCampanas": [resumen(x) for x in indice.campanas.values()
                              if x["idJugador"] == c["idJugador"] and x is not c],
            "parecidos": parecidos(indice, id_campana, 6)}


def parecido(a, b):
    """0 a 100 según la distancia entre percentiles; dos perfiles al azar rondan 20."""
    metricas = {m: p for m, p in _pesos(b).items() if m in a["percentiles"] and m in b["percentiles"]}
    distancia = sqrt(sum(p * (a["percentiles"][m] - b["percentiles"][m]) ** 2 for m, p in metricas.items())
                     / sum(metricas.values()))
    return max(0, 100 - 2 * distancia)


def parecidos(indice, id_campana, limite=10):
    c = indice.campanas.get(id_campana)
    if not c or not c["evaluada"]:
        return []
    otros = [(parecido(x, c), x) for x in indice.campanas.values()
             if x["evaluada"] and _comparables(x, c) and x["puesto"] == c["puesto"] and x["idJugador"] != c["idJugador"]]
    otros.sort(key=lambda par: -par[0])
    return [{**resumen(x), "puntaje": round(p)} for p, x in otros[:limite]]


def comparar(indice, id_a, id_b):
    a, b = indice.campanas.get(id_a), indice.campanas.get(id_b)
    if not a or not b:
        return None
    metricas = [m for m in dict.fromkeys([*_pesos(a), *_pesos(b)])
                if a["valores"][m] is not None or b["valores"][m] is not None]
    return {"a": resumen(a), "b": resumen(b), "mismoPuesto": a["puesto"] == b["puesto"],
            "metricas": [{"a": _metrica(a, m), "b": _metrica(b, m)} for m in metricas],
            "parecido": round(parecido(a, b)) if a["evaluada"] and b["evaluada"]
            and a["puesto"] == b["puesto"] and _comparables(a, b) else None}


def sugerencias(indice, texto, limite=8):
    frase = clave(texto)
    if len(frase) < 2:
        return []
    hallados = [c for c in indice.campanas.values() if contiene(c, frase)]
    hallados.sort(key=lambda c: (-c["evaluada"], -c["minutos"]))
    return [resumen(c) for c in hallados[:limite]]


def _describir(p, referencia):
    """Lo que entendió el buscador, en etiquetas para mostrar."""
    e = []
    if referencia:
        e.append(f"Parecido a {referencia['nombre']} ({referencia['competiciones'][0]})")
    e += [PUESTOS[x] for x in p["puestos"]]
    if p["pierna"]:
        e.append({"izquierda": "Zurdo", "derecha": "Diestro", "ambas": "Usa las dos piernas"}[p["pierna"]])
    e += p["nacionalidades"]
    e += [x for x in (p["equipo"],) if x]
    if p["ambito"]:
        e.append(AMBITOS[p["ambito"]])
    if p["nombre"]:
        e.append(f"Nombre: {p['nombre']}")
    for k, unidad in (("edad", " años"), ("altura", " m")):
        if p[k + "Min"] is not None:
            e.append(f"Desde {p[k + 'Min']:g}{unidad}")
        if p[k + "Max"] is not None:
            e.append(f"Hasta {p[k + 'Max']:g}{unidad}")
    if p["valorMax"] is not None:
        e.append(f"Valor hasta {p['valorMax'] / 1e6:g} millones de euros")
    if p["minutos"]:
        e.append(f"Mínimo {p['minutos']} minutos")
    nombres = {"goles": "goles", "asistencias": "asistencias", "tiros": "tiros", "pasesClave": "pases clave",
               "regatesCompletados": "regates", "recuperaciones": "recuperaciones",
               "intercepciones": "intercepciones", "atajadas": "atajadas", "partidos": "partidos"}
    e += [f"Mínimo {v} {nombres[k]}" for k, v in p["minimos"].items()]
    e += [("Pocas: " if not METRICAS[m][3] else "Destaca en: ") + METRICAS[m][0].lower() for m in p["metricas"]]
    return e
