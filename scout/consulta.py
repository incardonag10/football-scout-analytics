"""Interpreta pedidos escritos en español y los convierte en filtros y métricas."""
import re
from difflib import get_close_matches

from .config import AMBITOS, LIGAS
from .paises import gentilicio, patrones
from .texto import clave, normalizar

_PUESTOS = [
    (r"mediocentros?|mediocampistas? (?:central(?:es)?|defensiv[oa]s?)|volantes? (?:central(?:es)?|defensiv[oa]s?|de marca)"
     r"|doble cinco|cinco|pivotes?|contencion", ["mediocentro"]),
    (r"enganches?|media ?puntas?|mediocampistas? ofensiv[oa]s?|volantes? ofensiv[oa]s?|creador(?:es|a)?|diez",
     ["enganche"]),
    (r"mediocampistas?|volantes?|mediocampo", ["mediocentro", "enganche"]),
    (r"centro ?delanteros?|delanter[oa]s? centros?|nueves?|puntas?|arietes?", ["delantero"]),
    (r"extremos?|wingers?|punter[oa]s?|carriler[oa]s? ofensiv[oa]s?", ["extremo"]),
    (r"delanter[oa]s?|atacantes?", ["delantero", "extremo"]),
    (r"laterales|lateral|carriler[oa]s?", ["lateral"]),
    (r"(?:defensor(?:as?|es)?|defensas?|zaguer[oa]s?) central(?:es)?|zaguer[oa]s?|centrales|central|marcador(?:es)? central(?:es)?",
     ["central"]),
    (r"defensor(?:as?|es)?|defensas?", ["central", "lateral"]),
    (r"arquer[oa]s?|porter[oa]s?|goalkeepers?|guardametas?", ["arquero"]),
]

# Palabras antes de una métrica que solo dan énfasis.
_MUCHO = r"(?:(?:muy|much[oa]s?|gran(?:des)?|buen(?:[oa]s?)?|alt[oa]s?|mas|mejor(?:es)?|excelentes?|fuerte|bastantes?) )*"

