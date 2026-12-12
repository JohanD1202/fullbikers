// RF-22 (crear), RF-23 (editar), RF-24/RF-28 (activar/desactivar), RF-26
// (precio e imagen) y RF-27 (variantes). API.md §11.2 y §11.3.
// - Una sola imagen por producto: una URL http(s) (alcance aprobado).
// - El stock no se edita: el "stock inicial" de una variante nueva queda como
//   entrada en el kárdex; después solo con movimientos de inventario.
// - Al editar se envían solo los campos que cambiaron (PATCH).
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, PackageSearch, Plus, ServerCrash, Trash2 } from "lucide-react";

import { adminCatalogoApi } from "../../api/endpoints";
import Boton from "../../components/ui/Boton";
import Campo from "../../components/ui/Campo";
import Confirmacion from "../../components/ui/Confirmacion";
import EstadoVacio from "../../components/ui/EstadoVacio";
import ImagenProducto from "../../components/ui/ImagenProducto";
import Insignia from "../../components/ui/Insignia";
import PantallaCarga from "../../components/ui/PantallaCarga";
import Seleccion from "../../components/ui/Seleccion";
import { useAvisos } from "../../components/ui/Avisos";
import { refrescarCatalogo, useCategoriasAdmin } from "../../features/admin/catalogo";
import VarianteModal, { cuerpoVariante, validarVariante } from "../../features/admin/VarianteModal";
import MovimientoModal from "../../features/inventario/MovimientoModal";
import EncabezadoPanel from "../../features/panel/EncabezadoPanel";
import useFormulario from "../../hooks/useFormulario";
import { describirVariante, formatoCOP } from "../../utils/format";
import { STOCK_MAXIMO, codigo, dinero, normalizarDinero, soloErrores, textoObligatorio, textoOpcional, urlImagen } from "../../utils/validacion";
import { ConfirmarEstadoProducto } from "./ProductosPage";
import s from "../../features/panel/Panel.module.css";

const MAX_VARIANTES = 50;
const CAMPOS_BASE = ["id_categoria", "nombre", "referencia", "descripcion", "marca", "precio", "imagen"];

function validarBase(v) {
  return {
    id_categoria: v.id_categoria ? null : "Seleccione una categoría.",
    nombre: textoObligatorio(v.nombre, "El nombre", 150),
    referencia: codigo(v.referencia, "La referencia", 50),
    descripcion: textoOpcional(v.descripcion, "La descripción", 5000),
    marca: textoOpcional(v.marca, "La marca", 80),
    precio: dinero(v.precio),
    imagen: urlImagen(v.imagen),
  };
}

/** Precio de la API ("130000.00") en el formato del formulario ("130000"). */
function precioFormulario(precio) {
  return String(precio ?? "").replace(/\.00$/, "");
}

function cuerpoBase(v) {
  return {
    id_categoria: Number(v.id_categoria),
    nombre: v.nombre.trim(),
    referencia: v.referencia.trim().toUpperCase(),
    descripcion: v.descripcion.trim() || null,
    marca: v.marca.trim() || null,
    precio: normalizarDinero(v.precio),
    imagen: v.imagen.trim() || null,
  };
}

function valoresDe(producto) {
  return {
    id_categoria: producto ? String(producto.id_categoria) : "",
    nombre: producto?.nombre ?? "",
    referencia: producto?.referencia ?? "",
    descripcion: producto?.descripcion ?? "",
    marca: producto?.marca ?? "",
    precio: producto ? precioFormulario(producto.precio) : "",
    imagen: producto?.imagen ?? "",
  };
}

export default function ProductoFormPage() {
  const { id } = useParams();
  if (id === undefined) return <ProductoForm />;
  return <EditarProducto id={id} />;
}

function EditarProducto({ id }) {
  const idValido = /^\d+$/.test(id);
  const { data, isPending, isError, error, refetch } = useQuery({
    queryKey: ["admin-producto", id],
    queryFn: async () => (await adminCatalogoApi.producto(id)).producto,
    enabled: idValido,
    retry: (n, e) => e?.status !== 404 && n < 2,
  });
  if (!idValido || error?.status === 404) {
    return (
      <EstadoVacio icono={PackageSearch} titulo="No encontramos este producto" accion={<Boton to="/panel/productos">Volver a productos</Boton>} />
    );
  }
  if (isError) {
    return (
      <EstadoVacio icono={ServerCrash} tono="error" titulo="No pudimos cargar el producto" accion={<Boton onClick={() => refetch()}>Reintentar</Boton>}>
        {error.message}
      </EstadoVacio>
    );
  }
  if (isPending) return <PantallaCarga mensaje="Cargando el producto…" />;
  // key: si el producto cambia en el servidor, el formulario parte de los datos nuevos.
  return <ProductoForm key={`${data.id_producto}-${data.fecha_actualizacion ?? ""}-${data.precio}-${data.nombre}`} producto={data} />;
}

