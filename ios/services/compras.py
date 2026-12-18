"""Casos de uso de compras (facturas de proveedores con IVA).

docs/AJUSTES_V1.1.md, etapa 5 (D2, D3): el monto cargado es el total con
IVA incluido, igual que en los remitos; el IVA se calcula solo con la
misma fórmula (ios/domain/calculos.py) a partir de la tasa (21% por
defecto, o 10,5%/0% por factura). Si se corrige el IVA a mano, la compra
queda marcada "IVA manual".
"""

from __future__ import annotations

import sqlite3
from decimal import Decimal

from ios.data import compras as datos
from ios.data import configuracion as datos_configuracion
from ios.data import proveedores as datos_proveedores
from ios.domain.calculos import calcular_iva_discriminado


def alta_compra(
    conexion: sqlite3.Connection,
    proveedor_id: int,
    fecha: str,
    numero_factura: str,
    monto: Decimal,
    tasa_iva: Decimal | None = None,
    iva: Decimal | None = None,
    pedido_id: int | None = None,
) -> int:
    """``tasa_iva`` por defecto es la de configuración (21%). ``iva`` por
    defecto es el calculado a partir de ``monto`` y ``tasa_iva``; si se pasa
    un valor distinto del calculado, la compra queda marcada "IVA manual".
    ``pedido_id`` vincula esta factura con el pedido a proveedor que la
    generó (plan de detalle de comprobantes, etapa 5.3: al marcar un pedido
    recibido, se carga de una la factura asociada)."""
    if datos_proveedores.obtener_proveedor(conexion, proveedor_id) is None:
        raise ValueError(f"No existe el proveedor {proveedor_id}.")

    numero_factura = str(numero_factura).strip()
    if not numero_factura:
        raise ValueError("El número de factura es obligatorio.")

    config = datos_configuracion.obtener_configuracion(conexion)
    if tasa_iva is None:
        tasa_iva = config["iva_pct"]

    iva_calculado = calcular_iva_discriminado(monto, True, tasa_iva, config["redondeo_decimales"])
    if iva is None:
        iva_final = iva_calculado
        iva_manual = False
    else:
        iva_final = iva
        iva_manual = iva != iva_calculado

    compra_id = datos.insertar_compra(
        conexion, proveedor_id, fecha, numero_factura, monto, iva_final, tasa_iva, iva_manual,
        pedido_id=pedido_id,
    )
    conexion.commit()
    return compra_id


def listar_compras(
    conexion: sqlite3.Connection, proveedor_id: int | None = None, mes: str | None = None
) -> list[sqlite3.Row]:
    return datos.listar_compras(conexion, proveedor_id=proveedor_id, mes=mes)


def editar_compra(
    conexion: sqlite3.Connection,
    compra_id: int,
    proveedor_id: int | None = None,
    fecha: str | None = None,
    numero_factura: str | None = None,
    monto: Decimal | None = None,
    tasa_iva: Decimal | None = None,
    iva: Decimal | None = None,
) -> None:
    """Corrige una factura de proveedor ya cargada. Cualquier campo que no
    se pase conserva su valor actual. El IVA se recalcula a partir del
    monto y la tasa_iva vigentes, salvo que se pase ``iva`` explícito
    (mismo criterio de "IVA manual" que ``alta_compra``). No toca la caja:
    una compra es deuda en cuenta corriente, no afecta la caja hasta que
    se registra un pago a proveedor."""
    compra = datos.obtener_compra(conexion, compra_id)
    if compra is None:
        raise ValueError(f"No existe la compra {compra_id}.")

    proveedor_id_nuevo = compra["proveedor_id"] if proveedor_id is None else proveedor_id
    if datos_proveedores.obtener_proveedor(conexion, proveedor_id_nuevo) is None:
        raise ValueError(f"No existe el proveedor {proveedor_id_nuevo}.")

    numero_factura_nuevo = (
        compra["numero_factura"] if numero_factura is None else str(numero_factura).strip()
    )
    if not numero_factura_nuevo:
        raise ValueError("El número de factura es obligatorio.")

    fecha_nueva = compra["fecha"] if fecha is None else fecha
    monto_nuevo = compra["monto"] if monto is None else monto
    tasa_iva_nueva = compra["tasa_iva"] if tasa_iva is None else tasa_iva

    config = datos_configuracion.obtener_configuracion(conexion)
    iva_calculado = calcular_iva_discriminado(
        monto_nuevo, True, tasa_iva_nueva, config["redondeo_decimales"]
    )
    if iva is None:
        iva_final = iva_calculado
        iva_manual = False
    else:
        iva_final = iva
        iva_manual = iva != iva_calculado

    datos.actualizar_compra(
        conexion,
        compra_id,
        {
            "proveedor_id": proveedor_id_nuevo,
            "fecha": fecha_nueva,
            "numero_factura": numero_factura_nuevo,
            "monto": monto_nuevo,
            "tasa_iva": tasa_iva_nueva,
            "iva": iva_final,
            "iva_manual": int(iva_manual),
        },
    )
    conexion.commit()


def eliminar_compra(conexion: sqlite3.Connection, compra_id: int) -> None:
    """Elimina una factura de proveedor cargada por error. No afecta la
    caja (ver ``editar_compra``); si ya se le aplicaron pagos a cuenta del
    proveedor, esos pagos quedan igual (los pagos a proveedor no están
    vinculados a una factura puntual)."""
    if datos.obtener_compra(conexion, compra_id) is None:
        raise ValueError(f"No existe la compra {compra_id}.")
    datos.eliminar_compra(conexion, compra_id)
    conexion.commit()
