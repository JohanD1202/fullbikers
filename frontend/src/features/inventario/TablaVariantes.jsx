import { Link } from "react-router";

import Insignia from "../../components/ui/Insignia";
import { describirVariante } from "../../utils/format";
import s from "../panel/Panel.module.css";

/** Listado de variantes para el administrador, con acceso a su producto. */
export default function TablaVariantes({ variantes, atenuada = false }) {
  return (
    <div className={s.tablaMarco} style={{ opacity: atenuada ? 0.6 : 1 }}>
      <table className={`${s.tabla} ${s.tablaResponsiva}`}>
        <caption className="visually-hidden">Variantes</caption>
        <thead>
          <tr>
            <th scope="col">SKU</th>
            <th scope="col">Producto</th>
            <th scope="col">Talla / color / compatibilidad</th>
            <th scope="col" className={s.num}>Stock</th>
            <th scope="col" className={s.num}>Mínimo</th>
            <th scope="col">Estado</th>
            <th scope="col"><span className="visually-hidden">Acciones</span></th>
          </tr>
        </thead>
        <tbody>
          {variantes.map((v) => (
            <tr key={v.id_variante} className={v.variante_activa ? "" : s.filaInactiva}>
              <td data-etiqueta="SKU"><strong>{v.sku}</strong></td>
              <td data-etiqueta="Producto">
                <span className={s.celdaPrincipal}>
                  <span style={{ color: "inherit", fontSize: "inherit" }}>{v.nombre}</span>
                  <span>{v.referencia} · {v.categoria}</span>
                </span>
              </td>
              <td data-etiqueta="Características">{describirVariante(v)}</td>
              <td data-etiqueta="Stock" className={s.num}>{v.stock}</td>
              <td data-etiqueta="Mínimo" className={s.num}>{v.stock_minimo}</td>
              <td data-etiqueta="Estado">
                {v.variante_activa ? <Insignia tono="exito">Activa</Insignia> : <Insignia>Inactiva</Insignia>}
              </td>
              <td data-etiqueta="">
                <div className={s.accionesFila}>
                  <Link className={s.enlace} to={`/panel/productos/${v.id_producto}`} aria-label={`Editar variantes de ${v.nombre}`}>
                    Editar en el producto
                  </Link>
                </div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
