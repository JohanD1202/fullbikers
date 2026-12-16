// Administración de usuarios (API.md §15): listar con filtros, crear empleados
// (o cualquier rol), editar datos personales, cambiar rol, desactivar y reactivar. Nunca se muestran
// contraseñas ni hashes (la API no los envía). Sobre la propia cuenta no hay
// acciones: la API respondería 409 operacion_sobre_si_mismo.
import { useState } from "react";
import { Link } from "react-router";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ServerCrash, UserPlus, Users } from "lucide-react";

import { adminUsuariosApi } from "../../api/endpoints";
import { refrescarNegocio } from "../../api/refresco";
import { useAuth } from "../../auth/AuthContext";
import Boton from "../../components/ui/Boton";
import Campo from "../../components/ui/Campo";
import Confirmacion from "../../components/ui/Confirmacion";
import EstadoVacio from "../../components/ui/EstadoVacio";
import Insignia from "../../components/ui/Insignia";
import Modal from "../../components/ui/Modal";
import PantallaCarga from "../../components/ui/PantallaCarga";
import Seleccion from "../../components/ui/Seleccion";
import { useAvisos } from "../../components/ui/Avisos";
import Paginacion from "../../features/catalogo/Paginacion";
import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import useFiltrosUrl, { useBusquedaDiferida } from "../../features/panel/useFiltrosUrl";
import useFormulario from "../../hooks/useFormulario";
import { formatoFechaCorta, plural } from "../../utils/format";
import { ADMINISTRADOR, EMPLEADO, NOMBRE_ROL, ROLES } from "../../utils/roles";
import { contrasena, validarPersona } from "../../utils/validacion";
import s from "../../features/panel/Panel.module.css";

const POR_PAGINA = 15;
const TONO_ROL = { cliente: "neutro", empleado: "info", administrador: "aviso" };
const OPCIONES_ROL = ROLES.map((r) => ({ valor: r, texto: NOMBRE_ROL[r] }));

