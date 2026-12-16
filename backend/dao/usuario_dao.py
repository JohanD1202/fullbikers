# Consultas SQL de la tabla usuario.
#
# Reglas de la capa DAO (ver config/database.py): reciben la conexión como
# primer argumento, solo SQL parametrizado, sin commit ni rollback.
# El correo se recibe ya normalizado (minúsculas, sin espacios extremos):
# así lo exige el CHECK ck_usuario_correo_normalizado.
from dao.producto_dao import escapar_patron_like
from models.usuario import Usuario

_COLUMNAS = "id_usuario, nombre, apellido, correo, contrasena_hash, telefono, rol, activo, fecha_registro"


class UsuarioDAO:
    @staticmethod
    def obtener_por_correo(conn, correo):
        """Usuario (activo o no) con ese correo, incluido el hash; o None."""
        with conn.cursor() as cur:
            cur.execute(f"SELECT {_COLUMNAS} FROM usuario WHERE correo = %s;", (correo,))
            fila = cur.fetchone()
        return Usuario.desde_fila(fila) if fila else None

    @staticmethod
    def obtener_por_id(conn, id_usuario):
        with conn.cursor() as cur:
            cur.execute(f"SELECT {_COLUMNAS} FROM usuario WHERE id_usuario = %s;", (id_usuario,))
            fila = cur.fetchone()
        return Usuario.desde_fila(fila) if fila else None

    @staticmethod
    def existe_correo_de_otro(conn, correo, id_usuario):
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM usuario WHERE correo = %s AND id_usuario <> %s;", (correo, id_usuario))
            return cur.fetchone() is not None

    @staticmethod
    def actualizar_datos_personales(conn, id_usuario, cambios, solo_activo=True):
        """Actualiza nombre, apellido, correo y/o teléfono (RF-10) y devuelve el usuario.

        `cambios` solo puede contener esas cuatro columnas (lista blanca: los
        nombres de columna nunca provienen del cliente). solo_activo=False lo
        usa el administrador para corregir datos de una cuenta desactivada.
        """
        columnas = [c for c in ("nombre", "apellido", "correo", "telefono") if c in cambios]
        if not columnas:
            return UsuarioDAO.obtener_por_id(conn, id_usuario)
        asignaciones = ", ".join(f"{c} = %s" for c in columnas)
        filtro = " AND activo" if solo_activo else ""
        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE usuario SET {asignaciones} WHERE id_usuario = %s{filtro} RETURNING {_COLUMNAS};",
                (*[cambios[c] for c in columnas], id_usuario),
            )
            fila = cur.fetchone()
        return Usuario.desde_fila(fila) if fila else None

    @staticmethod
    def crear(conn, nombre, apellido, correo, contrasena_hash, telefono, rol):
        """Inserta un usuario activo y lo devuelve. id_usuario lo genera PostgreSQL."""
        with conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO usuario (nombre, apellido, correo, contrasena_hash, telefono, rol)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING {_COLUMNAS};
                """,
                (nombre, apellido, correo, contrasena_hash, telefono, rol),
            )
            fila = cur.fetchone()
        return Usuario.desde_fila(fila)

    # ------------------------------------------------------------------
    # Administración de usuarios (solo administrador)
    # ------------------------------------------------------------------
    @staticmethod
    def _filtros(rol, activo, busqueda):
        condiciones, params = ["TRUE"], []
        if rol:
            condiciones.append("rol = %s")
            params.append(rol)
        if activo is not None:
            condiciones.append("activo = %s")
            params.append(activo)
        if busqueda:
            termino = f"%{escapar_patron_like(busqueda)}%"
            condiciones.append("(correo ILIKE %s ESCAPE '\\' OR (nombre || ' ' || apellido) ILIKE %s ESCAPE '\\')")
            params.extend([termino, termino])
        return " AND ".join(condiciones), params

    @staticmethod
    def contar(conn, rol=None, activo=None, busqueda=None):
        condiciones, params = UsuarioDAO._filtros(rol, activo, busqueda)
        with conn.cursor() as cur:
            cur.execute(f"SELECT count(*) AS total FROM usuario WHERE {condiciones};", params)
            return cur.fetchone()["total"]

    @staticmethod
    def listar(conn, rol=None, activo=None, busqueda=None, limite=50, desplazamiento=0):
        condiciones, params = UsuarioDAO._filtros(rol, activo, busqueda)
        with conn.cursor() as cur:
            cur.execute(f"SELECT {_COLUMNAS} FROM usuario WHERE {condiciones} "
                        "ORDER BY id_usuario DESC LIMIT %s OFFSET %s;", [*params, limite, desplazamiento])
            return [Usuario.desde_fila(f) for f in cur.fetchall()]

    @staticmethod
    def bloquear_administradores_activos(conn):
        """Bloquea las filas de los administradores activos y devuelve sus ids.

        Serializa los cambios que podrían dejar el sistema sin administradores
        (dos administradores desactivándose mutuamente a la vez).
        """
        with conn.cursor() as cur:
            cur.execute("SELECT id_usuario FROM usuario WHERE rol = 'administrador' AND activo "
                        "ORDER BY id_usuario FOR NO KEY UPDATE;")
            return [f["id_usuario"] for f in cur.fetchall()]

    @staticmethod
    def actualizar_rol_y_estado(conn, id_usuario, cambios):
        """Cambia rol y/o activo. Lista blanca: solo esas dos columnas."""
        columnas = [c for c in ("rol", "activo") if c in cambios]
        if not columnas:
            return UsuarioDAO.obtener_por_id(conn, id_usuario)
        asignaciones = ", ".join(f"{c} = %s" for c in columnas)
        with conn.cursor() as cur:
            cur.execute(f"UPDATE usuario SET {asignaciones} WHERE id_usuario = %s RETURNING {_COLUMNAS};",
                        (*[cambios[c] for c in columnas], id_usuario))
            fila = cur.fetchone()
        return Usuario.desde_fila(fila) if fila else None
