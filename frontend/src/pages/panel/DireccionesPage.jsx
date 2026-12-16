// Administración de direcciones de cualquier usuario (API.md §15.2): listar con
// filtros, crear para un usuario, editar, desactivar y reactivar. Nunca se borran
// y los pedidos conservan la dirección con la que se registraron.
import { useState } from "react";
import { Link } from "react-router";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MapPin, Plus, ServerCrash } from "lucide-react";

import { adminDireccionesApi, adminUsuariosApi } from "../../api/endpoints";
import { refrescarNegocio } from "../../api/refresco";
import Boton from "../../components/ui/Boton";
import Campo from "../../components/ui/Campo";
import Confirmacion from "../../components/ui/Confirmacion";
import EstadoVacio from "../../components/ui/EstadoVacio";
import Insignia from "../../components/ui/Insignia";
import PantallaCarga from "../../components/ui/PantallaCarga";
import Seleccion from "../../components/ui/Seleccion";
import { useAvisos } from "../../components/ui/Avisos";
import Paginacion from "../../features/catalogo/Paginacion";
import FormularioDireccion from "../../features/direcciones/FormularioDireccion";
import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import useFiltrosUrl, { enteroPositivo, useBusquedaDiferida } from "../../features/panel/useFiltrosUrl";
import { plural } from "../../utils/format";
import s from "../../features/panel/Panel.module.css";

const POR_PAGINA = 15;