export default function UsuariosPage() {
  const { usuario: yo } = useAuth();
  const { leer, actualizar, pagina, limpiar, hayFiltros } = useFiltrosUrl();
  const rol = ROLES.includes(leer("rol")) ? leer("rol") : "";
  const activo = ["true", "false"].includes(leer("activo")) ? leer("activo") : "";
  const busqueda = leer("busqueda").slice(0, 100);
  const [texto, setTexto] = useBusquedaDiferida(busqueda, (v) => actualizar({ busqueda: v }));
  const [creando, setCreando] = useState(false);
  const [editando, setEditando] = useState(null);
  const [accion, setAccion] = useState(null); // {usuario, cambios}
  const clienteQuery = useQueryClient();
  const { avisar } = useAvisos();

  const { data, isPending, isError, error, refetch, isPlaceholderData } = useQuery({
    queryKey: ["admin-usuarios", { rol, activo, busqueda, pagina }],
    queryFn: ({ signal }) => adminUsuariosApi.listar({ rol, activo, busqueda, pagina, por_pagina: POR_PAGINA }, signal),
    placeholderData: keepPreviousData,
  });

  const actualizacion = useMutation({
    mutationFn: ({ usuario, cambios }) => adminUsuariosApi.actualizar(usuario.id_usuario, cambios),
    onSuccess: ({ usuario }, { cambios }) => {
      refrescarNegocio(clienteQuery);
      setAccion(null);
      avisar(
        "rol" in cambios
          ? `${usuario.nombre} ${usuario.apellido} ahora es ${NOMBRE_ROL[usuario.rol].toLowerCase()}.`
          : `Cuenta de ${usuario.nombre} ${usuario.apellido} ${usuario.activo ? "reactivada" : "desactivada"}.`
      );
    },
    onError: (e) => {
      setAccion(null);
      avisar(e.message, { tipo: "error" });
    },
  });

  return (
    <div className={s.pagina}>
      <EncabezadoPanel titulo="Usuarios" acciones={<Boton icono={UserPlus} onClick={() => setCreando(true)}>Crear usuario</Boton>}>
        Crea cuentas de empleados, corrige sus datos, cambia roles y desactiva accesos. Desactivar una cuenta cierra su sesión de inmediato.
      </EncabezadoPanel>

      <div className={s.filtros} role="search" aria-label="Filtrar usuarios">
        <Campo className={s.filtroAncho} etiqueta="Buscar por nombre o correo" type="search" maxLength={100} value={texto} onChange={(e) => setTexto(e.target.value)} />
        <Seleccion etiqueta="Rol" value={rol} onChange={(e) => actualizar({ rol: e.target.value })} opciones={[{ valor: "", texto: "Todos" }, ...OPCIONES_ROL]} />
        <Seleccion
          etiqueta="Estado"
          value={activo}
          onChange={(e) => actualizar({ activo: e.target.value })}
          opciones={[
            { valor: "", texto: "Todos" },
            { valor: "true", texto: "Activos" },
            { valor: "false", texto: "Inactivos" },
          ]}
        />
        {hayFiltros && (
          <Boton className={s.filtroBoton} variante="fantasma" tamano="sm" onClick={limpiar}>
            Quitar filtros
          </Boton>
        )}
      </div>

      {isError ? (
        <EstadoVacio icono={ServerCrash} tono="error" titulo="No pudimos cargar los usuarios" accion={<Boton onClick={() => refetch()}>Reintentar</Boton>}>
          {error.message}
        </EstadoVacio>
      ) : isPending ? (
        <PantallaCarga mensaje="Cargando usuarios…" />
      ) : data.usuarios.length === 0 ? (
        <EstadoVacio icono={Users} titulo="Ningún usuario coincide con los filtros" />
      ) : (
        <>
          <p className={s.resumen} aria-live="polite">
            {plural(data.total_resultados, "usuario")}
          </p>
          <div className={s.tablaMarco} style={{ opacity: isPlaceholderData ? 0.6 : 1 }}>
            <table className={`${s.tabla} ${s.tablaResponsiva}`}>
              <caption className="visually-hidden">Usuarios</caption>
              <thead>
                <tr>
                  <th scope="col">Usuario</th>
                  <th scope="col">Teléfono</th>
                  <th scope="col">Registro</th>
                  <th scope="col">Rol</th>
                  <th scope="col">Estado</th>
                  <th scope="col"><span className="visually-hidden">Acciones</span></th>
                </tr>
              </thead>
              <tbody>
                {data.usuarios.map((u) => {
                  const soyYo = u.id_usuario === yo?.id_usuario;
                  return (
                    <tr key={u.id_usuario} className={u.activo ? "" : s.filaInactiva}>
                      <td data-etiqueta="Usuario">
                        <span className={s.celdaPrincipal}>
                          <strong>
                            {u.nombre} {u.apellido} {soyYo && <Insignia>Tú</Insignia>}
                          </strong>
                          <span>{u.correo}</span>
                        </span>
                      </td>
                      <td data-etiqueta="Teléfono">{u.telefono || "—"}</td>
                      <td data-etiqueta="Registro">{formatoFechaCorta(u.fecha_registro)}</td>
                      <td data-etiqueta="Rol">
                        {soyYo ? (
                          <Insignia tono={TONO_ROL[u.rol]}>{NOMBRE_ROL[u.rol]}</Insignia>
                        ) : (
                          <label style={{ display: "inline-flex" }}>
                            <span className="visually-hidden">Rol de {u.nombre} {u.apellido}</span>
                            <select
                              className={s.selectorFila}
                              value={u.rol}
                              disabled={actualizacion.isPending}
                              onChange={(e) => setAccion({ usuario: u, cambios: { rol: e.target.value } })}
                            >
                              {OPCIONES_ROL.map((o) => (
                                <option key={o.valor} value={o.valor}>
                                  {o.texto}
                                </option>
                              ))}
                            </select>
                          </label>
                        )}
                      </td>
                      <td data-etiqueta="Estado">{u.activo ? <Insignia tono="exito">Activo</Insignia> : <Insignia>Inactivo</Insignia>}</td>
                      <td data-etiqueta="">
                        <div className={s.accionesFila}>
                          {soyYo ? (
                            <Link className={s.enlace} to="/cuenta">
                              Tu cuenta
                            </Link>
                          ) : (
                            <>
                              <Link className={s.enlace} to={`/panel/direcciones?id_usuario=${u.id_usuario}`} aria-label={`Direcciones de ${u.nombre} ${u.apellido}`}>
                                Direcciones
                              </Link>
                              <Boton tamano="sm" variante="secundario" onClick={() => setEditando(u)} aria-label={`Editar a ${u.nombre} ${u.apellido}`}>
                                Editar
                              </Boton>
                              <Boton
                                tamano="sm"
                                variante="secundario"
                                disabled={actualizacion.isPending}
                                onClick={() => setAccion({ usuario: u, cambios: { activo: !u.activo } })}
                                aria-label={`${u.activo ? "Desactivar" : "Reactivar"} a ${u.nombre} ${u.apellido}`}
                              >
                                {u.activo ? "Desactivar" : "Reactivar"}
                              </Boton>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <Paginacion pagina={pagina} totalPaginas={data.total_paginas} alCambiar={(n) => actualizar({ pagina: n > 1 ? n : null })} />
        </>
      )}

      {editando && <EditarUsuarioModal usuario={editando} alCerrar={() => setEditando(null)} />}
      {creando && <CrearUsuarioModal alCerrar={() => setCreando(false)} />}

      <Confirmacion
        abierto={accion !== null}
        titulo={tituloAccion(accion)}
        textoConfirmar={accion && "activo" in accion.cambios ? (accion.cambios.activo ? "Reactivar" : "Desactivar") : "Cambiar rol"}
        variante={accion?.cambios.activo === false || accion?.cambios.rol === ADMINISTRADOR ? "peligro" : "primario"}
        cargando={actualizacion.isPending}
        alCerrar={() => setAccion(null)}
        alConfirmar={() => actualizacion.mutate(accion)}
      >
        {accion && "rol" in accion.cambios && (
          <p>
            Pasará de <strong>{NOMBRE_ROL[accion.usuario.rol]}</strong> a <strong>{NOMBRE_ROL[accion.cambios.rol]}</strong>.
            {accion.cambios.rol === ADMINISTRADOR && " Tendrá acceso total: catálogo, usuarios, pedidos, inventario y reportes."}
            {accion.cambios.rol === EMPLEADO && " Podrá gestionar pedidos e inventario (entradas, salidas y ajustes)."}
          </p>
        )}
        {accion?.cambios.activo === false && (
          <p>No podrá iniciar sesión y su sesión actual se cerrará. Su carrito abierto se abandonará. Sus pedidos e historial se conservan.</p>
        )}
        {accion?.cambios.activo === true && <p>Podrá volver a iniciar sesión con su contraseña actual.</p>}
      </Confirmacion>
    </div>
  );
}

function tituloAccion(accion) {
  if (!accion) return "";
  const nombre = `${accion.usuario.nombre} ${accion.usuario.apellido}`;
  if ("rol" in accion.cambios) return `¿Cambiar el rol de ${nombre}?`;
  return accion.cambios.activo ? `¿Reactivar la cuenta de ${nombre}?` : `¿Desactivar la cuenta de ${nombre}?`;
}

function validarNuevo(v) {
  return { ...validarPersona(v), contrasena: contrasena(v.contrasena), rol: ROLES.includes(v.rol) ? null : "Seleccione un rol." };
}

function CrearUsuarioModal({ alCerrar }) {
  const form = useFormulario({ nombre: "", apellido: "", correo: "", telefono: "", contrasena: "", rol: EMPLEADO }, validarNuevo);
  const clienteQuery = useQueryClient();
  const { avisar } = useAvisos();

  const crear = useMutation({
    mutationFn: () => {
      const v = form.valores;
      return adminUsuariosApi.crear({
        nombre: v.nombre.trim(),
        apellido: v.apellido.trim(),
        correo: v.correo.trim().toLowerCase(),
        telefono: v.telefono.trim() || null,
        contrasena: v.contrasena,
        rol: v.rol,
      });
    },
    onSuccess: ({ usuario }) => {
      refrescarNegocio(clienteQuery);
      avisar(`Cuenta de ${usuario.nombre} ${usuario.apellido} creada como ${NOMBRE_ROL[usuario.rol].toLowerCase()}.`);
      alCerrar();
    },
    onError: (e) => form.aplicarErrorApi(e),
  });

  const enviar = (e) => {
    e.preventDefault();
    form.setErrorGeneral(null);
    if (crear.isPending || !form.validarTodo()) return;
    crear.mutate();
  };
  const cerrar = () => !crear.isPending && alCerrar();

  return (
    <Modal abierto alCerrar={cerrar} titulo="Crear usuario">
      <form className={s.formulario} onSubmit={enviar} noValidate autoComplete="off">
        {form.errorGeneral && (
          <div className={s.alerta} role="alert">
            <AlertTriangle size={18} aria-hidden /> {form.errorGeneral}
          </div>
        )}
        <div className={s.dos}>
          <Campo etiqueta="Nombre" required maxLength={80} {...form.campo("nombre")} />
          <Campo etiqueta="Apellido" required maxLength={80} {...form.campo("apellido")} />
        </div>
        <Campo etiqueta="Correo electrónico" type="email" required maxLength={254} autoComplete="off" {...form.campo("correo")} />
        <Campo etiqueta="Teléfono" type="tel" maxLength={20} {...form.campo("telefono")} />
        <Campo
          etiqueta="Contraseña inicial"
          type="password"
          required
          autoComplete="new-password"
          ayuda="8 a 128 caracteres, con al menos una letra y un número. Compártela por un canal seguro."
          {...form.campo("contrasena")}
        />
        <Seleccion etiqueta="Rol" required value={form.valores.rol} onChange={(e) => form.cambiar("rol", e.target.value)} opciones={OPCIONES_ROL} error={form.errores.rol} />
        <div className={s.botones}>
          <Boton variante="fantasma" type="button" onClick={cerrar} disabled={crear.isPending}>
            Cancelar
          </Boton>
          <Boton type="submit" cargando={crear.isPending}>
            Crear usuario
          </Boton>
        </div>
      </form>
    </Modal>
  );
}

const CAMPOS = ["nombre", "apellido", "correo", "telefono"];

/** Datos personales de otra cuenta. La contraseña no se consulta ni se cambia aquí. */
function EditarUsuarioModal({ usuario, alCerrar }) {
  const form = useFormulario(Object.fromEntries(CAMPOS.map((c) => [c, usuario[c] ?? ""])), validarPersona);
  const clienteQuery = useQueryClient();
  const { avisar } = useAvisos();

  const guardar = useMutation({
    mutationFn: (cambios) => adminUsuariosApi.actualizar(usuario.id_usuario, cambios),
    onSuccess: ({ usuario: guardado }) => {
      refrescarNegocio(clienteQuery);
      avisar(`Datos de ${guardado.nombre} ${guardado.apellido} actualizados.`);
      alCerrar();
    },
    onError: (e) => form.aplicarErrorApi(e),
  });

  const enviar = (e) => {
    e.preventDefault();
    form.setErrorGeneral(null);
    if (guardar.isPending || !form.validarTodo()) return;
    // PATCH parcial: solo lo que cambió.
    const cambios = {};
    for (const c of CAMPOS) {
      const valor = c === "correo" ? form.valores[c].trim().toLowerCase() : form.valores[c].trim();
      if (valor !== (usuario[c] ?? "")) cambios[c] = valor || null;
    }
    if (Object.keys(cambios).length) guardar.mutate(cambios);
    else alCerrar();
  };
  const cerrar = () => !guardar.isPending && alCerrar();

  return (
    <Modal abierto alCerrar={cerrar} titulo="Editar usuario">
      <form className={s.formulario} onSubmit={enviar} noValidate autoComplete="off">
        {form.errorGeneral && (
          <div className={s.alerta} role="alert">
            <AlertTriangle size={18} aria-hidden /> {form.errorGeneral}
          </div>
        )}
        <div className={s.dos}>
          <Campo etiqueta="Nombre" required maxLength={80} {...form.campo("nombre")} />
          <Campo etiqueta="Apellido" required maxLength={80} {...form.campo("apellido")} />
        </div>
        <Campo etiqueta="Correo electrónico" type="email" required maxLength={254} autoComplete="off" ayuda="Es el correo con el que inicia sesión." {...form.campo("correo")} />
        <Campo etiqueta="Teléfono" type="tel" maxLength={20} {...form.campo("telefono")} />
        <div className={s.botones}>
          <Boton variante="fantasma" type="button" onClick={cerrar} disabled={guardar.isPending}>
            Cancelar
          </Boton>
          <Boton type="submit" cargando={guardar.isPending}>
            Guardar cambios
          </Boton>
        </div>
      </form>
    </Modal>
  );
}