_METRICAS = [
    (r"(?:poc[oa]s|menos) (?:pelotas perdidas|perdidas)|(?:que )?(?:no|casi no) pierd[ae]n?(?: (?:la|el|las))?(?: (?:pelotas?|balon))?"
     r"|segur[oa]s? con (?:la pelota|el balon)", ["perdidas"]),
    (r"(?:poc[oa]s|menos) goles recibidos|(?:que )?recib[ae]n? pocos goles|(?:poc[oa]s|menos) goles en contra", ["golesRecibidos"]),
    (r"(?:poc[oa]s|menos) tarjetas|disciplinad[oa]s?", ["tarjetas"]),
    (r"(?:duelos |juego |balon |pelota )?aere[oa]s?(?: ganad[oa]s)?|cabezazos?|cabecead?or(?:es|a)?|de cabeza|(?:de|por) arriba|en las alturas",
     ["aereos", "volumenAereo"]),
    (r"(?:precision|seguridad)(?: (?:de|en los|en el|en|al))?(?: (?:pases?|pasar))|precis[oa]s?|buen pie|pases completados",
     ["precisionPase"]),
    (r"pases? progresivos?|pases? (?:hacia adelante|filtrados?|verticales|vertical)|salida(?: limpia)?(?: (?:desde el fondo|con pelota))?",
     ["pasesProgresivos"]),
    (r"pases? claves?|ocasiones(?: creadas)?|vision(?: de juego)?",
     ["pasesClave"]),
    (r"creativ[oa]s?|cread?or(?:es)? de juego|generador(?:es)?|asistencias?|asistidor(?:es|a)?|asist[ae]n?", ["asistencias"]),
    (r"centros|centrador(?:es)?", ["centros"]),
    (r"conducciones(?: progresivas)?|conduccion|conductor(?:es)?|conduzcan?|traslados?", ["conducciones"]),
    (r"regates?|regateador(?:es|a)?|gambetas?|gambetead?or(?:es|a)?|gambete[ae]n?|encarador(?:es|a)?|desequilibrio|desequilibrantes?|uno contra uno",
     ["regates"]),
    (r"faltas recibidas", ["faltasRecibidas"]),
    (r"recuperaciones|recuperacion|recuperador(?:es|a)?|recuper[ae]n?(?: (?:pelotas|balones|la pelota))?", ["recuperaciones"]),
    (r"intercepciones|intercepcion|interceptor(?:es)?|cortes|anticipos?|anticipacion", ["intercepciones"]),
    (r"entradas(?: ganadas)?|quites?|barridas?|tackles?", ["entradas"]),
    (r"duelos(?: ganados)?|mano a mano", ["duelos"]),
    (r"despejes?|rechazos?", ["despejes"]),
    (r"bloqueos?", ["bloqueos"]),
    (r"presion(?:es)?(?: alta)?|presion[ae]n?|intens[oa]s?|intensidad", ["presiones"]),
    (r"xg|peligros[oa]s?|peligro|ocasiones de gol|llegada al gol", ["xg"]),
    (r"en el area|(?:toques|recepciones) en el area|presencia en el area", ["recepcionesArea"]),
    (r"goles|gol|goleador(?:es|a)?|definicion|definidor(?:es)?|finalizador(?:es)?", ["goles"]),
    (r"(?:tiros?|remates?) al arco", ["tirosAlArco"]),
    (r"punteria|buen remate", ["punteria"]),
    (r"efectiv(?:[oa]s?|idad)|conversion|eficaz|eficacia|eficaces", ["conversion"]),
    (r"(?:poc[oa]s|menos) faltas|limpi[oa]s?", ["faltas"]),
    (r"tiros?|remates?|disparos?|rematador(?:es)?", ["tiros"]),
    (r"vallas?(?: invictas?)?|arcos? en cero", ["vallas"]),
    (r"continuidad|titular(?:es)?|regularidad|que jueguen? siempre", ["continuidad"]),
    (r"goles y asistencias|participacion(?:es)? en goles|desequilibrio ofensivo", ["participacion"]),
    (r"atajadas|atajador(?:es)?|ataj[ae]n?|paradas|reflejos", ["atajadas"]),
    (r"salidas del arco|que salga del arco", ["salidas"]),
    (r"pases", ["volumenPase"]),
    (r"defensiv[oa]s?|que defiendan?|marca", ["duelos", "intercepciones", "recuperaciones"]),
    (r"ofensiv[oa]s?|que ataquen?", ["participacion"]),
]
# Van antes las frases que contienen a otras: "salidas del arco", "goles y asistencias".
_METRICAS.sort(key=lambda m: m[1] not in (["salidas"], ["participacion"]))

# "más de 10 goles": palabra -> (total del torneo, métrica cada 90 minutos).
_TOTALES = {
    "goles": ("total.goles", "goles"), "asistencias": ("total.asistencias", "asistencias"),
    "tiros": ("total.tiros", "tiros"), "remates": ("total.tiros", "tiros"),
    "tiros al arco": ("total.tirosAlArco", "tirosAlArco"), "pases clave": ("total.pasesClave", "pasesClave"),
    "regates": ("total.regatesCompletados", "regates"), "faltas": ("total.faltas", "faltas"),
    "recuperaciones": ("total.recuperaciones", "recuperaciones"),
    "intercepciones": ("total.intercepciones", "intercepciones"),
    "atajadas": ("total.atajadas", None), "amarillas": ("total.amarillas", None),
    "minutos": ("minutos", None), "partidos": ("partidos", None), "partidos de titular": ("titular", None),
}



def _nombres_de_torneos():
    """[(expresión, ámbitos)]. Las segundas van antes: "segunda argentina" contiene "argentina"."""
    segundas = [d for d in LIGAS.values() if d.get("segunda")]
    primeras = [d for d in LIGAS.values() if not d.get("segunda")]
    salida = []
    for d in segundas:
        g = gentilicio(d["pais"])
        salida.append((rf"{d['alias']}|(?:segunda|ascenso)(?: division| categoria)? (?:de )?{g}", [d["ambito"]]))
    paises = {d["pais"] for d in LIGAS.values() if d["pais"]} | {"Uruguay"}
    for pais in paises - {d["pais"] for d in segundas}:
        salida.append((rf"(?:segunda|ascenso)(?: division| categoria)? (?:de )?{gentilicio(pais)}", None))
    salida.append((rf"(?:ligas?|futbol|torneo|campeonato|primera)(?: division)? (?:de |del )?{gentilicio('Uruguay')}", None))
    salida.append((r"segundas?(?: division(?:es)?| categorias?)?|(?:del )?ascenso", [d["ambito"] for d in segundas]))
    # Con el país nombrado primero: "serie a de Ecuador" no es la de Brasil.
    salida += [(rf"(?:ligas?|futbol|torneo|campeonato|primera|serie a)(?: division)? (?:de |del )?{gentilicio(d['pais'])}",
                [d["ambito"]]) for d in primeras if d["pais"]]
    salida += [(d["alias"], [d["ambito"]]) for d in primeras if d["alias"]]
    salida.append((r"primera(?: division| categoria)?", [d["ambito"] for d in primeras if d["pais"]]))
    salida.append((r"copa america|seleccion(?:es)?", ["selecciones"]))
    # Las copas también se pueden pedir juntas.
    salida.append((r"copas", [a for a in ("libertadores", "sudamericana") if a in AMBITOS]))
    return salida


