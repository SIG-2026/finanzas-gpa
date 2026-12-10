"""finanzas_core: control de gastos, alertas de sobreendeudamiento y ahorro/inversión (COP)."""
from .ahorro import AVISO_LEGAL, PORTAFOLIOS, plan_ahorro, progreso_meta
from .categorias import clasificar, todas_las_categorias
from .db import crear_motor, fabrica_sesiones
from .endeudamiento import Alerta, Diagnostico, comparar_estrategias, diagnosticar, simular_pago
from .gastos import Resumen, resumir
from .parser_texto import ErrorInterpretacion, interpretar
from .repositorio import NoEncontrado, Repositorio
from .servicio import FinanzasGPA, abrir

__version__ = "0.1.0"
__all__ = [
    "AVISO_LEGAL", "PORTAFOLIOS", "Alerta", "Diagnostico", "ErrorInterpretacion", "FinanzasGPA",
    "NoEncontrado", "Repositorio", "Resumen", "abrir", "clasificar", "comparar_estrategias", "crear_motor",
    "diagnosticar", "fabrica_sesiones", "interpretar", "plan_ahorro", "progreso_meta", "resumir",
    "simular_pago", "todas_las_categorias",
]
