// RF-25: crear, editar, desactivar y reactivar categorías (API.md §11.1).
// Desactivar oculta sus productos del catálogo sin modificarlos.
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, FolderTree, Plus, ServerCrash } from "lucide-react";

import { adminCatalogoApi } from "../../api/endpoints";
import Boton from "../../components/ui/Boton";
import Campo from "../../components/ui/Campo";
import Confirmacion from "../../components/ui/Confirmacion";
import EstadoVacio from "../../components/ui/EstadoVacio";
import Insignia from "../../components/ui/Insignia";
import Interruptor from "../../components/ui/Interruptor";
import Modal from "../../components/ui/Modal";
import PantallaCarga from "../../components/ui/PantallaCarga";
import { useAvisos } from "../../components/ui/Avisos";
import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import useFormulario from "../../hooks/useFormulario";
import { formatoFechaCorta, plural } from "../../utils/format";
import { textoObligatorio, textoOpcional } from "../../utils/validacion";
import s from "../../features/panel/Panel.module.css";

const validar = (v) => ({
  nombre: textoObligatorio(v.nombre, "El nombre", 60),
  descripcion: textoOpcional(v.descripcion, "La descripción", 1000),
});

export default function CategoriasPage() {
  const [incluirInactivas, setIncluirInactivas] = useState(true);
  const [editando, setEditando] = useState(null); // {} = nueva
  const [cambiandoEstado, setCambiandoEstado] = useState(null);
  const clienteQuery = useQueryClient();
  const { avisar } = useAvisos();

  const { data, isPending, isError, error, refetch } = useQuery({
    queryKey: ["admin-categorias", incluirInactivas],
    queryFn: () => adminCatalogoApi.categorias({ incluir_inactivas: incluirInactivas }),
  });

  const estado = useMutation({
    mutationFn: ({ id_categoria, activo }) => adminCatalogoApi.actualizarCategoria(id_categoria, { activo }),
    onSuccess: ({ categoria }) => {
      refrescar(clienteQuery);
      setCambiandoEstado(null);
      avisar(`Categoría «${categoria.nombre}» ${categoria.activo ? "activada" : "desactivada"}.`);
    },
    onError: (e) => {
      setCambiandoEstado(null);
      avisar(e.message, { tipo: "error" });
    },
  });

  return (
    <div className={s.pagina}>
      <EncabezadoPanel
        titulo="Categorías"
        acciones={
          <Boton icono={Plus} onClick={() => setEditando({})}>
            Nueva categoría
          </Boton>
        }
      >
        Organizan el catálogo. Desactivar una categoría oculta sus productos sin borrarlos; al reactivarla vuelven a aparecer.
      </EncabezadoPanel>

      <div className={s.filtros}>
        <div className={s.filtroBoton}>
          <Interruptor etiqueta="Mostrar inactivas" marcado={incluirInactivas} alCambiar={setIncluirInactivas} />
        </div>
      </div>

      {isError ? (
        <EstadoVacio icono={ServerCrash} tono="error" titulo="No pudimos cargar las categorías" accion={<Boton onClick={() => refetch()}>Reintentar</Boton>}>
          {error.message}
        </EstadoVacio>
      ) : isPending ? (
        <PantallaCarga mensaje="Cargando categorías…" />
      ) : data.categorias.length === 0 ? (
        <EstadoVacio icono={FolderTree} titulo="Aún no hay categorías" accion={<Boton onClick={() => setEditando({})}>Crear la primera</Boton>} />
      ) : (
        <div className={s.tablaMarco}>
          <table className={`${s.tabla} ${s.tablaResponsiva}`}>
            <caption className="visually-hidden">Categorías</caption>
            <thead>
              <tr>
                <th scope="col">Nombre</th>
                <th scope="col" className={s.num}>Productos</th>
                <th scope="col">Creada</th>
                <th scope="col">Estado</th>
                <th scope="col"><span className="visually-hidden">Acciones</span></th>
              </tr>
            </thead>
            <tbody>
              {data.categorias.map((c) => (
                <tr key={c.id_categoria} className={c.activo ? "" : s.filaInactiva}>
                  <td data-etiqueta="Nombre">
                    <span className={s.celdaPrincipal}>
                      <strong>{c.nombre}</strong>
                      {c.descripcion && <span>{c.descripcion}</span>}
                    </span>
                  </td>
                  <td data-etiqueta="Productos" className={s.num}>
                    {c.cantidad_productos_activos} activos de {c.cantidad_productos}
                  </td>
                  <td data-etiqueta="Creada">{formatoFechaCorta(c.fecha_creacion)}</td>
                  <td data-etiqueta="Estado">{c.activo ? <Insignia tono="exito">Activa</Insignia> : <Insignia>Inactiva</Insignia>}</td>
                  <td data-etiqueta="">
                    <div className={s.accionesFila}>
                      <Boton tamano="sm" variante="fantasma" onClick={() => setEditando(c)} aria-label={`Editar ${c.nombre}`}>
                        Editar
                      </Boton>
                      <Boton
                        tamano="sm"
                        variante="secundario"
                        onClick={() => setCambiandoEstado(c)}
                        aria-label={`${c.activo ? "Desactivar" : "Activar"} ${c.nombre}`}
                      >
                        {c.activo ? "Desactivar" : "Activar"}
                      </Boton>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {editando && <FormularioCategoria categoria={editando} alCerrar={() => setEditando(null)} />}

      <Confirmacion
        abierto={cambiandoEstado !== null}
        titulo={cambiandoEstado?.activo ? `¿Desactivar «${cambiandoEstado?.nombre}»?` : `¿Activar «${cambiandoEstado?.nombre}»?`}
        textoConfirmar={cambiandoEstado?.activo ? "Desactivar" : "Activar"}
        variante={cambiandoEstado?.activo ? "peligro" : "primario"}
        cargando={estado.isPending}
        alCerrar={() => setCambiandoEstado(null)}
        alConfirmar={() => estado.mutate({ id_categoria: cambiandoEstado.id_categoria, activo: !cambiandoEstado.activo })}
      >
        {cambiandoEstado?.activo ? (
          <p>
            {cambiandoEstado.cantidad_productos_activos > 0
              ? `Sus ${plural(cambiandoEstado.cantidad_productos_activos, "producto activo", "productos activos")} dejarán de verse en el catálogo y no se podrán comprar. `
              : "No tiene productos activos. "}
            Los productos, pedidos y movimientos se conservan.
          </p>
        ) : (
          <p>Sus productos activos volverán a mostrarse en el catálogo.</p>
        )}
      </Confirmacion>
    </div>
  );
}

function refrescar(clienteQuery) {
  clienteQuery.invalidateQueries({ queryKey: ["admin-categorias"] });
  clienteQuery.invalidateQueries({ queryKey: ["admin-productos"] });
  clienteQuery.invalidateQueries({ queryKey: ["principal"] });
  clienteQuery.invalidateQueries({ queryKey: ["productos"] });
}

function FormularioCategoria({ categoria, alCerrar }) {
  const nueva = !categoria.id_categoria;
  const inicial = { nombre: categoria.nombre ?? "", descripcion: categoria.descripcion ?? "" };
  const form = useFormulario(inicial, validar);
  const clienteQuery = useQueryClient();
  const { avisar } = useAvisos();

  const guardar = useMutation({
    mutationFn: () => {
      const nombre = form.valores.nombre.trim();
      const descripcion = form.valores.descripcion.trim() || null;
      if (nueva) return adminCatalogoApi.crearCategoria({ nombre, descripcion });
      const cambios = {};
      if (nombre !== inicial.nombre) cambios.nombre = nombre;
      if ((descripcion ?? "") !== inicial.descripcion) cambios.descripcion = descripcion;
      return adminCatalogoApi.actualizarCategoria(categoria.id_categoria, cambios);
    },
    onSuccess: ({ categoria: guardada }) => {
      refrescar(clienteQuery);
      avisar(nueva ? `Categoría «${guardada.nombre}» creada.` : "Cambios guardados.");
      alCerrar();
    },
    onError: (e) => {
      if (e.codigo === "categoria_duplicada") form.setErrores({ nombre: e.message });
      else form.aplicarErrorApi(e);
    },
  });

  const hayCambios = nueva || form.valores.nombre.trim() !== inicial.nombre || form.valores.descripcion.trim() !== inicial.descripcion;
  const enviar = (e) => {
    e.preventDefault();
    form.setErrorGeneral(null);
    if (guardar.isPending || !hayCambios || !form.validarTodo()) return;
    guardar.mutate();
  };
  const cerrar = () => !guardar.isPending && alCerrar();

  return (
    <Modal abierto alCerrar={cerrar} titulo={nueva ? "Nueva categoría" : `Editar «${categoria.nombre}»`}>
      <form className={s.formulario} onSubmit={enviar} noValidate>
        {form.errorGeneral && (
          <div className={s.alerta} role="alert">
            <AlertTriangle size={18} aria-hidden /> {form.errorGeneral}
          </div>
        )}
        <Campo etiqueta="Nombre" required maxLength={60} contador={60} autoFocus {...form.campo("nombre")} />
        <Campo etiqueta="Descripción" multilinea maxLength={1000} contador={1000} {...form.campo("descripcion")} />
        <div className={s.botones}>
          <Boton variante="fantasma" type="button" onClick={cerrar} disabled={guardar.isPending}>
            Cancelar
          </Boton>
          <Boton type="submit" cargando={guardar.isPending} disabled={!hayCambios}>
            {nueva ? "Crear categoría" : "Guardar cambios"}
          </Boton>
        </div>
      </form>
    </Modal>
  );
}
