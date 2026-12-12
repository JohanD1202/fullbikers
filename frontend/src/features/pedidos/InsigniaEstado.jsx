import { CheckCircle2, Clock, PackageCheck, Truck, XCircle, Boxes } from "lucide-react";

import Insignia from "../../components/ui/Insignia";
import { TONO_ESTADO, nombreEstado } from "../../utils/estados";

const ICONOS = {
  pendiente: Clock,
  confirmado: CheckCircle2,
  en_preparacion: Boxes,
  enviado: Truck,
  entregado: PackageCheck,
  cancelado: XCircle,
};

/** Estado del pedido con icono y texto (no solo color). */
export default function InsigniaEstado({ estado }) {
  return (
    <Insignia tono={TONO_ESTADO[estado] ?? "neutro"} icono={ICONOS[estado]}>
      {nombreEstado(estado)}
    </Insignia>
  );
}
