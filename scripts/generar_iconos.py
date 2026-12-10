"""Genera los íconos PNG (PWA y paquete de Copilot) sin dependencias externas."""
import struct
import zlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
FONDO = (15, 74, 150, 255)    # #0f4a96
BLANCO = (255, 255, 255, 255)
TRANSPARENTE = (0, 0, 0, 0)


def png(ruta: Path, ancho: int, pixeles) -> None:
    filas = b"".join(b"\x00" + b"".join(struct.pack("4B", *pixeles(x, y)) for x in range(ancho)) for y in range(ancho))

    def trozo(tipo, datos):
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos) & 0xFFFFFFFF)

    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, ancho, 8, 6, 0, 0, 0))
                     + trozo(b"IDAT", zlib.compress(filas, 9)) + trozo(b"IEND", b""))


def barras(n: int, x: int, y: int) -> bool:
    """Tres barras ascendentes (gráfico de ahorro) dentro de la zona segura central (60 %)."""
    u = n / 10
    base = 7.6 * u
    for i, alto in enumerate((2.2, 3.6, 5.0)):
        izq = (2.4 + i * 1.9) * u
        if izq <= x < izq + 1.4 * u and base - alto * u <= y < base:
            return True
    return False


def icono(n: int, contorno: bool = False):
    def pix(x, y):
        if barras(n, x, y):
            return BLANCO
        return TRANSPARENTE if contorno else FONDO
    return pix


if __name__ == "__main__":
    for n in (192, 512):
        png(RAIZ / "web" / "iconos" / f"icono-{n}.png", n, icono(n))
    png(RAIZ / "copilot" / "plantillas" / "color.png", 192, icono(192))
    png(RAIZ / "copilot" / "plantillas" / "outline.png", 32, icono(32, contorno=True))
    print("Íconos generados.")
