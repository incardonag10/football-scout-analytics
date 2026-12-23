# Football Scout Analytics

Buscador de futbolistas para scouting, enfocado en Sudamérica. Escribís lo que necesitás en español y devuelve jugadores ordenados de 0 a 100 según cuánto encajan, con los motivos.

Proyecto personal de mi formación en Ingeniería en Informática y Data Analytics.

## Cómo usarlo

Hace falta Python 3.10 o superior. No hay que instalar nada más.

```bash
python -m scout
```

La primera vez descarga unos 200 MB y tarda unos minutos. Después abre `http://localhost:8000` y, mientras esté abierto, revisa solo cada 7 días si hay datos nuevos.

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
- **Totales:** "delantero con más de 5 goles"
- **Liga, equipo o nacionalidad:** "enganche uruguayo del Brasileirão"
- **Parecidos:** "parecido a Leandro Paredes"

Lo que no entiende lo muestra en pantalla.

## Datos

| Torneo | Período | Qué mide |
|---|---|---|
| Liga Profesional (Argentina) | ene–may 2026 | Goles, asistencias, minutos, tarjetas y goles en contra |
| Brasileirão | ene–jun 2026 | Lo mismo |
| Liga colombiana | jul–nov 2025 | Lo mismo |
| Copa América | 2024 | Además pases, duelos, recuperaciones, regates y presión |

Las ligas y los perfiles salen de [Transfermarkt Datasets](https://github.com/dcaribou/transfermarkt-datasets), que está en pausa desde julio de 2026. La Copa América sale de [StatsBomb Open Data](https://github.com/statsbomb/open-data). Los datos no se incluyen en el repositorio.

## Cómo se calcula el puntaje

1. Cada jugador se compara con los de su puesto en su mismo torneo.
2. Se mide cada 90 minutos. Hay que haber jugado el 30 % de los minutos posibles, y al menos 270.
3. Con pocos minutos, el número se acerca al promedio del puesto para que una racha corta no engañe.
4. Si pedís algo puntual, pesa 80 % eso y 20 % el nivel general. Los pesos están en `scout/config.py`.

**Límites:** sin pases ni duelos en las ligas, el puntaje de defensores y mediocampistas es orientativo y se apoya en el valor de mercado, que es una opinión y no un rendimiento. Los puntajes de ligas distintas no miden la diferencia de nivel entre ellas.

## Estructura

```text
scout/          motor de búsqueda
  config.py         ligas, métricas y pesos
  transfermarkt.py  ligas sudamericanas y perfiles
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
