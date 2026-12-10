"""Esquemas de entrada/salida de la API (descripciones pensadas para Copilot)."""
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from finanzas_core.endeudamiento import Alerta

Tipo = Literal["gasto", "ingreso"]
TipoDeuda = Literal["tarjeta", "consumo", "libranza", "vehiculo", "hipotecario", "educativo", "informal", "otro"]
Perfil = Literal["conservador", "moderado", "arriesgado"]


class Orm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PerfilSalida(Orm):
    id: str
    nombre: str
    ingreso_mensual: int = Field(description="Ingreso mensual neto en COP")
    ahorro_liquido: int = Field(description="Ahorro disponible de inmediato (fondo de emergencia) en COP")
    perfil_riesgo: Perfil


class PerfilEntrada(BaseModel):
    nombre: Optional[str] = None
    ingreso_mensual: Optional[int] = Field(None, ge=0, description="Ingreso mensual neto en COP")
    ahorro_liquido: Optional[int] = Field(None, ge=0, description="Ahorro disponible en COP")
    perfil_riesgo: Optional[Perfil] = None


class TextoEntrada(BaseModel):
    texto: str = Field(description="Frase del usuario, p. ej. 'registra 45.000 en mercado' o '20 mil taxi ayer'",
                       min_length=1, max_length=300)


class MovimientoEntrada(BaseModel):
    texto: Optional[str] = Field(None, max_length=300,
                                 description="Frase libre a interpretar. Si se envían monto/categoría, prevalecen.")
    monto: Optional[int] = Field(None, gt=0, description="Valor en pesos colombianos (COP), entero")
    tipo: Optional[Tipo] = Field(None, description="gasto o ingreso")
    categoria: Optional[str] = Field(None, description="Categoría, p. ej. Alimentación, Transporte, Vivienda")
    fecha: Optional[date] = Field(None, description="Fecha AAAA-MM-DD; por defecto hoy")
    descripcion: Optional[str] = Field(None, max_length=250)


class MovimientoSalida(Orm):
    id: int
    fecha: date
    tipo: Tipo
    monto: int
    categoria: str
    descripcion: str


class InterpretacionSalida(BaseModel):
    monto: int
    tipo: Tipo
    categoria: str
    fecha: date
    descripcion: str
    advertencias: list[str]
    mensaje: str


class RegistroSalida(BaseModel):
    movimiento: MovimientoSalida
    advertencias: list[str]
    alertas: list[Alerta] = Field(description="Alertas activas tras registrar (mencionarlas al usuario)")
    mensaje: str


class PresupuestoEntrada(BaseModel):
    categoria: str
    monto_mensual: int = Field(ge=0, description="Tope mensual en COP; 0 elimina el presupuesto")


class DeudaEntrada(BaseModel):
    nombre: str = Field(description="Nombre, p. ej. 'Tarjeta Visa banco X'")
    tipo: TipoDeuda = "consumo"
    saldo: int = Field(gt=0, description="Saldo pendiente en COP")
    cuota_mensual: int = Field(ge=0, description="Cuota mensual en COP")
    tasa_ea: float = Field(0, ge=0, description="Tasa efectiva anual. Acepta 0.28 o 28 para 28 % E.A.")


class DeudaCambio(BaseModel):
    nombre: Optional[str] = None
    saldo: Optional[int] = Field(None, ge=0)
    cuota_mensual: Optional[int] = Field(None, ge=0)
    tasa_ea: Optional[float] = Field(None, ge=0)


class DeudaSalida(Orm):
    id: int
    nombre: str
    tipo: str
    saldo: int
    cuota_mensual: int
    tasa_ea: float


class MetaEntrada(BaseModel):
    nombre: str
    objetivo: int = Field(gt=0, description="Valor meta en COP")
    fecha_limite: Optional[date] = None
    ahorrado: int = Field(0, ge=0)


class AbonoEntrada(BaseModel):
    monto: int = Field(description="Valor a sumar (negativo para retirar) en COP")


class MetaSalida(BaseModel):
    id: int
    nombre: str
    objetivo: int
    ahorrado: int
    fecha_limite: Optional[date]
    porcentaje: float
    faltante: int
    meses_restantes: Optional[int]
    ahorro_mensual_necesario: Optional[int]


class IngresoEntrada(BaseModel):
    usuario: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")
    clave: str = Field(min_length=1, max_length=200)


class RegistroEntrada(IngresoEntrada):
    clave: str = Field(min_length=8, max_length=200, description="Mínimo 8 caracteres")
    codigo: Optional[str] = Field(None, max_length=100, description="Código de invitación, si se exige")


class AlertasSalida(BaseModel):
    nivel_general: Literal["verde", "amarillo", "rojo"]
    alertas: list[Alerta]
    mensaje: str
