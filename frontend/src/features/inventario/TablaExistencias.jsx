import { Link } from "react-router";

import Boton from "../../components/ui/Boton";
import Insignia from "../../components/ui/Insignia";
import { describirVariante } from "../../utils/format";
import s from "../panel/Panel.module.css";

/** Existencias por variante (API.md §12, objeto Existencia). */
export default function TablaExistencias({ variantes, alMover, atenuada = false, titulo = "Existencias por variante" }) {
  return (
    <div className={s.tablaMarco} style={{ opacity: atenuada ? 0.6 : 1 }}>
      <table className={`${s.tabla} ${s.tablaResponsiva}`}>
        <caption className="visually-hidden">{titulo}</caption>
        <thead>
          <tr>
            <th scope="col">Producto</th>
            <th scope="col">Variante</th>
            <th scope="col">Categoría</th>
            <th scope="col" className={s.num}>Stock</th>
            <th scope="col" className={s.num}>Mínimo</th>
            <th scope="col">Situación</th>
            <th scope="col"><span className="visually-hidden">Acciones</span></th>
          </tr>
        </thead>
        <tbody>
          {variantes.map((v) => {
            const activa = v.variante_activa && v.producto_activo && v.categoria_activa;
            return (
              <tr key={v.id_variante} className={activa ? "" : s.filaInactiva}>
                <td data-etiqueta="Producto">
                  <span className={s.celdaPrincipal}>
                    <strong>{v.nombre}</strong>
                    <span>{v.referencia}</span>
                  </span>
                </td>
                <td data-etiqueta="Variante">
                  <span className={s.celdaPrincipal}>
                    <span style={{ color: "inherit", fontSize: "inherit" }}>{describirVariante(v)}</span>
                    <span>{v.sku}</span>
                  </span>
                </td>
                <td data-etiqueta="Categoría">{v.categoria}</td>
                <td data-etiqueta="Stock" className={s.num}>
                  <strong>{v.stock}</strong>
                </td>
                <td data-etiqueta="Mínimo" className={s.num}>{v.stock_minimo}</td>
                <td data-etiqueta="Situación">
                  <span style={{ display: "inline-flex", flexWrap: "wrap", gap: 4 }}>
                    {v.stock === 0 ? (
                      <Insignia tono="peligro">Agotado</Insignia>
                    ) : v.bajo_stock ? (
                      <Insignia tono="aviso">Bajo (faltan {v.faltante})</Insignia>
                    ) : (
                      <Insignia tono="exito">Suficiente</Insignia>
                    )}
                    {!v.variante_activa && <Insignia>Variante inactiva</Insignia>}
                    {!v.producto_activo && <Insignia>Producto inactivo</Insignia>}
                    {!v.categoria_activa && <Insignia>Categoría inactiva</Insignia>}
                  </span>
                </td>
                <td data-etiqueta="">
                  <div className={s.accionesFila}>
                    {alMover && (
                      <Boton tamano="sm" variante="secundario" onClick={() => alMover(v)} aria-label={`Registrar movimiento de ${v.sku}`}>
                        Movimiento
                      </Boton>
                    )}
                    <Link className={s.enlace} to={`/panel/movimientos?id_variante=${v.id_variante}`} aria-label={`Ver kárdex de ${v.sku}`}>
                      Kárdex
                    </Link>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
