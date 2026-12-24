# Football Scout Analytics

Buscador de futbolistas para scouting, enfocado en Sudamérica. Escribís lo que necesitás en español y devuelve jugadores ordenados de 0 a 100 según cuánto encajan, con los motivos.

Proyecto personal de mi formación en Ingeniería en Informática y Data Analytics.

## Cómo usarlo

Hace falta Python 3.10 o superior. No hay que instalar nada más.

```bash
python -m scout
```

La primera vez descarga unos 4.300 partidos y tarda unos minutos. Después abre `http://localhost:8000` y, mientras esté abierto, revisa solo cada 7 días si hay datos nuevos.

También funciona desde la terminal:

```bash
python -m scout buscar "extremo zurdo sub 23 de la liga argentina"
```

```bash
python -m scout actualizar
```

### Qué se le puede pedir

- **Puesto, pierna, edad, altura y valor:** "defensor central de más de 1,85 hasta 3 millones"
- **Cualidades:** "delantero goleador", "arquero con vallas invictas", "lateral con asistencias"
- **Mínimos y máximos:** "delantero con entre 5 y 10 goles", "extremo con más de 1,5 tiros por partido"
- **Liga, equipo o nacionalidad:** "enganche uruguayo del Brasileirão", "central de la segunda argentina"
- **Parecidos:** "parecido a Leandro Paredes"

En la página, **Mínimos y máximos** permite acotar cada dato: edad, valor, altura, minutos, goles, tiros, faltas, atajadas y el resto.

Lo que no entiende lo muestra en pantalla.

## Datos

Temporada 2026, al 23 de diciembre. "Con detalle" son los partidos con formación y eventos completos; el resto se descarta.

| Torneo | Partidos con detalle | Tiros, faltas y atajadas |
|---|---|---|
| Liga Profesional (Argentina) | 509 de 510 | Sí |
| Primera Nacional (Argentina, segunda) | 663 de 668 | No |
| Brasileirão | 379 de 380 | Sí |
| Brasileirão Serie B (segunda) | 375 de 384 | Sí |
| Liga 1 de Perú | 306 de 310 | Sí |
| Primera de Chile | 238 de 240 | Sí |
| Liga colombiana | 419 de 420 | Sí |
| LigaPro de Ecuador | 311 de 312 | Sí |
| Liga boliviana | 181 de 240 | En 141 |
| Primera de Paraguay | 132 de 264 | En 89 |
| Primera de Venezuela | 117 de 233 | No |
| Copa Libertadores | 154 de 155 | Sí |
| Copa Sudamericana | 157 de 157 | Sí |

En todos hay goles, asistencias, minutos, tarjetas y goles en contra. La Copa América 2024 suma pases, duelos, recuperaciones, regates y presión.

**No están** la liga uruguaya (casi no tiene formaciones cargadas) ni las segundas de Chile, Perú, Colombia y los demás países: la fuente no las ofrece.

Las ligas salen de ESPN, por un servicio público pero no documentado que puede cambiar sin aviso. Pierna, valor de mercado y contrato salen de [Transfermarkt Datasets](https://github.com/dcaribou/transfermarkt-datasets), en pausa desde julio de 2026; muchos jugadores de las ligas más chicas no los tienen. La Copa América sale de [StatsBomb Open Data](https://github.com/statsbomb/open-data). Los datos no se incluyen en el repositorio.

## Cómo se calcula el puntaje

1. Cada jugador se compara con los de su puesto en su mismo torneo.
2. Se mide cada 90 minutos. Hay que haber jugado el 30 % de los minutos posibles, y al menos 270.
3. Con pocos minutos, el número se acerca al promedio del puesto para que una racha corta no engañe.
4. Si pedís algo puntual, pesa 80 % eso y 20 % el nivel general. Los pesos están en `scout/config.py`.

**Límites:** sin pases ni duelos en las ligas, el puntaje de defensores y mediocampistas es orientativo. Los puntajes de ligas distintas no miden la diferencia de nivel entre ellas.

## Estructura

```text
scout/          motor de búsqueda
  config.py         ligas, métricas y pesos
  espn.py           ligas y copas sudamericanas
  transfermarkt.py  pierna, valor y contrato
  statsbomb.py      Copa América
  carga.py          actualización incremental
  puntajes.py       percentiles por puesto
  consulta.py       interpretación del texto
  buscador.py       búsqueda, ficha, parecidos y comparación
  servidor.py, web/ página local
sql/            modelo original en MySQL y consultas de práctica (correr en orden, 01 a 05)
tests/          pruebas: python -m unittest
docs/           diseño y plan
```

## Autor

**Giovanni Incardona**, estudiante de Ingeniería en Informática (UADE).

Intereses: Data Analytics, Sistemas, Automatización y Desarrollo de Software.
