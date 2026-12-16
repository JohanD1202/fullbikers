# FullBikers — Frontend (React)

Vista de la aplicación FullBikers. Consume la API Flask del directorio `backend/` con los contratos de [`backend/API.md`](../backend/API.md). Nunca se conecta a PostgreSQL ni a Resend: los datos, los permisos, los precios, el stock, los estados y el envío de correos los decide el backend.

## 1. Estado

| Funcionalidad | RF / HU | Endpoints | Estado |
|---|---|---|---|
| Login, registro con inicio de sesión automático, logout, restaurar la sesión al recargar | RF-06 a RF-09 | `/auth/*` | Implementado y probado |
| Rutas protegidas por rol; 401 → login; 403 sin cerrar la sesión; 429 con cuenta regresiva | — | — | Implementado y probado |
| Página principal, búsqueda, filtro por categoría, paginación | RF-01 a RF-04 | `/principal`, `/productos` | Implementado y probado |
| Detalle de producto con sus variantes y su referencia | RF-05 | `/productos/{id}` | Implementado y probado |
| Carrito, perfil, direcciones | RF-10 a RF-15 | `/carrito*`, `/perfil`, `/direcciones*` | Implementado y probado |
| Registrar un pedido y ver su detalle | RF-16 a RF-19 | `/pedidos` | Implementado y probado |
| **Mis pedidos**: historial con filtro por estado y paginación. Solo consulta; el cliente no cancela pedidos | RF-20, RF-21 | `GET /pedidos` | Implementado y probado |
| **Gestión de pedidos**: bandeja con filtros, detalle, un botón por cada `transiciones_permitidas` y confirmación; responsable y fecha del último cambio; corrección de la entrega (pendiente o confirmado); archivo y restauración (administrador). La cancelación avisa que el stock se devuelve. Ante un 409 se recarga el estado real | RF-32, RF-33 | `/gestion/pedidos*` | Implementado y probado |
| **Inventario**: existencias, entradas, salidas y ajustes (empleado y administrador), stock bajo con agotados y kárdex con búsqueda por producto, referencia o SKU | RF-29 a RF-31, RF-34 | `/inventario*` | Implementado y probado |
| **Productos**: listado, búsqueda y filtros; crear con variantes y stock inicial; editar enviando solo lo que cambió; precio; una imagen por URL con vista previa; activar y desactivar | RF-22 a RF-24, RF-26, RF-28 | `/admin/productos*` | Implementado y probado |
| **Variantes**: listado general, crear, editar y activar/desactivar desde el producto | RF-27 | `/admin/productos/{id}/variantes`, `/admin/variantes/{id}` | Implementado y probado |
| **Categorías**: crear, editar, activar y desactivar con confirmación | RF-25 | `/admin/categorias*` | Implementado y probado |
| **Usuarios**: listado con filtros, crear empleados, editar datos personales, cambiar el rol, desactivar y reactivar. Sin acciones sobre la propia cuenta | — | `/admin/usuarios*` | Implementado y probado |
| **Direcciones** de cualquier usuario: listado, crear, editar, desactivar y reactivar | — | `/admin/direcciones*` | Implementado y probado |
| **Registros**: consulta por código (clave primaria) y listado general de las 10 entidades; archivo de carritos cerrados | — | Los de cada entidad (`backend/API.md` §15.4) | Implementado y probado |
| **Resumen** (estadísticas): indicadores y gráficos con los 8 endpoints de estadísticas | RF-35 | `/reportes/*` | Implementado y probado |
| **Reportes PDF**: vista previa, descarga y envío por correo a través del backend | RF-35 | `/reportes/{tipo}/pdf`, `/reportes/correo-destino`, `/reportes/enviar` | Implementado y probado. El envío real depende de configurar Resend (§8) |

«Probado» quiere decir que hay pruebas automatizadas con la API simulada (MSW) y que el flujo se verificó también contra el backend local con una base de datos PostgreSQL aislada (§7).

## 2. Tecnologías

| Paquete | Uso |
|---|---|
| React 19 + Vite 8 | Base |
| react-router 8 | Rutas y guardas por rol |
| @tanstack/react-query 5 | Datos del servidor: caché, estados de carga y error, invalidación tras cada cambio |
| motion | Animaciones (respeta «reducir movimiento») |
| lucide-react | Iconos |
| Vitest, Testing Library, MSW, jsdom | Pruebas. MSW simula la API **solo en las pruebas** |

