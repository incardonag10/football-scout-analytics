"""Países: nombre en la fuente -> (nombre en español, raíces del gentilicio)."""
from .texto import clave

_TABLA = """
Albania|Albania|albanes
Algeria|Argelia|argelin
Angola|Angola|angolen
Argentina|Argentina|argentin
Armenia|Armenia|armeni
Australia|Australia|australian
Austria|Austria|austriac
Azerbaijan|Azerbaiyán|azerbaiyan
Belarus|Bielorrusia|bielorrus
Belgium|Bélgica|belga
Benin|Benín|benines
Bolivia|Bolivia|bolivian
Bosnia and Herzegovina|Bosnia y Herzegovina|bosni
Brazil|Brasil|brasiler,brasilen
Bulgaria|Bulgaria|bulgar
Burkina Faso|Burkina Faso|burkines
Burundi|Burundi|burundes
Cameroon|Camerún|camerunes
Canada|Canadá|canadiens
Cape Verde|Cabo Verde|caboverdian
Central African Republic|República Centroafricana|centroafrican
Chad|Chad|chadian
Chile|Chile|chilen
China|China|chin
Colombia|Colombia|colombian
Comoros|Comoras|comorens
Congo (Brazzaville)|Congo|
Congo, (Kinshasa)|R. D. del Congo|congoles,congolen
Costa Rica|Costa Rica|costarricens
Croatia|Croacia|croat
Curaçao|Curazao|
Cyprus|Chipre|chipriot
Czech Republic|República Checa|chec
Côte d'Ivoire|Costa de Marfil|marfilen
Denmark|Dinamarca|danes
Dominican Republic|República Dominicana|dominican
Ecuador|Ecuador|ecuatorian
Egypt|Egipto|egipci
England|Inglaterra|ingles
Equatorial Guinea|Guinea Ecuatorial|ecuatoguinean
Estonia|Estonia|estoni
Finland|Finlandia|finlandes
France|Francia|frances
French Guiana|Guayana Francesa|
Gabon|Gabón|gabones
Gambia|Gambia|gambian
Georgia|Georgia|georgian
Germany|Alemania|aleman
Ghana|Ghana|ghanes
Greece|Grecia|grieg
Guadeloupe|Guadalupe|
Guinea|Guinea|guinean
Guinea-Bissau|Guinea-Bisáu|
Haiti|Haití|haitian
Honduras|Honduras|hondurens
Hungary|Hungría|hungar
Iceland|Islandia|islandes
Iran, Islamic Republic of|Irán|irani
Iraq|Irak|iraqui
Ireland|Irlanda|irlandes
Israel|Israel|israeli
Italy|Italia|italian
Jamaica|Jamaica|jamaiquin,jamaican
Japan|Japón|japones
Kenya|Kenia|kenian
Korea (South)|Corea del Sur|corean,surcorean
Kosovo|Kosovo|kosovar
Liechtenstein|Liechtenstein|
Lithuania|Lituania|lituan
Luxembourg|Luxemburgo|luxemburgues
Macedonia, Republic of|Macedonia del Norte|macedoni
Madagascar|Madagascar|malgach
Mali|Malí|malien
Martinique|Martinica|
Mauritania|Mauritania|mauritan
Mexico|México|mexican
Moldova|Moldavia|moldav
Montenegro|Montenegro|montenegrin
Morocco|Marruecos|marroqui
Mozambique|Mozambique|mozambiquen
Netherlands|Países Bajos|neerlandes,holandes
New Zealand|Nueva Zelanda|neozelandes
Nigeria|Nigeria|nigerian
Northern Ireland|Irlanda del Norte|norirlandes
Norway|Noruega|norueg
Panama|Panamá|panamen
Paraguay|Paraguay|paraguay
Peru|Perú|peruan
Philippines|Filipinas|filipin
Poland|Polonia|polac
Portugal|Portugal|portugues
Qatar|Catar|catari,qatari
Romania|Rumania|ruman
Russia|Rusia|rus
Réunion|Reunión|
Saudi Arabia|Arabia Saudita|saudi
Scotland|Escocia|escoces
Senegal|Senegal|senegales
Serbia|Serbia|serbi
Sierra Leone|Sierra Leona|
Slovakia|Eslovaquia|eslovac
Slovenia|Eslovenia|esloven
South Africa|Sudáfrica|sudafrican
Spain|España|espanol
Suriname|Surinam|
Syria|Siria|siri
El Salvador|El Salvador|salvadoren
Guatemala|Guatemala|guatemaltec
Lebanon|Líbano|libanes
Malaysia|Malasia|malasi
Puerto Rico|Puerto Rico|puertorriquen
Sweden|Suecia|suec
Switzerland|Suiza|suiz
Togo|Togo|togoles
Tunisia|Túnez|tunecin
Turkey|Turquía|turc
Ukraine|Ucrania|ucranian
United States of America|Estados Unidos|estadounidens
Uruguay|Uruguay|uruguay
Venezuela (Bolivarian Republic)|Venezuela|venezolan
Wales|Gales|gales
Zimbabwe|Zimbabue|zimbabuens
"""

# Otras formas de escribir los países de la tabla.
_ALIAS = {
    "korea south": "Korea (South)", "cote divoire": "Côte d'Ivoire", "turkiye": "Turkey",
    "bosnia herzegovina": "Bosnia and Herzegovina", "united states": "United States of America",
    "dr congo": "Congo, (Kinshasa)", "congo": "Congo (Brazzaville)", "czechia": "Czech Republic",
    "the gambia": "Gambia", "north macedonia": "Macedonia, Republic of", "iran": "Iran, Islamic Republic of",
    "venezuela": "Venezuela (Bolivarian Republic)", "bolivia plurinational state of": "Bolivia",
}

_FILAS = [linea.split("|") for linea in _TABLA.strip().splitlines()]
_ESPANOL = {clave(fuente): espanol for fuente, espanol, _ in _FILAS}
# Terminaciones de gentilicio: argentin-o/a/os/as, frances-a/es, marroqui-es, belga-s...
_TERMINACION = r"(?:o|a|os|as|e|es|s|i|is)?"


def igual_pais(nombre):
    """Una misma clave para las distintas formas de escribir un país."""
    n = clave(nombre or "")
    return clave(_ALIAS.get(n, n))


def en_espanol(fuente):
    return _ESPANOL.get(igual_pais(fuente), fuente)


def gentilicio(espanol):
    """Expresión para un país o su gentilicio: 'argentina', 'argentino', 'argentinos'..."""
    raices = next(r for _, nombre, r in _FILAS if nombre == espanol)
    return "(?:" + "|".join([clave(espanol), *(r + _TERMINACION for r in raices.split(",") if r)]) + ")"


def patrones():
    """[(expresión regular, nombre en español)], de los nombres más largos a los más cortos."""
    salida = []
    for _, espanol, raices in _FILAS:
        salida.append((clave(espanol), espanol))
        salida += [(r + _TERMINACION, espanol) for r in raices.split(",") if r]
    salida += [("usa", "Estados Unidos"), ("corea", "Corea del Sur"), ("holanda", "Países Bajos"),
               ("qatar", "Catar"), ("macedonia", "Macedonia del Norte")]
    return sorted(salida, key=lambda p: -len(p[0]))