_AMBITOS = _nombres_de_torneos()

_RELLENO = set("""a al algun alguna alguno anos año ano aporte bueno buena buenos buenas busca buscame buscando
busco capaz club con cual cuales dame de del el ella en entre equipo es ese eso esta este futbol futbolista
futbolistas gane ganen gran haga hagan hay jugador jugadora jugadores jueguen juegue juega la las liga lo los
llegue mas me mejor mejores mostrame mucha muchas mucho muchos muy necesito o para pelota pelotas pie pierna por
porfa favor que queremos quien quienes quiero sea sean ser su sus tenga tengan tener tiene tipo todo todos top
pero ademas tambien aunque bien e u si no cada partido
un una unas uno unos y ya edad altura clubes club ligas sudamerica sudamericano sudamericanos sudamericana alto alta altos altas joven jovenes""".split())

_VOCABULARIO = """mediocentro mediocampista volante enganche delantero centrodelantero extremo lateral central
defensor arquero portero carrilero zaguero zurdo diestro ambidiestro recuperaciones recuperador intercepciones
asistencias regates gambeta goleador goles despejes bloqueos presion duelos aereos precision atajadas centros
conducciones creativo rematador remates definicion entradas quites minutos partidos progresivos parecido similar
argentino brasileno colombiano uruguayo paraguayo titular desequilibrante anticipo""".split()

_NUMERO = r"(\d+(?:[.,]\d+)?)"


class _Texto:
    """Texto del que se va sacando lo que ya se entendió."""

    def __init__(self, texto):
        self.resto = f" {texto} "

    def sacar(self, patron):
        m = re.search(rf"(?<= )(?:{patron})(?= )", self.resto)
        if m:
            self.resto = self.resto[:m.start()] + "|" + self.resto[m.end():]
        return m

    def palabras(self):
        return [p for p in re.split(r"[ |.,]+", self.resto) if p]


def _numero(texto):
    return float(texto.replace(",", "."))


def _altura(texto):
    n = _numero(texto)
    return n / 100 if n > 3 else n


def interpretar(texto, indice):
    """Devuelve filtros, métricas pedidas, jugador de referencia y lo que no se entendió."""
    r = {"puestos": [], "pierna": None, "ambitos": [], "nacionalidades": [],
         "equipo": None, "nombre": None, "rangos": {}, "metricas": [], "parecidoA": None, "noEntendido": []}
    normal = re.sub(r"(?<!\d)[.,]|[.,](?!\d)", " ", normalizar(texto))
    t = _Texto(" ".join(normal.split()))
    _leer(t, r, indice)

    # Lo que sobra puede ser un equipo, un jugador o un error de tipeo.
    sobra = _nombres(t, r, indice)
    corregidas = []
    for palabra in sobra:
        cerca = get_close_matches(palabra, _VOCABULARIO, 1, 0.8) if len(palabra) >= 5 else []
        if cerca:
            corregidas.append(cerca[0])
        else:
            r["noEntendido"].append(palabra)
    if corregidas:
        otro = _Texto(" ".join(corregidas))
        _leer(otro, r, indice)
        r["noEntendido"] += [p for p in otro.palabras() if p not in _RELLENO]
    return r


