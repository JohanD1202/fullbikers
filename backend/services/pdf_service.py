"""Generación de informes PDF (pedidos, ventas e inventario) con fpdf2.

Recibe los datos ya consultados (services/reporte_service.datos_informe) y
devuelve los bytes del PDF. No consulta la base de datos ni escribe archivos:
el PDF se genera en memoria y se envía como descarga o adjunto de correo.

Se usan las fuentes estándar de PDF (Helvetica, Latin-1): cubren el español
(tildes, ñ, ¿, ¡). Cualquier carácter fuera de Latin-1 se reemplaza por "?".
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fpdf import FPDF
from fpdf.fonts import FontFace

# Colombia: UTC-5 todo el año (sin horario de verano). Se evita zoneinfo
# porque en Windows requiere el paquete tzdata.
ZONA = timezone(timedelta(hours=-5), "COT")
TITULOS = {
    "pedidos": "Informe de pedidos",
    "ventas": "Informe de ventas",
    "inventario": "Informe de inventario",
}
NOMBRES_ESTADO = {
    "pendiente": "Pendiente", "confirmado": "Confirmado", "en_preparacion": "En preparación",
    "enviado": "Enviado", "entregado": "Entregado", "cancelado": "Cancelado",
}
_COLOR_MARCA = (196, 30, 58)
_ENCABEZADO = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=_COLOR_MARCA)


def _latin1(texto):
    return str(texto if texto is not None else "").encode("latin-1", "replace").decode("latin-1")


def pesos(valor):
    """'1234567.50' -> '$ 1.234.568' (COP sin decimales, como en la tienda)."""
    numero = Decimal(str(valor)).quantize(Decimal("1"))
    return "$ " + f"{numero:,}".replace(",", ".")


def _fecha_local(iso):
    return datetime.fromisoformat(iso).astimezone(ZONA).strftime("%Y-%m-%d %H:%M")


class _Documento(FPDF):
    def __init__(self, titulo, subtitulo):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.titulo = _latin1(titulo)
        self.subtitulo = _latin1(subtitulo)
        self.generado = datetime.now(ZONA).strftime("%Y-%m-%d %H:%M")
        self.set_auto_page_break(auto=True, margin=18)
        self.set_title(self.titulo)
        self.set_author("FullBikers")
        self.set_creator("API FullBikers")
        self.add_page()

    def header(self):
        self.set_font("Helvetica", "B", 16)
        self.set_text_color(*_COLOR_MARCA)
        self.cell(0, 8, "FullBikers", new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(0, 0, 0)
        self.set_font("Helvetica", "B", 12)
        self.cell(0, 7, self.titulo, new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 9)
        self.set_text_color(90, 90, 90)
        self.cell(0, 5, self.subtitulo, new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(0, 0, 0)
        self.ln(3)

    def footer(self):
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 6, _latin1(f"Generado el {self.generado} (hora de Colombia) - Página {self.page_no()}/{{nb}}"),
                  align="C")

    def seccion(self, texto):
        self.ln(2)
        self.set_font("Helvetica", "B", 11)
        self.cell(0, 7, _latin1(texto), new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 9)

    def nota(self, texto):
        self.set_font("Helvetica", "I", 9)
        self.multi_cell(0, 5, _latin1(texto), new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 9)

    def tabla(self, encabezados, filas, anchos, alinear=None, vacio="Sin registros en el periodo."):
        if not filas:
            self.nota(vacio)
            return
        self.set_font("Helvetica", "", 9)
        with self.table(col_widths=anchos, headings_style=_ENCABEZADO, line_height=5.5,
                        text_align=alinear or "LEFT", first_row_as_headings=True) as tabla:
            fila = tabla.row()
            for encabezado in encabezados:
                fila.cell(_latin1(encabezado))
            for datos in filas:
                fila = tabla.row()
                for valor in datos:
                    fila.cell(_latin1(valor))
        self.ln(2)

    def indicadores(self, pares):
        """Lista de (etiqueta, valor) en dos columnas."""
        self.tabla(("Indicador", "Valor"), pares, (70, 50), ("LEFT", "RIGHT"))


def _informe_pedidos(doc, datos):
    t = datos["totales"]
    doc.seccion("Resumen del periodo")
    doc.indicadores([
        ("Pedidos registrados", t["total_pedidos"]),
        ("Pedidos válidos (no cancelados)", t["pedidos_validos"]),
        ("Pedidos cancelados", t["pedidos_cancelados"]),
        ("Pedidos entregados", t["pedidos_entregados"]),
        ("Ventas (pedidos válidos)", pesos(t["ventas_total"])),
        ("Ticket promedio", pesos(t["ticket_promedio"])),
        ("Unidades vendidas", t["unidades_vendidas"]),
        ("Clientes distintos", t["clientes_distintos"]),
    ])
    doc.seccion("Pedidos por estado")
    doc.tabla(("Estado", "Cantidad", "Total"),
              [(NOMBRES_ESTADO.get(e["estado"], e["estado"]), e["cantidad"], pesos(e["total"]))
               for e in datos["por_estado"]],
              (70, 40, 50), ("LEFT", "RIGHT", "RIGHT"))
    doc.seccion("Detalle de pedidos")
    if datos["total_listado"] > len(datos["pedidos"]):
        doc.nota(f"Se muestran los primeros {len(datos['pedidos'])} de {datos['total_listado']} pedidos.")
    doc.tabla(("N.º", "Fecha", "Cliente", "Municipio", "Estado", "Unid.", "Total"),
              [(p["id_pedido"], _fecha_local(p["fecha"]),
                f"{p['cliente']['nombre']} {p['cliente']['apellido']}", p["municipio_entrega"],
                NOMBRES_ESTADO.get(p["estado"], p["estado"]), p["cantidad_unidades"], pesos(p["total"]))
               for p in datos["pedidos"]],
              (12, 28, 42, 30, 26, 12, 30), ("RIGHT", "LEFT", "LEFT", "LEFT", "LEFT", "RIGHT", "RIGHT"))


def _informe_ventas(doc, datos):
    t = datos["totales"]
    doc.seccion("Resumen del periodo")
    doc.indicadores([
        ("Ventas (pedidos válidos)", pesos(t["ventas_total"])),
        ("Pedidos válidos", t["pedidos_validos"]),
        ("Ticket promedio", pesos(t["ticket_promedio"])),
        ("Unidades vendidas", t["unidades_vendidas"]),
    ])
    doc.seccion("Productos más vendidos")
    doc.tabla(("Producto", "Referencia", "Categoría", "Unidades", "Ingresos"),
              [(p["nombre"], p["referencia"], p["categoria"], p["unidades"], pesos(p["ingresos"]))
               for p in datos["productos"]],
              (60, 32, 32, 22, 34), ("LEFT", "LEFT", "LEFT", "RIGHT", "RIGHT"))
    doc.seccion("Ventas por categoría")
    doc.tabla(("Categoría", "Unidades", "Ingresos"),
              [(c["categoria"], c["unidades"], pesos(c["ingresos"])) for c in datos["categorias"]],
              (80, 30, 50), ("LEFT", "RIGHT", "RIGHT"))
    doc.seccion("Ventas por día")
    dias_con_ventas = [d for d in datos["serie"] if d["pedidos"]]
    doc.tabla(("Fecha", "Pedidos", "Ingresos"),
              [(d["periodo"], d["pedidos"], pesos(d["ingresos"])) for d in dias_con_ventas],
              (50, 30, 50), ("LEFT", "RIGHT", "RIGHT"), vacio="No hubo ventas en el periodo.")


def _informe_inventario(doc, datos):
    doc.nota("Existencias actuales al momento de generar el informe (variantes activas de productos activos).")
    doc.seccion("Existencias por categoría")
    doc.tabla(("Categoría", "Productos", "Variantes", "Unidades", "Bajo stock", "Valor"),
              [(c["categoria"], c["productos"], c["variantes"], c["unidades"], c["variantes_bajo_stock"],
                pesos(c["valor_inventario"])) for c in datos["por_categoria"]],
              (45, 22, 22, 22, 24, 45), ("LEFT", "RIGHT", "RIGHT", "RIGHT", "RIGHT", "RIGHT"),
              vacio="No hay categorías registradas.")
    doc.seccion(f"Variantes con stock bajo ({datos['total_bajo_stock']})")
    doc.tabla(("Producto", "SKU", "Talla/Color", "Stock", "Mínimo", "Faltante"),
              [(v["nombre"], v["sku"], " / ".join(x for x in (v["talla"], v["color"]) if x) or "-",
                v["stock"], v["stock_minimo"], v["faltante"]) for v in datos["bajo_stock"]],
              (58, 40, 30, 18, 18, 18), ("LEFT", "LEFT", "LEFT", "RIGHT", "RIGHT", "RIGHT"),
              vacio="Ninguna variante está por debajo de su stock mínimo.")
    doc.seccion("Movimientos de inventario del periodo")
    doc.tabla(("Tipo", "Movimientos", "Unidades"),
              [(m["tipo"].capitalize(), m["movimientos"], m["unidades"]) for m in datos["movimientos_por_tipo"]],
              (60, 40, 40), ("LEFT", "RIGHT", "RIGHT"))


_GENERADORES = {"pedidos": _informe_pedidos, "ventas": _informe_ventas, "inventario": _informe_inventario}


def generar_pdf(tipo, datos):
    """Bytes del PDF del informe `tipo` con los datos de reporte_service.datos_informe."""
    rango = datos["rango"]
    doc = _Documento(TITULOS[tipo], f"Periodo: {rango['desde']} a {rango['hasta']}")
    _GENERADORES[tipo](doc, datos)
    return bytes(doc.output())


def nombre_archivo(tipo, desde, hasta):
    return f"fullbikers-{tipo}-{desde.isoformat()}-a-{hasta.isoformat()}.pdf"
