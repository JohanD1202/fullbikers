import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router";

import PantallaCarga from "./components/ui/PantallaCarga";
import { RequiereRol, RequiereSesion, SoloInvitados } from "./auth/Guards";
import AppLayout from "./components/layout/AppLayout";
import { CajonCarritoProvider } from "./features/carrito/CajonCarrito";
import LoginPage from "./pages/auth/LoginPage";
import InicioPage from "./pages/InicioPage";
import NoEncontrado from "./pages/NoEncontrado";
import { ADMINISTRADOR, CLIENTE, EMPLEADO } from "./utils/roles";

const RegistroPage = lazy(() => import("./pages/auth/RegistroPage"));
const CatalogoPage = lazy(() => import("./pages/CatalogoPage"));
const ProductoPage = lazy(() => import("./pages/ProductoPage"));
const CarritoPage = lazy(() => import("./pages/CarritoPage"));
const PedidoNuevoPage = lazy(() => import("./pages/PedidoNuevoPage"));
const PedidoPage = lazy(() => import("./pages/PedidoPage"));
const CuentaPage = lazy(() => import("./pages/CuentaPage"));
const PedidosPage = lazy(() => import("./pages/PedidosPage"));

// Panel de gestión (empleado) y administración (administrador).
const PanelLayout = lazy(() => import("./features/panel/PanelLayout"));
const InicioPanel = lazy(() => import("./pages/panel/InicioPanel"));
const GestionPedidosPage = lazy(() => import("./pages/panel/GestionPedidosPage"));
const GestionPedidoPage = lazy(() => import("./pages/panel/GestionPedidoPage"));
const ExistenciasPage = lazy(() => import("./pages/panel/ExistenciasPage"));
const MovimientosPage = lazy(() => import("./pages/panel/MovimientosPage"));
const ProductosPage = lazy(() => import("./pages/panel/ProductosPage"));
const ProductoFormPage = lazy(() => import("./pages/panel/ProductoFormPage"));
const CategoriasPage = lazy(() => import("./pages/panel/CategoriasPage"));
const UsuariosPage = lazy(() => import("./pages/panel/UsuariosPage"));
const DireccionesPage = lazy(() => import("./pages/panel/DireccionesPage"));
const RegistrosPage = lazy(() => import("./pages/panel/RegistrosPage"));
const ReportesPage = lazy(() => import("./pages/panel/ReportesPage"));
const ConsultasPage = lazy(() => import("./pages/panel/ConsultasPage"));

/**
 * Rutas. Todo exige sesión salvo login y registro (no hay catálogo público).
 * Carrito y pedidos: cliente (y administrador, que supera cualquier rol).
 * Panel: empleado (pedidos e inventario) y administrador (todo). El menú solo
 * es una ayuda: cada ruta tiene su guardia y la API vuelve a verificar.
 */
export default function App() {
  return (
    <Suspense fallback={<PantallaCarga />}>
      <Routes>
        <Route element={<SoloInvitados />}>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/registro" element={<RegistroPage />} />
        </Route>
  
        <Route element={<RequiereSesion />}>
          <Route
            element={
              <CajonCarritoProvider>
                <AppLayout />
              </CajonCarritoProvider>
            }
          >
            <Route index element={<InicioPage />} />
            <Route path="productos" element={<CatalogoPage />} />
            <Route path="productos/:id" element={<ProductoPage />} />
            <Route path="cuenta" element={<CuentaPage />} />
            <Route element={<RequiereRol roles={[CLIENTE]} />}>
              <Route path="carrito" element={<CarritoPage />} />
              <Route path="pedido" element={<PedidoNuevoPage />} />
              <Route path="pedidos" element={<PedidosPage />} />
              <Route path="pedidos/:id" element={<PedidoPage />} />
            </Route>

            <Route element={<RequiereRol roles={[EMPLEADO]} />}>
              <Route path="panel" element={<PanelLayout />}>
                <Route index element={<InicioPanel />} />
                <Route path="pedidos" element={<GestionPedidosPage />} />
                <Route path="pedidos/:id" element={<GestionPedidoPage />} />
                <Route path="inventario" element={<ExistenciasPage key="existencias" modo="existencias" />} />
                <Route path="stock-bajo" element={<ExistenciasPage key="stock-bajo" modo="stock-bajo" />} />
                <Route path="movimientos" element={<MovimientosPage />} />
                <Route element={<RequiereRol roles={[ADMINISTRADOR]} />}>
                  <Route path="productos" element={<ProductosPage />} />
                  <Route path="productos/nuevo" element={<ProductoFormPage key="nuevo" />} />
                  <Route path="productos/:id" element={<ProductoFormPage />} />
                  <Route path="variantes" element={<ExistenciasPage key="variantes" modo="variantes" />} />
                  <Route path="categorias" element={<CategoriasPage />} />
                  <Route path="usuarios" element={<UsuariosPage />} />
                  <Route path="direcciones" element={<DireccionesPage />} />
                  <Route path="registros" element={<RegistrosPage />} />
                  <Route path="reportes" element={<ReportesPage />} />
                  <Route path="consultas" element={<ConsultasPage />} />
                </Route>
                <Route path="*" element={<NoEncontrado />} />
              </Route>
            </Route>
            <Route path="*" element={<NoEncontrado />} />
          </Route>
        </Route>
      </Routes>
    </Suspense>
  );
}