def _leer(t, r, indice):
    m = t.sacar(r"(?:(?:muy )?(?:parecid|similar)[a-z]* (?:a|al)|(?:del|al) estilo de|estilo|tipo|como) ([a-z][a-z .]*?)"
                r"(?= (?:pero|que|con|sub|menor|mayor|menos|mas|de menos|zurd|diestr|en)[a-z]*(?: |$)|\s*$)")
    if m:
        jugador = buscar_nombre(m[1], indice)
        if jugador:
            r["parecidoA"] = jugador["id"]
        else:
            r["noEntendido"].append(m[1].strip())

    def rango(clave_, minimo=None, maximo=None):
        antes = r["rangos"].get(clave_, (None, None))
        r["rangos"][clave_] = (antes[0] if minimo is None else minimo, antes[1] if maximo is None else maximo)

    # Altura antes que edad: "más de 1,85" no son años.
    metros = r"([12][.,]\d{1,2}|1[5-9]\d|2[01]\d)(?: ?(?:m|mts?|metros|cm))?(?: de alt(?:o|ura))?(?! [a-z]*(?:gol|asist|min|tiro|remat|partid))"
    if m := t.sacar(rf"(?:mas de|mayor(?:es)? (?:de|a)|minimo|al menos|desde|arriba de) {metros}"):
        rango("estatura", minimo=_altura(m[1]))
    if m := t.sacar(rf"(?:menos de|menor(?:es)? (?:de|a)|maximo|hasta|abajo de) {metros}"):
        rango("estatura", maximo=_altura(m[1]))

    millones = r"(millon(?:es)?|mil|palos)(?: de)?(?: euros?)?"
    if m := t.sacar(rf"(?:de |con )?entre {_NUMERO} y {_NUMERO} {millones}"):
        escala = 1_000 if m[3] == "mil" else 1_000_000
        rango("valorMercado", *sorted((_numero(m[1]) * escala, _numero(m[2]) * escala)))
    if m := t.sacar(rf"(?:que )?(?:valgan? |cuesten? |de |valor )?(?:mas de|al menos|minimo|desde) {_NUMERO} {millones}"):
        rango("valorMercado", minimo=_numero(m[1]) * (1_000 if m[2] == "mil" else 1_000_000))
    if m := t.sacar(rf"(?:que )?(?:valgan? |cuesten? |de |valor )?(?:hasta|menos de|menor a|maximo|por) {_NUMERO} {millones}"):
        rango("valorMercado", maximo=_numero(m[1]) * (1_000 if m[2] == "mil" else 1_000_000))

    for palabra in sorted(_TOTALES, key=len, reverse=True):
        total, por_90 = _TOTALES[palabra]
        cada = r"( por partido| cada 90(?: minutos)?)?"
        if m := t.sacar(rf"(?:con )?entre {_NUMERO} y {_NUMERO} {palabra}{cada}"):
            rango(por_90 if m[3] and por_90 else total, *sorted((_numero(m[1]), _numero(m[2]))))
        if m := t.sacar(rf"(?:con )?(mas de|al menos|minimo|como minimo|desde) {_NUMERO} {palabra}{cada}"):
            # "más de 10 goles" son 11; "más de 1,5 por partido" es desde 1,5.
            entero = m[1] == "mas de" and not (m[3] and por_90)
            rango(por_90 if m[3] and por_90 else total, minimo=_numero(m[2]) + entero)
        if m := t.sacar(rf"(?:con )?(menos de|maximo|como maximo|hasta) {_NUMERO} {palabra}{cada}"):
            entero = m[1] == "menos de" and not (m[3] and por_90)
            rango(por_90 if m[3] and por_90 else total, maximo=_numero(m[2]) - entero)

    if m := t.sacar(r"(?:de )?entre (\d{2}) y (\d{2})(?: anos)?"):
        rango("edad", *sorted((int(m[1]), int(m[2]))))
    if m := t.sacar(r"sub ?(\d{2})"):
        rango("edad", maximo=int(m[1]))
    if m := t.sacar(r"(?:de )?(?:menor(?:es)? (?:de|a)|menos de)(?: los)? (\d{2})(?: anos)?"):
        rango("edad", maximo=int(m[1]) - 1)
    if m := t.sacar(r"(?:de )?hasta (\d{2})(?: anos)?"):
        rango("edad", maximo=int(m[1]))
    if m := t.sacar(r"(?:de )?(?:mayor(?:es)? (?:de|a)|mas de)(?: los)? (\d{2})(?: anos)?"):
        rango("edad", minimo=int(m[1]) + 1)
    if t.sacar(r"joven(?:es)?|juveniles|juvenil|promesas?") and "edad" not in r["rangos"]:
        rango("edad", maximo=23)

    for patron, ambitos in _AMBITOS:
        while t.sacar(patron):
            if ambitos is None:
                r["noEntendido"].append("esa liga (la fuente no la tiene)")
                continue
            r["ambitos"] += [a for a in ambitos if a not in r["ambitos"]]

    if t.sacar(r"zurd[oa]s?|izquierd[oa]s?|(?:pierna|pie) izquierd[oa]"):
        r["pierna"] = "izquierda"
    elif t.sacar(r"diestr[oa]s?|derech[oa]s?|(?:pierna|pie) derech[oa]"):
        r["pierna"] = "derecha"
    elif t.sacar(r"ambidiestr[oa]s?|ambas piernas|dos piernas|ambos perfiles|dos perfiles"):
        r["pierna"] = "ambas"

    # Un rasgo negado que no sabemos puntuar se informa en vez de leerse al revés.
    for patron, metricas in _METRICAS:
        inversa = metricas in (["perdidas"], ["golesRecibidos"], ["tarjetas"], ["faltas"])
        if not inversa and (m := t.sacar(rf"(?:sin|no|poc[oa]s?|menos|que no)(?: teng[ae]n?| hag[ae]n?)? {_MUCHO}(?:{patron})")):
            r["noEntendido"].append(m[0])

    # Primero los puestos: "defensor central" no debe leerse como rasgo defensivo.
    for patron, puestos in _PUESTOS:
        if t.sacar(patron):
            r["puestos"] += [p for p in puestos if p not in r["puestos"]]
    for patron, metricas in _METRICAS:
        while t.sacar(_MUCHO + rf"(?:{patron})"):
            r["metricas"] += [m for m in metricas if m not in r["metricas"]]
    for patron, pais in patrones():
        if t.sacar(patron) and pais not in r["nacionalidades"]:
            r["nacionalidades"].append(pais)


