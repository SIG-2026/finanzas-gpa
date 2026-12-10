"""Catálogo de categorías y clasificador por palabras clave (español de Colombia)."""
from __future__ import annotations

import re
import unicodedata

CATEGORIAS_GASTO: dict[str, tuple[str, ...]] = {
    "Alimentación": ("mercado", "supermercado", "exito", "carulla", "d1", "ara", "olimpica", "jumbo",
                     "almuerzo", "desayuno", "comida", "cena", "restaurante", "domicilio", "rappi",
                     "panaderia", "fruta", "verdura", "carne", "tienda", "onces", "cafe", "corrientazo"),
    "Vivienda": ("arriendo", "arrendamiento", "administracion", "hipoteca", "predial", "reparacion casa"),
    "Servicios públicos": ("luz", "energia", "agua", "acueducto", "gas", "internet", "celular", "plan movil",
                           "telefono", "epm", "codensa", "enel", "claro", "movistar", "tigo", "etb", "servicios"),
    "Transporte": ("taxi", "uber", "didi", "cabify", "bus", "transmilenio", "metro", "sitp", "gasolina",
                   "tanqueo", "peaje", "parqueadero", "soat", "tecnomecanica", "pasaje", "moto", "carro"),
    "Salud": ("medico", "drogueria", "medicamento", "eps", "prepagada", "odontologo", "examen", "farmacia",
              "cita", "terapia", "gafas"),
    "Educación": ("colegio", "universidad", "matricula", "curso", "libro", "pension colegio", "utiles"),
    "Deudas": ("cuota", "tarjeta", "credito", "prestamo", "abono deuda", "libranza", "gota a gota"),
    "Entretenimiento": ("cine", "netflix", "spotify", "disney", "hbo", "rumba", "fiesta", "concierto",
                        "juego", "bar", "cerveza", "trago", "paseo", "viaje", "hotel"),
    "Ropa y personal": ("ropa", "zapatos", "peluqueria", "barberia", "maquillaje", "gimnasio", "gym"),
    "Hogar": ("aseo", "detergente", "mueble", "electrodomestico", "empleada", "lavanderia"),
    "Mascotas": ("perro", "gato", "veterinario", "concentrado", "mascota"),
    "Ahorro e inversión": ("ahorro", "cdt", "fic", "fondo", "inversion", "pension voluntaria", "afc"),
    "Regalos y donaciones": ("regalo", "donacion", "diezmo", "ofrenda", "cumpleanos"),
    "Impuestos": ("impuesto", "renta", "dian", "retencion", "4x1000"),
}

CATEGORIAS_INGRESO: dict[str, tuple[str, ...]] = {
    "Salario": ("salario", "sueldo", "nomina", "quincena", "prima"),
    "Honorarios": ("honorarios", "freelance", "servicios prestados", "consultoria"),
    "Arriendos recibidos": ("me pagaron arriendo", "arriendo recibido", "canon"),
    "Rendimientos": ("rendimiento", "intereses", "dividendo"),
    "Otros ingresos": ("venta", "reembolso", "bono", "regalo recibido"),
}

CATEGORIA_POR_DEFECTO = {"gasto": "Otros", "ingreso": "Otros ingresos"}


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar palabras clave."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return sin_tildes.lower().strip()


def todas_las_categorias(tipo: str = "gasto") -> list[str]:
    fuente = CATEGORIAS_GASTO if tipo == "gasto" else CATEGORIAS_INGRESO
    return [*fuente.keys(), CATEGORIA_POR_DEFECTO[tipo]]


def clasificar(texto: str, tipo: str = "gasto") -> str:
    """Devuelve la categoría cuya palabra clave aparezca en el texto (la más larga gana)."""
    t = normalizar(texto)
    fuente = CATEGORIAS_GASTO if tipo == "gasto" else CATEGORIAS_INGRESO
    # Coincidencia exacta con el nombre de una categoría ("en Transporte").
    for cat in fuente:
        if re.search(rf"\b{re.escape(normalizar(cat))}\b", t):
            return cat
    mejor, largo = CATEGORIA_POR_DEFECTO[tipo], 0
    for cat, claves in fuente.items():
        for clave in claves:
            if len(clave) > largo and re.search(rf"\b{re.escape(clave)}\b", t):
                mejor, largo = cat, len(clave)
    return mejor


def categoria_valida(nombre: str, tipo: str = "gasto") -> str:
    """Ajusta un nombre libre a una categoría del catálogo (o la clasifica)."""
    n = normalizar(nombre)
    for cat in todas_las_categorias(tipo):
        if normalizar(cat) == n:
            return cat
    return clasificar(nombre, tipo)
