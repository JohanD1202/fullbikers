import { Navigate } from "react-router";

import { useAuth } from "../../auth/AuthContext";
import { esAdministrador } from "../../utils/roles";
import DashboardPage from "./DashboardPage";

/** /panel: el administrador ve el resumen; el empleado empieza en su bandeja. */
export default function InicioPanel() {
  const { usuario } = useAuth();
  if (!esAdministrador(usuario)) return <Navigate to="/panel/pedidos" replace />;
  return <DashboardPage />;
}
