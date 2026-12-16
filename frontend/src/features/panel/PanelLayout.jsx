// Layout del panel de gestión (empleado) y administración (administrador).
// El menú muestra solo las secciones del rol; las rutas además están
// protegidas con <RequiereRol> y la API vuelve a verificar cada permiso.
import { Suspense } from "react";
import { NavLink, Outlet } from "react-router";
import {
  BarChart3, Boxes, ClipboardList, FileText, FolderTree, History, LayoutDashboard, MapPin, Package, Search, TableProperties, TriangleAlert, Users, Warehouse,
} from "lucide-react";

import { useAuth } from "../../auth/AuthContext";
import PantallaCarga from "../../components/ui/PantallaCarga";
import { esAdministrador } from "../../utils/roles";
import s from "./PanelLayout.module.css";

export const SECCIONES = [
  { grupo: "Operación", to: "/panel/pedidos", texto: "Pedidos", icono: ClipboardList },
  { grupo: "Operación", to: "/panel/inventario", texto: "Existencias", icono: Warehouse },
  { grupo: "Operación", to: "/panel/stock-bajo", texto: "Stock bajo", icono: TriangleAlert },
  { grupo: "Operación", to: "/panel/movimientos", texto: "Movimientos", icono: History },
  { grupo: "Catálogo", to: "/panel/productos", texto: "Productos", icono: Package, admin: true },
  { grupo: "Catálogo", to: "/panel/variantes", texto: "Variantes", icono: Boxes, admin: true },
  { grupo: "Catálogo", to: "/panel/categorias", texto: "Categorías", icono: FolderTree, admin: true },
  { grupo: "Administración", to: "/panel", texto: "Resumen", icono: LayoutDashboard, admin: true, exacto: true },
  { grupo: "Administración", to: "/panel/reportes", texto: "Reportes", icono: FileText, admin: true },
  { grupo: "Administración", to: "/panel/consultas", texto: "Consultas", icono: Search, admin: true },
  { grupo: "Administración", to: "/panel/usuarios", texto: "Usuarios", icono: Users, admin: true },
  { grupo: "Administración", to: "/panel/direcciones", texto: "Direcciones", icono: MapPin, admin: true },
  { grupo: "Administración", to: "/panel/registros", texto: "Registros", icono: TableProperties, admin: true },
];

export default function PanelLayout() {
  const { usuario } = useAuth();
  const admin = esAdministrador(usuario);
  const visibles = SECCIONES.filter((sec) => admin || !sec.admin);
  const grupos = [...new Set(visibles.map((sec) => sec.grupo))];

  return (
    <div className={`contenedor ${s.panel}`}>
      <aside className={s.lateral}>
        <p className={s.marca}>
          <BarChart3 size={18} aria-hidden /> {admin ? "Administración" : "Gestión"}
        </p>
        <nav aria-label="Panel">
          {grupos.map((grupo) => (
            <div key={grupo} className={s.grupo}>
              <p className={s.nombreGrupo}>{grupo}</p>
              <ul className={s.lista}>
                {visibles
                  .filter((sec) => sec.grupo === grupo)
                  .map(({ to, texto, icono: Icono, exacto }) => (
                    <li key={to}>
                      <NavLink to={to} end={exacto} className={({ isActive }) => `${s.enlace} ${isActive ? s.activo : ""}`}>
                        <Icono size={17} aria-hidden />
                        <span>{texto}</span>
                      </NavLink>
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </nav>
      </aside>
      <div className={s.contenido}>
        <Suspense fallback={<PantallaCarga />}>
          <Outlet />
        </Suspense>
      </div>
    </div>
  );
}
