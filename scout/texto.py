"""Normalización de texto para comparar sin tildes, mayúsculas ni signos."""
import re
import unicodedata

_ESPECIALES = str.maketrans({"ø": "o", "Ø": "O", "ł": "l", "Ł": "L", "đ": "d", "Đ": "D",
                             "ß": "ss", "æ": "ae", "Æ": "AE", "œ": "oe", "ı": "i"})


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", texto.translate(_ESPECIALES))
    texto = "".join(c for c in texto if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9.,]+", " ", texto).strip()


def clave(texto):
    """Como normalizar, pero sin puntos ni comas: sirve para nombres."""
    return " ".join(re.sub(r"[.,]", " ", normalizar(texto)).split())
