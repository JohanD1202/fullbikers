import Boton from "./Boton";
import Modal from "./Modal";

/**
 * Confirmación de acciones sensibles (desactivar, cancelar, cambiar rol...).
 * Mientras `cargando`, el botón queda deshabilitado (evita dobles envíos) y la
 * ventana no se cierra.
 */
export default function Confirmacion({
  abierto,
  titulo,
  children,
  textoConfirmar = "Confirmar",
  variante = "primario",
  cargando = false,
  alConfirmar,
  alCerrar,
}) {
  const cerrar = () => {
    if (!cargando) alCerrar();
  };
  return (
    <Modal
      abierto={abierto}
      alCerrar={cerrar}
      titulo={titulo}
      ancho="480px"
      pie={
        <div style={{ display: "flex", justifyContent: "flex-end", gap: "var(--e-2)", flexWrap: "wrap" }}>
          <Boton variante="fantasma" onClick={cerrar} disabled={cargando}>
            Volver
          </Boton>
          <Boton variante={variante} onClick={alConfirmar} cargando={cargando}>
            {textoConfirmar}
          </Boton>
        </div>
      }
    >
      <div style={{ display: "grid", gap: "var(--e-3)", color: "var(--asfalto-2)" }}>{children}</div>
    </Modal>
  );
}
