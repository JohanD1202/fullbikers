# Consultas SQL de administración de categorías (RF-25).
#
# Reglas DAO: conexión como primer argumento, SQL parametrizado, sin commit ni
# rollback. "Eliminar" una categoría = activo = false (nunca DELETE): sus
# productos dejan de mostrarse en el catálogo sin modificarse.

_COLUMNAS = "c.id_categoria, c.nombre, c.descripcion, c.activo, c.fecha_creacion"
# Columnas que el administrador puede escribir (lista blanca del UPDATE dinámico).
COLUMNAS_EDITABLES = ("nombre", "descripcion", "activo")


def _categoria(fila):
    return {
        "id_categoria": fila["id_categoria"],
        "nombre": fila["nombre"],
        "descripcion": fila["descripcion"],
        "activo": fila["activo"],
        "fecha_creacion": fila["fecha_creacion"].isoformat(),
        "cantidad_productos": fila.get("cantidad_productos", 0),
        "cantidad_productos_activos": fila.get("cantidad_productos_activos", 0),
    }


_SELECT = f"""
    SELECT {_COLUMNAS},
           (SELECT count(*) FROM producto p WHERE p.id_categoria = c.id_categoria) AS cantidad_productos,
           (SELECT count(*) FROM producto p WHERE p.id_categoria = c.id_categoria AND p.activo)
               AS cantidad_productos_activos
    FROM categoria c
"""


class CategoriaDAO:
    @staticmethod
    def listar(conn, incluir_inactivas=True):
        sql = _SELECT + ("" if incluir_inactivas else " WHERE c.activo") + " ORDER BY c.nombre;"
        with conn.cursor() as cur:
            cur.execute(sql)
            return [_categoria(f) for f in cur.fetchall()]

    @staticmethod
    def obtener(conn, id_categoria):
        with conn.cursor() as cur:
            cur.execute(_SELECT + " WHERE c.id_categoria = %s;", (id_categoria,))
            fila = cur.fetchone()
        return _categoria(fila) if fila else None

    @staticmethod
    def existe_nombre(conn, nombre, excluir_id=None):
        """Unicidad sin distinguir mayúsculas (índice uq_categoria_nombre_ci)."""
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM categoria WHERE lower(nombre) = lower(%s) AND id_categoria <> %s;",
                        (nombre, excluir_id or 0))
            return cur.fetchone() is not None

    @staticmethod
    def crear(conn, nombre, descripcion, activo=True):
        with conn.cursor() as cur:
            cur.execute("INSERT INTO categoria (nombre, descripcion, activo) VALUES (%s, %s, %s) "
                        "RETURNING id_categoria;", (nombre, descripcion, activo))
            return cur.fetchone()["id_categoria"]

    @staticmethod
    def actualizar(conn, id_categoria, cambios):
        columnas = [c for c in COLUMNAS_EDITABLES if c in cambios]
        if not columnas:
            return True
        asignaciones = ", ".join(f"{c} = %s" for c in columnas)
        with conn.cursor() as cur:
            cur.execute(f"UPDATE categoria SET {asignaciones} WHERE id_categoria = %s RETURNING id_categoria;",
                        (*[cambios[c] for c in columnas], id_categoria))
            return cur.fetchone() is not None