let siguienteClave = 0;
const varianteVacia = () => ({ clave: ++siguienteClave, talla: "", color: "", compatibilidad: "", sku: "", stock_minimo: "5", stock_inicial: "0" });

function ProductoForm({ producto }) {
  const nuevo = !producto;
  const inicial = valoresDe(producto);
  const form = useFormulario(inicial, validarBase);
  const [variantes, setVariantes] = useState(() => (nuevo ? [varianteVacia()] : []));
  const [erroresVariantes, setErroresVariantes] = useState({});
  const [cambiandoEstado, setCambiandoEstado] = useState(false);
  const [editandoVariante, setEditandoVariante] = useState(null); // {} = nueva
  const [moviendo, setMoviendo] = useState(null);
  const [varianteEstado, setVarianteEstado] = useState(null);
  const { data: categorias } = useCategoriasAdmin();
  const clienteQuery = useQueryClient();
  const navegar = useNavigate();
  const { avisar } = useAvisos();

  const base = cuerpoBase(form.valores);
  const original = cuerpoBase(inicial);
  const cambios = nuevo
    ? base
    : Object.fromEntries(
        CAMPOS_BASE.filter((c) => (c === "precio" ? Number(base.precio) !== Number(original.precio) : base[c] !== original[c])).map((c) => [c, base[c]])
      );
  const hayCambios = Object.keys(cambios).length > 0;

  const guardar = useMutation({
    mutationFn: () =>
      nuevo
        ? adminCatalogoApi.crearProducto({ ...base, variantes: variantes.map((v) => cuerpoVariante(v, true)) })
        : adminCatalogoApi.actualizarProducto(producto.id_producto, cambios),
    onSuccess: ({ producto: guardado }) => {
      refrescarCatalogo(clienteQuery, guardado.id_producto);
      if (nuevo) {
        avisar(`Producto «${guardado.nombre}» creado.`);
        navegar(`/panel/productos/${guardado.id_producto}`, { replace: true });
      } else {
        clienteQuery.setQueryData(["admin-producto", String(guardado.id_producto)], guardado);
        avisar("Cambios guardados.");
      }
    },
    onError: (e) => {
      if (e.codigo === "referencia_duplicada") return form.setErrores({ referencia: e.message });
      if (e.codigo === "categoria_inactiva" || e.codigo === "categoria_no_encontrada") return form.setErrores({ id_categoria: e.message });
      if (e.codigo === "sku_duplicado") {
        const i = variantes.findIndex((v) => v.sku.trim().toUpperCase() === e.detalles?.sku);
        if (i >= 0) return setErroresVariantes({ [i]: { sku: e.message } });
      }
      // Errores de variantes: "variantes[0].sku" -> fila 0, campo sku.
      const porVariante = {};
      const restantes = {};
      for (const [clave, mensaje] of Object.entries(e.campos ?? {})) {
        const m = /^variantes\[(\d+)\]\.(\w+)$/.exec(clave);
        if (m) porVariante[m[1]] = { ...porVariante[m[1]], [m[2]]: mensaje };
        else restantes[clave] = mensaje;
      }
      setErroresVariantes(porVariante);
      if (Object.keys(porVariante).length && !Object.keys(restantes).length) {
        form.setErrores({});
        form.setErrorGeneral(null);
        return;
      }
      form.aplicarErrorApi({ ...e, codigo: e.codigo, message: e.message, campos: restantes, detalles: e.detalles });
    },
  });

  const estado = useMutation({
    mutationFn: () => adminCatalogoApi.actualizarProducto(producto.id_producto, { activo: !producto.activo }),
    onSuccess: ({ producto: guardado }) => {
      clienteQuery.setQueryData(["admin-producto", String(guardado.id_producto)], guardado);
      refrescarCatalogo(clienteQuery, guardado.id_producto);
      setCambiandoEstado(false);
      avisar(`Producto ${guardado.activo ? "activado" : "desactivado"}.`);
    },
    onError: (e) => {
      setCambiandoEstado(false);
      avisar(e.message, { tipo: "error" });
    },
  });

  const estadoVariante = useMutation({
    mutationFn: (v) => adminCatalogoApi.actualizarVariante(v.id_variante, { activo: !v.activo }),
    onSuccess: ({ variante }) => {
      refrescarCatalogo(clienteQuery, producto.id_producto);
      setVarianteEstado(null);
      avisar(`Variante ${variante.sku} ${variante.activo ? "activada" : "desactivada"}.`);
    },
    onError: (e) => {
      setVarianteEstado(null);
      avisar(e.message, { tipo: "error" });
    },
  });

  const cambiarVariante = (i, campo, valor) => {
    setVariantes((lista) => lista.map((v, j) => (j === i ? { ...v, [campo]: valor } : v)));
    setErroresVariantes((e) => (e[i]?.[campo] ? { ...e, [i]: { ...e[i], [campo]: null } } : e));
  };
  const quitarVariante = (i) => {
    setVariantes((lista) => lista.filter((_, j) => j !== i));
    setErroresVariantes({});
  };

  const enviar = (e) => {
    e.preventDefault();
    form.setErrorGeneral(null);
    if (guardar.isPending) return;
    const baseOk = form.validarTodo();
    let variantesOk = true;
    if (nuevo) {
      const encontrados = {};
      const skus = new Map();
      variantes.forEach((v, i) => {
        const errores = soloErrores(validarVariante(v, true));
        const sku = v.sku.trim().toUpperCase();
        if (sku && skus.has(sku)) errores.sku = "Este SKU ya está en otra variante.";
        skus.set(sku, i);
        if (Object.keys(errores).length) encontrados[i] = errores;
      });
      setErroresVariantes(encontrados);
      variantesOk = Object.keys(encontrados).length === 0;
    }
    if (!baseOk || !variantesOk || !hayCambios) return;
    guardar.mutate();
  };

  const categoriaActual = categorias?.find((c) => String(c.id_categoria) === form.valores.id_categoria);
  const opcionesCategoria = [
    { valor: "", texto: "Seleccione…", deshabilitada: true },
    ...(categorias ?? []).map((c) => ({
      valor: String(c.id_categoria),
      texto: c.activo ? c.nombre : `${c.nombre} (inactiva)`,
      deshabilitada: !c.activo && String(c.id_categoria) !== inicial.id_categoria,
    })),
  ];
  const urlPrevia = urlImagen(form.valores.imagen) ? null : form.valores.imagen.trim() || null;

  return (
    <div className={s.pagina}>
      <Link to="/panel/productos" className={s.enlace} style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
        <ArrowLeft size={16} aria-hidden /> Productos
      </Link>
      <EncabezadoPanel
        titulo={nuevo ? "Nuevo producto" : producto.nombre}
        acciones={
          !nuevo && (
            <>
              {producto.activo ? <Insignia tono="exito">Activo</Insignia> : <Insignia>Inactivo</Insignia>}
              <Boton variante="secundario" onClick={() => setCambiandoEstado(true)}>
                {producto.activo ? "Desactivar producto" : "Activar producto"}
              </Boton>
            </>
          )
        }
      >
        {nuevo
          ? "Completa los datos y al menos una variante. El precio se aplica a todas las variantes."
          : `Referencia ${producto.referencia} · stock total ${producto.stock_total} · ${producto.visible_en_catalogo ? "visible en el catálogo" : "no visible en el catálogo"}`}
      </EncabezadoPanel>

      <form onSubmit={enviar} noValidate className={s.pagina}>
        {form.errorGeneral && (
          <div className={s.alerta} role="alert">
            <AlertTriangle size={18} aria-hidden /> {form.errorGeneral}
          </div>
        )}
        <div className={s.rejilla2} style={{ gridTemplateColumns: "minmax(0, 1.6fr) minmax(0, 1fr)" }}>
          <section className={s.superficie} aria-labelledby="datos-producto">
            <h2 id="datos-producto">Datos del producto</h2>
            <div className={s.formulario}>
              <Campo etiqueta="Nombre" required maxLength={150} {...form.campo("nombre")} />
              <div className={s.dos}>
                <Campo etiqueta="Referencia" required maxLength={50} ayuda="Única. Se guarda en MAYÚSCULAS." {...form.campo("referencia")} />
                <Campo etiqueta="Marca" maxLength={80} {...form.campo("marca")} />
              </div>
              <div className={s.dos}>
                <Seleccion
                  etiqueta="Categoría"
                  required
                  value={form.valores.id_categoria}
                  onChange={(e) => form.cambiar("id_categoria", e.target.value)}
                  opciones={opcionesCategoria}
                  error={form.errores.id_categoria}
                  ayuda={categoriaActual && !categoriaActual.activo ? "Categoría inactiva: el producto no se verá en el catálogo." : undefined}
                />
                <Campo
                  etiqueta="Precio (COP)"
                  required
                  inputMode="decimal"
                  ayuda={!form.errores.precio && !dinero(form.valores.precio) ? formatoCOP(normalizarDinero(form.valores.precio)) : "Sin puntos de miles. Ej.: 129900"}
                  {...form.campo("precio")}
                />
              </div>
              <Campo etiqueta="Descripción" multilinea maxLength={5000} contador={5000} {...form.campo("descripcion")} />
            </div>
          </section>

          <section className={s.superficie} aria-labelledby="imagen-producto">
            <h2 id="imagen-producto">Imagen</h2>
            <div style={{ aspectRatio: "4 / 3", borderRadius: 18, overflow: "hidden", background: "var(--neblina)", marginBottom: "var(--e-4)" }}>
              <ImagenProducto
                key={urlPrevia ?? "sin-imagen"}
                src={urlPrevia}
                nombre={form.valores.nombre || "Vista previa"}
                referencia={form.valores.referencia.toUpperCase()}
                marca={form.valores.marca}
                categoria={categoriaActual?.nombre}
                tamano="lg"
              />
            </div>
            <Campo
              etiqueta="URL de la imagen"
              type="url"
              maxLength={500}
              ayuda="Opcional. Una imagen por producto, con URL https://. Si no carga, se muestra el marcador."
              {...form.campo("imagen")}
            />
          </section>
        </div>

        {nuevo && (
          <section className={s.superficie} aria-labelledby="variantes-nuevas">
            <h2 id="variantes-nuevas">Variantes</h2>
            <p className={s.tenue} style={{ marginBottom: "var(--e-3)" }}>
              Talla, color o compatibilidad (opcionales) y un SKU único por variante. El stock inicial se registra como entrada en el kárdex.
            </p>
            <div style={{ display: "grid", gap: "var(--e-4)" }}>
              {variantes.map((v, i) => (
                <fieldset key={v.clave} className={s.superficie} style={{ background: "var(--neblina)", border: 0, padding: "var(--e-4)" }}>
                  <legend className={s.subtitulo} style={{ float: "left", width: "100%", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    Variante {i + 1}
                    {variantes.length > 1 && (
                      <Boton tamano="sm" variante="fantasma" icono={Trash2} onClick={() => quitarVariante(i)} aria-label={`Quitar variante ${i + 1}`}>
                        Quitar
                      </Boton>
                    )}
                  </legend>
                  <div className={s.tres} style={{ clear: "both" }}>
                    <Campo etiqueta="Talla" maxLength={20} value={v.talla} onChange={(e) => cambiarVariante(i, "talla", e.target.value)} error={erroresVariantes[i]?.talla} />
                    <Campo etiqueta="Color" maxLength={40} value={v.color} onChange={(e) => cambiarVariante(i, "color", e.target.value)} error={erroresVariantes[i]?.color} />
                    <Campo
                      etiqueta="SKU"
                      required
                      maxLength={60}
                      value={v.sku}
                      onChange={(e) => cambiarVariante(i, "sku", e.target.value)}
                      error={erroresVariantes[i]?.sku}
                    />
                  </div>
                  <Campo
                    etiqueta="Compatibilidad"
                    maxLength={150}
                    value={v.compatibilidad}
                    onChange={(e) => cambiarVariante(i, "compatibilidad", e.target.value)}
                    error={erroresVariantes[i]?.compatibilidad}
                  />
                  <div className={s.dos}>
                    <Campo
                      etiqueta="Stock mínimo"
                      type="number"
                      inputMode="numeric"
                      min={0}
                      max={STOCK_MAXIMO}
                      value={v.stock_minimo}
                      onChange={(e) => cambiarVariante(i, "stock_minimo", e.target.value)}
                      error={erroresVariantes[i]?.stock_minimo}
                    />
                    <Campo
                      etiqueta="Stock inicial"
                      type="number"
                      inputMode="numeric"
                      min={0}
                      max={STOCK_MAXIMO}
                      value={v.stock_inicial}
                      onChange={(e) => cambiarVariante(i, "stock_inicial", e.target.value)}
                      error={erroresVariantes[i]?.stock_inicial}
                    />
                  </div>
                </fieldset>
              ))}
            </div>
            {variantes.length < MAX_VARIANTES && (
              <Boton variante="secundario" icono={Plus} onClick={() => setVariantes((l) => [...l, varianteVacia()])} style={{ marginTop: "var(--e-3)" }}>
                Agregar otra variante
              </Boton>
            )}
          </section>
        )}

        <div className={s.botones}>
          <Boton variante="fantasma" to="/panel/productos" disabled={guardar.isPending}>
            {nuevo ? "Cancelar" : "Volver"}
          </Boton>
          <Boton type="submit" cargando={guardar.isPending} disabled={!nuevo && !hayCambios}>
            {nuevo ? "Crear producto" : "Guardar cambios"}
          </Boton>
        </div>
      </form>

      {!nuevo && (
        <section className={s.superficie} aria-labelledby="variantes-producto">
          <div className={s.cabecera} style={{ marginBottom: "var(--e-3)" }}>
            <h2 id="variantes-producto" className={s.subtitulo} style={{ margin: 0 }}>
              Variantes
            </h2>
            <Boton tamano="sm" icono={Plus} onClick={() => setEditandoVariante({})}>
              Agregar variante
            </Boton>
          </div>
          <div className={s.tablaMarco}>
            <table className={`${s.tabla} ${s.tablaResponsiva}`}>
              <caption className="visually-hidden">Variantes de {producto.nombre}</caption>
              <thead>
                <tr>
                  <th scope="col">SKU</th>
                  <th scope="col">Talla / color / compatibilidad</th>
                  <th scope="col" className={s.num}>Stock</th>
                  <th scope="col" className={s.num}>Mínimo</th>
                  <th scope="col">Estado</th>
                  <th scope="col"><span className="visually-hidden">Acciones</span></th>
                </tr>
              </thead>
              <tbody>
                {producto.variantes.map((v) => (
                  <tr key={v.id_variante} className={v.activo ? "" : s.filaInactiva}>
                    <td data-etiqueta="SKU"><strong>{v.sku}</strong></td>
                    <td data-etiqueta="Características">{describirVariante(v) || "Única"}</td>
                    <td data-etiqueta="Stock" className={s.num}>{v.stock}</td>
                    <td data-etiqueta="Mínimo" className={s.num}>{v.stock_minimo}</td>
                    <td data-etiqueta="Estado">
                      <span style={{ display: "inline-flex", flexWrap: "wrap", gap: 4 }}>
                        {v.activo ? <Insignia tono="exito">Activa</Insignia> : <Insignia>Inactiva</Insignia>}
                        {v.activo && v.stock === 0 && <Insignia tono="peligro">Agotada</Insignia>}
                        {v.activo && v.stock > 0 && v.bajo_stock && <Insignia tono="aviso">Stock bajo</Insignia>}
                      </span>
                    </td>
                    <td data-etiqueta="">
                      <div className={s.accionesFila}>
                        <Boton tamano="sm" variante="fantasma" onClick={() => setEditandoVariante(v)} aria-label={`Editar variante ${v.sku}`}>
                          Editar
                        </Boton>
                        <Boton tamano="sm" variante="fantasma" onClick={() => setMoviendo(v)} aria-label={`Registrar movimiento de ${v.sku}`}>
                          Movimiento
                        </Boton>
                        <Boton tamano="sm" variante="secundario" onClick={() => setVarianteEstado(v)} aria-label={`${v.activo ? "Desactivar" : "Activar"} variante ${v.sku}`}>
                          {v.activo ? "Desactivar" : "Activar"}
                        </Boton>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {!nuevo && (
        <ConfirmarEstadoProducto
          producto={cambiandoEstado ? producto : null}
          cargando={estado.isPending}
          alCerrar={() => setCambiandoEstado(false)}
          alConfirmar={() => estado.mutate()}
        />
      )}
      {editandoVariante && (
        <VarianteModal producto={producto} variante={editandoVariante.id_variante ? editandoVariante : null} alCerrar={() => setEditandoVariante(null)} />
      )}
      {moviendo && <MovimientoModal variante={{ ...moviendo, nombre: producto.nombre }} alCerrar={() => setMoviendo(null)} />}
      <Confirmacion
        abierto={varianteEstado !== null}
        titulo={varianteEstado?.activo ? `¿Desactivar la variante ${varianteEstado?.sku}?` : `¿Activar la variante ${varianteEstado?.sku}?`}
        textoConfirmar={varianteEstado?.activo ? "Desactivar" : "Activar"}
        variante={varianteEstado?.activo ? "peligro" : "primario"}
        cargando={estadoVariante.isPending}
        alCerrar={() => setVarianteEstado(null)}
        alConfirmar={() => estadoVariante.mutate(varianteEstado)}
      >
        <p>
          {varianteEstado?.activo
            ? "No se podrá comprar ni agregar al carrito. Su stock y su historial se conservan."
            : "Volverá a estar disponible para la compra si tiene stock."}
        </p>
      </Confirmacion>
    </div>
  );
}