**Gráficos sin dependencias nuevas.** Las barras se dibujan en HTML/CSS y la línea de ventas en SVG (`src/features/panel/graficos/`).
- Cada gráfico tiene una sola serie en `--dato` (#1f8a6e, contraste ≥ 3:1 sobre el fondo) y los valores van escritos junto a cada barra.
- Al pasar el cursor o con el teclado aparece un globo con el detalle, y el botón «Ver tabla» muestra los mismos datos en una tabla.
- Para gráficos de una sola serie no hace falta una biblioteca de gráficos (unos 100 kB más en el paquete).

Estilos: CSS Modules con las variables de `src/styles/tokens.css`.

## 3. Estructura

```
src/
├── api/            client.js (fetch, token, errores, descargar/guardarArchivo), endpoints.js (un objeto por recurso)
├── auth/           AuthContext (sesión), Guards (RequiereSesion, RequiereRol, SoloInvitados)
├── components/
│   ├── layout/     AppLayout (menú según el rol)
│   └── ui/         Boton, Campo, Seleccion, Interruptor, Insignia, Modal, Confirmacion, Avisos, ...
├── features/
│   ├── catalogo/, carrito/, direcciones/, pedidos/
│   ├── panel/      PanelLayout, Panel.module.css, filtros en la URL, FiltroPeriodo, graficos/
│   ├── inventario/ MovimientoModal, TablaExistencias, TablaVariantes
│   └── admin/      VarianteModal, datos compartidos del catálogo
├── hooks/          useFormulario (errores por campo del navegador y de la API)
├── pages/          una página por ruta; pages/panel/ para el panel
├── utils/          format (COP, fechas en America/Bogota), validacion (mismas reglas del backend), roles, estados
└── test/           unidad.test.js, flujos.test.jsx, panel.test.jsx
```

## 4. Rutas y permisos

El menú solo muestra lo que el rol puede usar. Además, cada ruta tiene su guarda y la API vuelve a verificar el permiso en cada llamada.

| Ruta | Visitante | Cliente | Empleado | Administrador |
|---|---|---|---|---|
| `/login`, `/registro` | ✔ | — | — | — |
| `/`, `/productos`, `/productos/:id`, `/cuenta` | → login | ✔ | ✔ (consulta) | ✔ |
| `/carrito`, `/pedido`, `/pedidos`, `/pedidos/:id` | → login | ✔ | Acceso denegado | ✔ |
| `/panel/pedidos[/:id]`, `/panel/inventario`, `/panel/stock-bajo`, `/panel/movimientos` | → login | Acceso denegado | ✔ | ✔ |
| `/panel` (resumen), `/panel/productos[/nuevo\|/:id]`, `/panel/variantes`, `/panel/categorias`, `/panel/usuarios`, `/panel/direcciones`, `/panel/registros`, `/panel/reportes`, `/panel/consultas` | → login | Acceso denegado | Acceso denegado (en `/panel` el empleado va a su bandeja) | ✔ |

El catálogo exige iniciar sesión porque así lo define el backend (HU-01, HU-03 y HU-15). Un visitante sin cuenta solo ve el login y el registro.

## 5. Ejecución

Requisitos: Node 20 o superior.

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local   # VITE_API_URL=http://127.0.0.1:5000/api
npm run dev                          # http://localhost:5173
```

| Variable | Uso |
|---|---|
| `VITE_API_URL` | URL base de la API, con `/api` al final. Es pública porque queda dentro del paquete compilado: nunca pongas aquí claves ni tokens |

Una variable de entorno del proceso tiene prioridad sobre `.env.local`. Por ejemplo, para apuntar al backend local sin editar el archivo: `$env:VITE_API_URL="http://127.0.0.1:5000/api"; npm run dev`.

El backend debe tener `CORS_ORIGINS=http://localhost:5173`. Abre el frontend como `http://localhost:5173`, no como `127.0.0.1:5173`.

| Comando | Qué hace |
|---|---|
| `npm run dev` | Servidor de desarrollo |
| `npm test` | Pruebas (99) |
| `npm run build` | Compilación de producción en `dist/` |

El proyecto no tiene ESLint ni TypeScript configurados. La verificación consiste en las pruebas y la compilación.

## 6. Despliegue en Netlify

1. Base directory `frontend`, build command `npm run build`, publish directory `frontend/dist`.
2. Variable `VITE_API_URL`: la URL de Render seguida de `/api`.
3. `public/_redirects` envía todas las rutas a `index.html`.
4. En Render, `CORS_ORIGINS` debe incluir la URL de Netlify.

## 7. Integración con la API

- **Sesión.** El JWT se guarda en `sessionStorage` (`fullbikers_token`) y viaja como `Authorization: Bearer`.
  - Un 401 borra el token y lleva al login, salvo que llegue tarde de una sesión anterior: ese 401 se ignora.
  - Un 403 muestra el mensaje sin cerrar la sesión.
- **Errores.** Se muestra el mensaje de la API. Si la respuesta no trae JSON, se usa un mensaje en español según el código (400, 401, 403, 404, 409, 422, 429, 500, 502, 503 o 504) o se informa la falta de conexión. Los errores `validacion` aparecen junto a su campo, incluidos `variantes[i].campo`.
- **Datos vigentes** (`api/refresco.js`). Precios, existencias, carrito e informes nunca se dan por válidos desde la caché: se piden al entrar y al volver a la pestaña, y el catálogo además cada 20 s mientras está visible. Toda modificación llama a `refrescarNegocio()`, que vence catálogo, carrito, inventario, pedidos y reportes a la vez.
- **Envíos duplicados.** Mientras una operación está en curso, su botón queda deshabilitado y las ventanas de confirmación no se pueden cerrar.
- **Filtros y paginación.** Viven en la URL y usan solo los parámetros de `API.md`.
- **Stock.** El frontend nunca lo calcula. Tras un movimiento muestra `stock_anterior → stock_nuevo` tal como responde la API.
- **PDF** (`api/client.js`):
  1. `descargar()` hace un fetch autenticado y recibe un Blob.
  2. Toma el nombre del archivo de `Content-Disposition`, sin rutas.
  3. `guardarArchivo()` crea el enlace de descarga y revoca la URL temporal.
  4. Un error en JSON o una respuesta que no es PDF se informan como error, sin descargar nada.
- **Correo.** Se usa `POST /reportes/enviar`, sin destinatario: el backend envía siempre al correo configurado en `MAIL_TO`. El modal lo muestra en solo lectura (`GET /reportes/correo-destino`) y desactiva el envío si el servidor no lo tiene configurado; no hay campos para editar, añadir ni elegir destinatarios. `correo_no_configurado` (503) y `correo_no_enviado` (502) se explican según `detalles.motivo`.

### Las 14 consultas adicionales

También se pueden ver en `/panel/consultas`, con un enlace a cada pantalla.

| # | Consulta | Pantalla |
|---|---|---|
| 1 | Historial del cliente por estado | `/pedidos` |
| 2 | Bandeja por estado, fecha y cliente | `/panel/pedidos` |
| 3 | Pedidos por estado | `/panel` |
| 4 | Ventas por día, semana o mes | `/panel` (selector «Agrupar») |
| 5 | Ticket promedio y totales | `/panel`, `/panel/reportes?tipo=pedidos` |
| 6 | Productos más vendidos | `/panel`, `/panel/reportes?tipo=ventas` |
| 7 | Ventas por categoría | `/panel` |
| 8 | Clientes frecuentes | `/panel` |
| 9 | Existencias y valor del inventario por categoría | `/panel`, `/panel/reportes?tipo=inventario` |
| 10 | Stock bajo ordenado por faltante | `/panel/stock-bajo` |
| 11 | Kárdex por variante, tipo, pedido y fechas | `/panel/movimientos` |
| 12 | Movimientos por tipo | `/panel` (inventario), `/panel/reportes?tipo=inventario` |
| 13 | Productos activos e inactivos | `/panel/productos` |
| 14 | Usuarios por rol y estado | `/panel/usuarios` |

## 8. Pendiente de configuración externa

1. **Correo real.** Requiere `RESEND_API_KEY` y `MAIL_FROM` en Render y un dominio verificado en Resend (`backend/README.md` §5.1). Sin dominio verificado, Resend solo envía al correo del dueño de la cuenta. El frontend ya muestra ese caso (`configuracion_remitente`).
2. **Despliegue** en Netlify y Render, con `CORS_ORIGINS` (§6).
3. **Imágenes.** La API guarda una URL por producto; la imagen se aloja en un servicio externo. Sin URL se muestra un marcador con la marca y la referencia.