export default function DireccionesPage() {
  const { leer, actualizar, pagina, limpiar, hayFiltros } = useFiltrosUrl();
  const id_usuario = enteroPositivo(leer("id_usuario"));
  const activo = ["true", "false"].includes(leer("activo")) ? leer("activo") : "";
  const busqueda = leer("busqueda").slice(0, 100);
  const [texto, setTexto] = useBusquedaDiferida(busqueda, (v) => actualizar({ busqueda: v }));
  const [formulario, setFormulario] = useState(null); // {direccion|null}
  const [porCambiar, setPorCambiar] = useState(null);
  const clienteQuery = useQueryClient();
  const { avisar } = useAvisos();

  const { data, isPending, isError, error, refetch, isPlaceholderData } = useQuery({
    queryKey: ["admin-direcciones", { id_usuario, activo, busqueda, pagina }],
    queryFn: ({ signal }) => adminDireccionesApi.listar({ id_usuario, activo, busqueda, pagina, por_pagina: POR_PAGINA }, signal),
    placeholderData: keepPreviousData,
  });
  const { data: titular } = useQuery({
    queryKey: ["admin-usuarios", "detalle", id_usuario],
    queryFn: async () => (await adminUsuariosApi.obtener(id_usuario)).usuario,
    enabled: id_usuario !== null,
  });

  const onSuccess = () => {
    refrescarNegocio(clienteQuery);
    clienteQuery.invalidateQueries({ queryKey: ["direcciones"] }); // pueden ser las propias
  };
  const crear = useMutation({ mutationFn: (datos) => adminDireccionesApi.crear(id_usuario, datos), onSuccess });
  const editar = useMutation({ mutationFn: ({ id, cambios }) => adminDireccionesApi.actualizar(id, cambios), onSuccess });
  const estado = useMutation({
    mutationFn: (d) => adminDireccionesApi.actualizar(d.id_direccion, { activo: !d.activo }),
    onSuccess: ({ direccion }) => {
      onSuccess();
      setPorCambiar(null);
      avisar(`Dirección ${direccion.activo ? "reactivada" : "desactivada"}.`);
    },
    onError: (e) => {
      setPorCambiar(null);
      avisar(e.message, { tipo: "error" });
    },
  });

  return (
    <div className={s.pagina}>
      <EncabezadoPanel
        titulo="Direcciones"
        acciones={
          id_usuario !== null ? (
            <Boton icono={Plus} onClick={() => setFormulario({ direccion: null })}>
              Nueva dirección
            </Boton>
          ) : (
            <Boton variante="secundario" to="/panel/usuarios">
              Elegir un usuario
            </Boton>
          )
        }
      >
        {id_usuario !== null
          ? `Direcciones de entrega de ${titular ? `${titular.nombre} ${titular.apellido} (${titular.correo})` : `usuario #${id_usuario}`}.`
          : "Direcciones de entrega de todos los usuarios. Para agregar una, elige primero su usuario."}
      </EncabezadoPanel>

      <div className={s.filtros} role="search" aria-label="Filtrar direcciones">
        <Campo className={s.filtroAncho} etiqueta="Buscar por dirección, municipio o usuario" type="search" maxLength={100} value={texto} onChange={(e) => setTexto(e.target.value)} />
        <Seleccion
          etiqueta="Estado"
          value={activo}
          onChange={(e) => actualizar({ activo: e.target.value })}
          opciones={[
            { valor: "", texto: "Todas" },
            { valor: "true", texto: "Activas" },
            { valor: "false", texto: "Inactivas" },
          ]}
        />
        {hayFiltros && (
          <Boton className={s.filtroBoton} variante="fantasma" tamano="sm" onClick={limpiar}>
            Quitar filtros
          </Boton>
        )}
      </div>

      {isError ? (
        <EstadoVacio icono={ServerCrash} tono="error" titulo="No pudimos cargar las direcciones" accion={<Boton onClick={() => refetch()}>Reintentar</Boton>}>
          {error.message}
        </EstadoVacio>
      ) : isPending ? (
        <PantallaCarga mensaje="Cargando direcciones…" />
      ) : data.direcciones.length === 0 ? (
        <EstadoVacio icono={MapPin} titulo={hayFiltros ? "Ninguna dirección coincide con los filtros" : "Aún no hay direcciones"} />
      ) : (
        <>
          <p className={s.resumen} aria-live="polite">
            {plural(data.total_resultados, "dirección", "direcciones")}
          </p>
          <div className={s.tablaMarco} style={{ opacity: isPlaceholderData ? 0.6 : 1 }}>
            <table className={`${s.tabla} ${s.tablaResponsiva}`}>
              <caption className="visually-hidden">Direcciones</caption>
              <thead>
                <tr>
                  <th scope="col">Código</th>
                  <th scope="col">Dirección</th>
                  <th scope="col">Municipio</th>
                  <th scope="col">Usuario</th>
                  <th scope="col">Estado</th>
                  <th scope="col"><span className="visually-hidden">Acciones</span></th>
                </tr>
              </thead>
              <tbody>
                {data.direcciones.map((d) => (
                  <tr key={d.id_direccion} className={d.activo ? "" : s.filaInactiva}>
                    <td data-etiqueta="Código">#{d.id_direccion}</td>
                    <td data-etiqueta="Dirección">
                      <span className={s.celdaPrincipal}>
                        <strong>{d.direccion}</strong>
                        <span>{d.complemento}</span>
                      </span>
                    </td>
                    <td data-etiqueta="Municipio">{[d.municipio, d.departamento, d.codigo_postal].filter(Boolean).join(", ")}</td>
                    <td data-etiqueta="Usuario">
                      <span className={s.celdaPrincipal}>
                        <Link className={s.enlace} to={`/panel/direcciones?id_usuario=${d.usuario.id_usuario}`}>
                          {d.usuario.nombre} {d.usuario.apellido}
                        </Link>
                        <span>{d.usuario.correo}</span>
                      </span>
                    </td>
                    <td data-etiqueta="Estado">
                      {d.activo ? <Insignia tono="exito">Activa</Insignia> : <Insignia>Inactiva</Insignia>} {d.principal && <Insignia tono="info">Principal</Insignia>}
                    </td>
                    <td data-etiqueta="">
                      <div className={s.accionesFila}>
                        {d.activo && (
                          <Boton tamano="sm" variante="secundario" onClick={() => setFormulario({ direccion: d })} aria-label={`Editar la dirección ${d.direccion}`}>
                            Editar
                          </Boton>
                        )}
                        <Boton tamano="sm" variante="secundario" onClick={() => setPorCambiar(d)} aria-label={`${d.activo ? "Desactivar" : "Reactivar"} la dirección ${d.direccion}`}>
                          {d.activo ? "Desactivar" : "Reactivar"}
                        </Boton>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Paginacion pagina={pagina} totalPaginas={data.total_paginas} alCambiar={(n) => actualizar({ pagina: n > 1 ? n : null })} />
        </>
      )}

      <FormularioDireccion
        abierto={formulario !== null}
        direccion={formulario?.direccion ?? null}
        operaciones={{ crear, actualizar: editar }}
        alCerrar={() => setFormulario(null)}
      />

      <Confirmacion
        abierto={porCambiar !== null}
        titulo={porCambiar?.activo ? "¿Desactivar esta dirección?" : "¿Reactivar esta dirección?"}
        textoConfirmar={porCambiar?.activo ? "Desactivar" : "Reactivar"}
        variante={porCambiar?.activo ? "peligro" : "primario"}
        cargando={estado.isPending}
        alConfirmar={() => estado.mutate(porCambiar)}
        alCerrar={() => setPorCambiar(null)}
      >
        {porCambiar?.activo ? (
          <p>
            <strong>{porCambiar.direccion}</strong> dejará de aparecer en la cuenta de su titular. Los pedidos registrados con ella no cambian.
          </p>
        ) : (
          <p>Su titular podrá volver a usarla. No quedará marcada como principal.</p>
        )}
      </Confirmacion>
    </div>
  );
}