def _nombres(t, r, indice):
    """Busca equipos y jugadores en lo que quedó. Devuelve las palabras sin explicar."""
    sobra = []
    for tramo in t.resto.split("|"):
        palabras = [p for p in re.split(r"[ .,]+", tramo) if p]
        while palabras and palabras[0] in _RELLENO:
            palabras.pop(0)
        while palabras and palabras[-1] in _RELLENO:
            palabras.pop()
        if not palabras:
            continue
        frase = " ".join(palabras)
        equipo = _buscar_equipo(frase, indice)
        if equipo and not r["equipo"]:
            r["equipo"] = equipo
        elif not r["nombre"] and any(contiene(c, frase, entera=True) for c in indice.campanas.values()):
            r["nombre"] = frase
        else:
            sobra += [p for p in palabras if p not in _RELLENO]
    return sobra


def _buscar_equipo(frase, indice):
    exactos = [e for e in indice.equipos if clave(e) == frase]
    parciales = [e for e in indice.equipos if f" {frase} " in f" {clave(e)} "]
    # "River" es River Plate antes que Boston River.
    parciales.sort(key=lambda e: (not clave(e).startswith(frase + " "), -indice.tamanio_equipo[e], len(e)))
    return (exactos or parciales or [None])[0]


def contiene(campana, frase, entera=False):
    """Cada palabra de la frase es una palabra del nombre (o su comienzo, si no se pide entera)."""
    if "_nombre" not in campana:
        campana["_nombre"] = clave(campana["nombre"] + " " + campana["nombreCompleto"]).split()
    if entera:
        return set(frase.split()) <= set(campana["_nombre"])
    return all(any(n.startswith(p) for n in campana["_nombre"]) for p in frase.split())


def buscar_nombre(texto, indice):
    """La campaña que mejor responde a un nombre: coincidencia exacta y, después, más minutos."""
    frase = clave(texto)
    if not frase:
        return None
    candidatos = [c for c in indice.campanas.values() if contiene(c, frase)]

    def orden(c):
        palabras = set(frase.split())
        return (clave(c["nombre"]) == frase, palabras <= set(clave(c["nombre"]).split()),
                palabras <= set(c["_nombre"]), c["evaluada"], c["minutos"])
    return max(candidatos, key=orden, default=None)
