# FullBikers API — Contratos REST

Contratos para el desarrollo del frontend (React).

| Estado | Significado |
|---|---|
| **Implementado** | Existe en el código, cubierto por pruebas unitarias y por pruebas de integración contra PostgreSQL 18 local real. Las consultas se verificaron además contra Neon (PostgreSQL 18.7) en modo solo lectura el 2026-12-12. |

Todos los endpoints de este documento están **implementados** (entrega final, RF-01 a RF-35).

> **Autenticación obligatoria.** Todo el sistema exige iniciar sesión. No existe catálogo público ni rol visitante. Los únicos endpoints públicos son `POST /api/auth/register`, `POST /api/auth/login` y los de diagnóstico (`/api/health*`).

## 1. Convenciones

| Tema | Regla |
|---|---|
| URL base | Desarrollo: `http://127.0.0.1:5000/api`. Producción: URL de Render + `/api` (en el frontend, `VITE_API_URL`). |
| Formato | JSON UTF-8 en solicitudes y respuestas (`Content-Type: application/json`). |
| Autenticación | Cabecera `Authorization: Bearer <access_token>` en **toda** ruta no pública. |
| Dinero | Cadena decimal con dos decimales: `"450000.00"` (COP). Nunca número de punto flotante. Para mostrarlo: `new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 }).format(Number(precio))`. |
| Fechas | Respuestas: ISO 8601 con zona horaria (UTC). Mostrar en `America/Bogota`. Filtros `desde`/`hasta`: `AAAA-MM-DD`, ambos **inclusive**, interpretados en hora de Colombia. |
| Identificadores | Enteros positivos. |
| Paginación | Parámetros `pagina` (1–10000, predeterminado 1) y `por_pagina` (1–50, predeterminado 12). La respuesta incluye `total_resultados` (o `total_productos` en `/principal`), `pagina`, `por_pagina` y `total_paginas`. Una página posterior a la última devuelve una lista vacía. |
| Errores | Siempre `{"error": {"codigo": "...", "mensaje": "...", "detalles": {...}?}}`. `mensaje` es apto para mostrar al usuario; el frontend decide por `codigo`. |

### Códigos de error comunes

| HTTP | `codigo` | Cuándo | Qué hace el frontend |
|---|---|---|---|
| 400 | `parametro_invalido` | Parámetro de consulta inválido; `detalles.parametro` indica cuál. | Mostrar `mensaje`. |
| 400 | `validacion` | Datos del cuerpo inválidos; `detalles.campos` = `{campo: mensaje}`. | Mostrar cada mensaje junto a su campo. |
| 400 | `campo_no_permitido` | El cuerpo trae campos no admitidos; `detalles.campos` = lista. | Error de programación: corregir el formulario. |
| 400 | `solicitud_invalida` | Cuerpo ausente, mal formado o que no es un objeto JSON. | — |
| 401 | `no_autenticado` | Falta el token, es inválido o alterado, o el usuario fue desactivado o no existe. | Borrar el token y redirigir al login. |
| 401 | `token_expirado` | El token superó sus 60 minutos. | Borrar el token y redirigir al login con "Su sesión expiró". |
| 401 | `credenciales_invalidas` | Solo en login: correo o contraseña incorrectos, o cuenta inactiva. | Mostrar `mensaje` en el formulario (no redirigir). |
| 403 | `acceso_denegado` | Usuario autenticado sin el rol necesario. | Mostrar "No tiene permisos" o volver al inicio. **No** borrar el token. |
| 404 | `recurso_no_encontrado` / específico | Ruta o recurso inexistente (o ajeno al usuario). | — |
| 405 | `metodo_no_permitido` | Método HTTP no soportado en la ruta. | — |
| 404 | `direccion_no_encontrada` / `item_no_encontrado` / `variante_no_encontrada` | Dirección o artículo de carrito inexistente, inactivo o **ajeno**; variante inexistente. | Recargar la lista. |
| 409 | `correo_ya_registrado` | Registro o cambio de perfil con un correo de otra cuenta. | Mostrar en el campo correo. |
| 409 | `stock_insuficiente` | La cantidad pedida (o la resultante en el carrito) supera el stock; `detalles.stock_disponible` (y `cantidad_en_carrito` al agregar). | Mostrar y ajustar el selector de cantidad. |
| 409 | `producto_no_disponible` | Producto, categoría o variante inactivos. | Sugerir retirar el artículo. |
| 404 | `pedido_no_encontrado` | Pedido inexistente o de otro usuario. | — |
| 409 | `carrito_vacio` | Confirmar sin carrito abierto o sin artículos (también al repetir una confirmación). | `GET /carrito`. |
| 409 | `articulos_no_disponibles` | Al confirmar, algún artículo no está disponible; `detalles.items` los lista. | Volver al carrito. |
| 409 | `carrito_no_modificable` | El carrito ya fue convertido en pedido o abandonado. | Recargar `GET /carrito`. |
| 404 | `categoria_no_encontrada` / `usuario_no_encontrado` | Recurso administrativo inexistente. | — |
| 409 | `categoria_duplicada` / `referencia_duplicada` / `sku_duplicado` / `variante_duplicada` | Unicidad (nombre de categoría sin distinguir mayúsculas, referencia, SKU, combinación talla/color/compatibilidad). | Mostrar junto al campo. |
| 409 | `transicion_no_permitida` | Cambio de estado de pedido no válido; `detalles.estado_actual` y `detalles.transiciones_permitidas`. | Recargar el pedido. |
| 409 | `operacion_sobre_si_mismo` | El administrador intenta cambiar su propio rol o desactivarse. | Mostrar `mensaje`. |
| 502 | `correo_no_enviado` | Resend rechazó el correo o no respondió a tiempo. `detalles.motivo`: `configuracion_remitente`, `limite_de_envios`, `solicitud_rechazada` o `servicio_no_disponible`. | Reintentar más tarde u ofrecer la descarga del PDF. |
| 503 | `correo_no_configurado` | Faltan `RESEND_API_KEY`, `MAIL_FROM` o `MAIL_TO` en el servidor. | Ofrecer la descarga del PDF. |
| 429 | `demasiadas_solicitudes` | 5 intentos de login fallidos en 15 min (mismo correo e IP). Cabecera `Retry-After` en segundos. | Mostrar `mensaje`; deshabilitar el botón un tiempo. |
| 500 | `error_interno` | Error inesperado. Sin detalles técnicos. | Mensaje genérico. |
| 503 | `base_de_datos_no_disponible` | PostgreSQL no configurado o no responde. | Mensaje genérico; reintentar. |

**Regla para el cliente HTTP del frontend:** ante **cualquier 401 en una ruta protegida** (todas excepto `/auth/login` y `/auth/register`) se borra el token de `sessionStorage` y se navega a `/login`. Un **403** no cierra la sesión.

## 2. Roles y permisos

Los roles se leen de la base de datos en **cada** petición protegida: un cambio de rol o una desactivación tienen efecto inmediato aunque el token siga vigente. El rol incluido en el token es solo informativo; el frontend debe usar el `rol` de `/api/auth/login` o `/api/auth/me`.

| Funcionalidad | `cliente` | `empleado` | `administrador` |
|---|:-:|:-:|:-:|
| Registro público | Solo crea clientes | — | — |
| Login, logout, `/auth/me` | ✔ | ✔ | ✔ |
| Catálogo: principal, búsqueda, filtro, detalle (RF-01–RF-05) | ✔ | ✔ (consulta de productos para pedidos e inventario) | ✔ |
| Actualizar perfil propio (RF-10) | ✔ | ✔ (el suyo) | ✔ (el suyo) |
| Direcciones propias (RF-11) y carrito propio (RF-12–RF-15) | ✔ | — | ✔ (los suyos) |
| Registrar pedido y consultar su detalle (RF-16–RF-19) | ✔ | — | ✔ (los suyos) |
| Historial y estado de pedidos propios (RF-20–RF-21) | ✔ | — | ✔ (los suyos) |
| Bandeja y detalle de pedidos recibidos, cambio de estado y cancelación con devolución de stock (RF-32–RF-33) | — | ✔ | ✔ |
| Consultar existencias, stock bajo y kárdex (RF-31, RF-34) | — | ✔ | ✔ |
| Registrar entradas, salidas y ajustes de inventario (RF-29, RF-30) | — | ✔ | ✔ |
| Corregir la entrega de un pedido pendiente o confirmado | — | ✔ | ✔ |
| Archivar y restaurar pedidos, movimientos y carritos (`activo`) | — | — | ✔ |
| Direcciones de cualquier usuario; consulta de carritos, líneas de carrito y líneas de pedido | — | — | ✔ |
| CRUD de categorías, productos, variantes, imágenes y precios (RF-22–RF-28) | — | — | ✔ |
| Administración de usuarios (alta de empleados, rol, activo) | — | — | ✔ |
| Reportes, estadísticas, PDF y envío por correo (RF-35) | — | — | ✔ |

El administrador tiene acceso a todas las funcionalidades; en perfil, direcciones y carrito opera sobre **sus propios** datos (la gestión de otros usuarios pertenece al módulo de administración). Un empleado edita su propio perfil (§6), pero en direcciones, carrito y pedidos propios recibe `403`: no compra. Para el **menú por rol** en React basta con `usuario.rol`; la API vuelve a verificar el permiso en cada llamada (el menú solo es una ayuda visual).

## 3. Diagnóstico (públicos)

### `GET /api/health` — Implementado
Comprueba que Flask responde. No consulta PostgreSQL. Autenticación: no.

```json
200 {"estado": "OK", "servicio": "API FullBikers"}
```

### `GET /api/health/db` — Implementado
Ejecuta `SELECT 1`. Autenticación: no. No expone servidor, credenciales ni detalles del error.

```json
200 {"estado": "OK", "base_de_datos": "disponible"}
503 {"error": {"codigo": "base_de_datos_no_disponible", "mensaje": "El servicio de datos no está disponible en este momento. Intente más tarde."}}
```

## 4. Autenticación — Implementado

Tokens JWT de acceso (Flask-JWT-Extended, HS256, firmados con `JWT_SECRET_KEY`), válidos **60 minutos**, **sin refresh token**. Al expirar, la API responde `401 token_expirado` y el usuario vuelve a iniciar sesión.

### `POST /api/auth/register` — Público
Registro **exclusivo de clientes** (RF-06, RF-07). El rol siempre es `cliente` y lo asigna el backend.

```json
{"nombre": "Ana", "apellido": "Pérez", "correo": "ana@ejemplo.com",
 "contrasena": "Segura2026", "telefono": "+57 300 000 0000"}
```

| Campo | Regla |
|---|---|
| `nombre`, `apellido` | Obligatorios, 1–80 caracteres (se recortan espacios). |
| `correo` | Obligatorio, ≤ 254, formato `algo@dominio.ext`. Se guarda en minúsculas y sin espacios extremos: `Ana@Ejemplo.com` y `ana@ejemplo.com` son el mismo correo. |
| `contrasena` | Obligatoria, 8–128 caracteres, al menos una letra y un número. No se recorta. Se guarda solo su hash (scrypt, Werkzeug). |
| `telefono` | Opcional (`null`, ausente o vacío = sin teléfono). Empieza por dígito (o `+` y dígito), termina en dígito; admite dígitos, espacios, `-` y paréntesis; 7–20 caracteres. Ej.: `3001234567`, `+57 300 123 4567`. |
| Cualquier otro campo | `rol`, `activo`, `id_usuario`, etc. → `400 campo_no_permitido`; no se crea el usuario. |

```json
201 {"usuario": {"id_usuario": 7, "nombre": "Ana", "apellido": "Pérez", "correo": "ana@ejemplo.com", "telefono": "+57 300 000 0000", "rol": "cliente"}}
```
Errores:
```json
400 {"error": {"codigo": "validacion", "mensaje": "Revise los datos ingresados.",
               "detalles": {"campos": {"correo": "El correo electrónico no tiene un formato válido.",
                                       "contrasena": "La contraseña debe incluir al menos una letra y un número."}}}}
400 {"error": {"codigo": "campo_no_permitido", "mensaje": "La solicitud incluye campos no permitidos.", "detalles": {"campos": ["rol"]}}}
409 {"error": {"codigo": "correo_ya_registrado", "mensaje": "Ya existe una cuenta registrada con ese correo electrónico."}}
```
También `400 solicitud_invalida` y `503`. **No inicia sesión automáticamente:** tras el `201`, el frontend lleva al login (o llama a login con los mismos datos).

### `POST /api/auth/login` — Público
RF-08.

```json
{"correo": "ana@ejemplo.com", "contrasena": "Segura2026"}
```
```json
200 {"access_token": "<jwt>", "token_type": "Bearer", "expires_in": 3600,
     "usuario": {"id_usuario": 7, "nombre": "Ana", "apellido": "Pérez", "correo": "ana@ejemplo.com", "telefono": null, "rol": "cliente"}}
```
Errores:
```json
401 {"error": {"codigo": "credenciales_invalidas", "mensaje": "Correo electrónico o contraseña incorrectos."}}
429 {"error": {"codigo": "demasiadas_solicitudes", "mensaje": "Demasiados intentos fallidos. Intente de nuevo más tarde."}}   (+ cabecera Retry-After)
400 {"error": {"codigo": "validacion", ..., "detalles": {"campos": {"correo": "...", "contrasena": "..."}}}}
```
El `401` es idéntico para correo inexistente, contraseña incorrecta y cuenta inactiva (no revela qué correos existen). El correo se normaliza igual que en el registro.

### `POST /api/auth/logout` — Autenticado (todos los roles)
RF-09. Sin cuerpo. Responde `204` sin contenido; sin token válido, `401`.

**Cierre de sesión y su limitación:** el servidor no guarda sesiones ni revoca tokens. Cerrar sesión consiste en que el frontend **elimine el token de `sessionStorage`**. Si alguien hubiera copiado el token, este seguiría siendo válido hasta su expiración (máximo 60 minutos), salvo que el usuario sea desactivado (efecto inmediato). Es una limitación aceptada para el alcance académico del proyecto.

### `GET /api/auth/me` — Autenticado (todos los roles)
Usuario actual leído **de la base de datos** (rol y estado vigentes). Sirve para restaurar la sesión al recargar la página y construir el menú.

```json
200 {"usuario": {"id_usuario": 7, "nombre": "Ana", "apellido": "Pérez", "correo": "ana@ejemplo.com", "telefono": null, "rol": "cliente"}}
```
Errores: `401 no_autenticado` / `401 token_expirado`. Nunca devuelve contraseñas, hashes ni el estado interno.

### Guía para React

1. **Login:** `POST /auth/login` → guardar `access_token` en `sessionStorage` (no `localStorage`, no cookies) y `usuario` en el estado global (contexto).
2. **Cliente HTTP:** añadir `Authorization: Bearer <token>` a cada petición; ante `401` en rutas protegidas, borrar el token y navegar a `/login`.
3. **Recargar la página:** si hay token en `sessionStorage`, llamar a `GET /auth/me`; con `200` restaurar `usuario`, con `401` limpiar.
4. **Rutas protegidas:** sin `usuario` → `/login`. Rutas por rol: comparar `usuario.rol` (el administrador entra a todas).
5. **Logout:** `POST /auth/logout` (opcional esperar el `204`), luego borrar token y `usuario` y navegar a `/login`.
6. Nunca mostrar datos del usuario con `dangerouslySetInnerHTML`.

## 5. Catálogo — Implementado

Autenticación: **obligatoria**. Roles: `cliente`, `empleado`, `administrador`. Sin token: `401`.
Visibilidad: producto activo + categoría activa + al menos una variante activa. Stock y disponibilidad se calculan solo con variantes activas.

### `GET /api/principal`
Categorías activas y primera página de productos (más recientes primero).

| Parámetro | Tipo | Regla |
|---|---|---|
| `por_pagina` | query, entero | 1–50, predeterminado 12 |

```json
200 {
  "categorias": [{"id_categoria": 1, "nombre": "Cascos", "descripcion": "Cascos integrales...", "activo": true}],
  "productos": [ <ProductoResumen> ],
  "total_productos": 11,
  "pagina": 1, "por_pagina": 12, "total_paginas": 1
}
```
Errores: `401`, `403`, `400`, `503`, `500`.

### `GET /api/productos`
Búsqueda y filtro (RF-01, RF-02, RF-03, RF-04).

| Parámetro | Tipo | Regla |
|---|---|---|
| `categoria` | query, entero | Opcional. `id_categoria` ≥ 1. |
| `busqueda` | query, texto | Opcional. Máx. 100 caracteres; se recortan espacios. Coincidencia **parcial**, sin distinguir mayúsculas, en nombre **o** referencia. `%` y `_` se buscan literalmente (no son comodines). |
| `pagina` | query, entero | 1–10000, predeterminado 1. |
| `por_pagina` | query, entero | 1–50, predeterminado 12. |

Ejemplo: `GET /api/productos?categoria=1&busqueda=casco&pagina=1&por_pagina=12`

```json
200 {
  "productos": [
    {
      "id_producto": 1, "id_categoria": 1, "categoria": "Cascos",
      "nombre": "Casco integral Ruta X1", "referencia": "CAS-INT-001",
      "descripcion": "...", "marca": "MotoAndes",
      "precio": "450000.00", "imagen": null,
      "stock_total": 13, "disponible": true
    }
  ],
  "total_resultados": 1,
  "pagina": 1, "por_pagina": 12, "total_paginas": 1
}
```
Sin resultados: `200` con `"productos": []` y `"total_resultados": 0` (el frontend muestra "No se encontraron productos", HU02). Una página posterior a la última devuelve lista vacía.
Errores: `401`, `403`, `400 parametro_invalido`, `503`, `500`. La autenticación se comprueba antes que los parámetros.

### `GET /api/productos/{id_producto}`
Detalle con variantes activas (RF-05).

```json
200 {
  "id_producto": 2, "id_categoria": 1, "categoria": "Cascos",
  "nombre": "Casco abatible Urbano Pro", "referencia": "CAS-ABA-002",
  "descripcion": "...", "marca": "RutaSegura",
  "precio": "380000.00", "imagen": null,
  "stock_total": 5, "disponible": true,
  "variantes": [
    {"id_variante": 4, "id_producto": 2, "talla": "M", "color": "Blanco", "compatibilidad": null,
     "sku": "CAS-ABA-002-M-BLA", "stock": 3, "disponible": true}
  ]
}
```
Errores: `401`, `403`, `404 producto_no_encontrado` (inexistente, inactivo, categoría inactiva o sin variantes activas; si el id no es numérico → `404 recurso_no_encontrado`), `503`, `500`.

### Cambios respecto al PR #1

| Antes | Ahora | Motivo |
|---|---|---|
| Error: `{"error": "texto"}` | `{"error": {"codigo", "mensaje"}}` | Formato único; el frontend decide por código. |
| `precio`: número (`float`) | Cadena decimal `"450000.00"` | Sin pérdida de precisión (NUMERIC). |
| `/api/productos` devolvía todo | Paginado (`pagina`, `por_pagina`, `total_paginas`) | Límite de tamaño de respuesta. |
| `/api/principal` devolvía todos los productos; `total_productos` = cantidad devuelta | Primera página; `total_productos` = total visible | Mismo motivo. |
| `categoria=abc` se ignoraba | `400 parametro_invalido` | Validación explícita (RNF19). |
| Variantes y stock incluían variantes inactivas | Solo variantes activas | Regla de negocio (README BD §9). |
| Categoría: campo `estado` | Campo `activo` | Nombre real de la columna. |
| `/api/health` incluía `modulo_activo` | Eliminado | Sin utilidad para el diagnóstico. |
| Catálogo sin autenticación (solo en desarrollo) | Requiere `Authorization: Bearer` | Autenticación obligatoria. |

## 6. Perfil (RF-10) — Implementado

### Consultar: `GET /api/auth/me`
Se reutiliza el endpoint de §4: devuelve los datos personales vigentes.

### `PATCH /api/perfil` — Todos los roles (cada uno el suyo)
Actualización **parcial**: se envían solo los campos que cambian (al menos uno). El usuario se toma del token.

```json
{"nombre": "Ana María", "apellido": "Pérez", "correo": "ana.maria@ejemplo.com", "telefono": "300 123 4567"}
```

| Campo | Regla |
|---|---|
| `nombre`, `apellido` | 1–80 caracteres; no pueden quedar vacíos. |
| `correo` | Mismas reglas que el registro; se normaliza a minúsculas. Si pertenece a otra cuenta → `409 correo_ya_registrado`. Tras cambiarlo, el usuario inicia sesión con el nuevo correo (el token actual sigue siendo válido). |
| `telefono` | Mismas reglas que el registro; `null` o `""` lo elimina. |
| Otros (`rol`, `activo`, `id_usuario`, `contrasena`, …) | `400 campo_no_permitido`; no se cambia nada. |

```json
200 {"usuario": {"id_usuario": 7, "nombre": "Ana María", "apellido": "Pérez", "correo": "ana.maria@ejemplo.com", "telefono": "300 123 4567", "rol": "cliente"}}
```
Errores: `400 validacion` (con `detalles.campos`; cuerpo `{}` → campo `_`), `400 campo_no_permitido`, `400 solicitud_invalida`, `401`, `409 correo_ya_registrado`.
Fuera de alcance: cambio y recuperación de contraseña, verificación por correo.

## 7. Direcciones (RF-11) — Implementado

Roles: `cliente`, `administrador` (cada uno **sus** direcciones). El propietario siempre es el usuario del token; una dirección ajena, inexistente o eliminada responde `404 direccion_no_encontrada`.

**Objeto `Direccion`:**
```json
{"id_direccion": 12, "departamento": "Valle del Cauca", "municipio": "Tuluá",
 "direccion": "Calle 26 # 30-15", "complemento": "Apto 301, barrio Centro",
 "codigo_postal": "763021", "principal": true}
```

| Campo | Regla |
|---|---|
| `departamento` | Obligatorio, 1–60 caracteres. |
| `municipio` | Obligatorio, 1–80. |
| `direccion` | Obligatorio, 1–150. |
| `complemento` | Opcional, ≤ 100 (`null`/`""` = sin complemento). |
| `codigo_postal` | Opcional, 4–10 dígitos. |
| `principal` | Opcional, `true`/`false`. Como máximo **una** principal: marcar una desmarca la anterior. La **primera** dirección del usuario queda principal automáticamente. |
| Otros (`id_usuario`, `activo`, `id_direccion`, …) | `400 campo_no_permitido`. |

| Método y ruta | Cuerpo | Respuesta |
|---|---|---|
| `GET /api/direcciones` | — | `200 {"direcciones": [Direccion, ...]}` solo activas; la principal primero. Lista vacía si no hay. |
| `POST /api/direcciones` | Obligatorios + opcionales | `201 {"direccion": Direccion}` |
| `GET /api/direcciones/{id}` | — | `200 {"direccion": Direccion}` |
| `PATCH /api/direcciones/{id}` | Uno o más campos (parcial) | `200 {"direccion": Direccion}`. Para **seleccionar** la principal: `{"principal": true}` |
| `DELETE /api/direcciones/{id}` | — | `204`. **Eliminación lógica** (`activo = false`; deja de ser principal). No se elige otra principal automáticamente. |

Errores: `400 validacion`, `400 campo_no_permitido`, `401`, `403` (empleado), `404 direccion_no_encontrada`.
Los pedidos guardan una **copia** de la dirección de entrega: editar o eliminar una dirección no altera pedidos anteriores.

## 8. Carrito de compras (RF-12 a RF-15) — Implementado

Roles: `cliente`, `administrador` (cada uno **su** carrito). Cada usuario tiene como máximo un carrito **abierto**; se crea automáticamente al agregar el primer artículo. **Todas** las operaciones devuelven el carrito completo y recalculado:

```json
200 {"carrito": {
  "id_carrito": 31,
  "estado": "abierto",
  "items": [
    {"id_detalle_carrito": 88, "id_producto": 1, "id_variante": 2,
     "nombre": "Casco integral Ruta X1", "referencia": "CAS-INT-001", "marca": "MotoAndes",
     "categoria": "Cascos", "imagen": null,
     "sku": "CAS-INT-001-M-NEG", "talla": "M", "color": "Negro mate", "compatibilidad": null,
     "cantidad": 2, "precio_unitario": "450000.00", "subtotal": "900000.00",
     "stock_disponible": 8, "disponible": true, "motivo_no_disponible": null}
  ],
  "cantidad_items": 1, "cantidad_unidades": 2,
  "total": "900000.00",
  "vacio": false, "todos_disponibles": true
}}
```

| Campo | Significado |
|---|---|
| `id_carrito` | `null` si el usuario aún no tiene carrito abierto (carrito vacío; **no** es un error). |
| `precio_unitario` | Precio **vigente** del producto (el carrito no guarda precios; si cambia el precio, el carrito lo refleja). |
| `subtotal` / `total` | Calculados en el servidor con `Decimal`: `subtotal = precio_unitario × cantidad`; `total` = suma de los subtotales de **todas** las líneas mostradas (incluidas las no disponibles). Cadenas con dos decimales. |
| `stock_disponible` | Unidades actuales de la variante (`0` si el producto, la categoría o la variante están inactivos). |
| `disponible` / `motivo_no_disponible` | `false` y un motivo si el artículo no se puede comprar ahora: `producto_inactivo`, `categoria_inactiva`, `variante_inactiva`, `sin_stock`, `stock_insuficiente` (cantidad > stock). Estos artículos **no se ocultan ni se eliminan**: el cliente los ve y decide retirarlos o bajar la cantidad. |
| `todos_disponibles` | `true` si todas las líneas están disponibles (sugerencia para habilitar "Confirmar pedido"). |
| `vacio` | `true` si no hay líneas activas. |

| Método y ruta | Cuerpo | Notas |
|---|---|---|
| `GET /api/carrito` | — | Consulta con subtotales y total. Carrito vacío con `id_carrito: null` si no existe. |
| `POST /api/carrito/items` | `{"id_producto": 1, "id_variante": 2, "cantidad": 1}` | RF-12. `id_variante` es **obligatorio** (para productos sin talla/color/compatibilidad, usar su variante base: la única de `variantes` en el detalle). Si la variante ya está en el carrito, **suma** la cantidad. Si se había retirado, se reactiva su línea. `cantidad`: entero ≥ 1 (no cadenas ni decimales). Cualquier otro campo (p. ej. `precio`) → `400 campo_no_permitido`. Responde `200`. |
| `PATCH /api/carrito/items/{id_detalle_carrito}` | `{"cantidad": 3}` | RF-13. **Fija** la nueva cantidad (no suma). |
| `DELETE /api/carrito/items/{id_detalle_carrito}` | — | RF-14. Retira la línea (borrado lógico). Responde `200` con el carrito (puede quedar vacío). Se permite aunque el producto esté inactivo o sin stock. |

Reglas al **agregar** y al **modificar**: producto, categoría y variante activos (si no, `409 producto_no_disponible`); la cantidad resultante ≤ stock actual (si no, `409 stock_insuficiente` con `detalles`). La variante debe pertenecer al producto (si no, `400 validacion` en `id_variante`); variante inexistente → `404 variante_no_encontrada`.

Errores: `400 validacion` / `campo_no_permitido` / `solicitud_invalida`, `401`, `403` (empleado), `404 item_no_encontrado` (línea inexistente, ya retirada o de otro usuario), `404 variante_no_encontrada`, `409 stock_insuficiente`, `409 producto_no_disponible`, `409 carrito_no_modificable` (convertido o abandonado), `503`.

**Importante:** el carrito **no reserva ni descuenta stock**. La disponibilidad mostrada puede cambiar antes de confirmar el pedido; `POST /api/pedidos` (§9) vuelve a validarla.

### Guía para React (perfil, direcciones y carrito)

1. **Perfil:** cargar con `GET /auth/me`; guardar con `PATCH /perfil` enviando solo lo editado; mostrar `detalles.campos` junto a cada input. Actualizar el `usuario` del contexto con la respuesta.
2. **Direcciones:** listar con `GET /direcciones`; alta/edición con `POST` / `PATCH`; botón "Usar como principal" = `PATCH {"principal": true}`; eliminar = `DELETE` (204) y recargar la lista.
3. **Carrito:** el detalle del producto ofrece un selector de variante (`variantes` de `GET /productos/{id}`; deshabilitar las que tienen `disponible: false`) y llama a `POST /carrito/items`. Guardar en el estado global el `carrito` devuelto por **cualquier** operación (no hace falta un `GET` posterior). Ícono del encabezado: `cantidad_unidades`.
4. Mostrar importes con `Intl.NumberFormat` (§1). Nunca calcular el total en el navegador ni enviar precios.
5. Para cada línea con `disponible: false`, mostrar un aviso según `motivo_no_disponible` y ofrecer "Retirar" (y "Ajustar a `stock_disponible`" si es `stock_insuficiente`).
6. Ante `409 carrito_no_modificable`, volver a pedir `GET /carrito`.

## 9. Pedidos (RF-16 a RF-19) — Implementado

Historial (RF-20/RF-21): §10. La cancelación es operativa (empleado o administrador, §13).

Roles: `cliente`, `administrador` (cada uno **sus** pedidos; la gestión de pedidos de otros usuarios es RF-32/RF-33). Empleado → `403`.

### `POST /api/pedidos` — Confirmar el carrito como pedido (RF-16, RF-17, RF-18, RF-19)

```json
{"id_direccion": 12, "observaciones": "Llamar antes de entregar"}
```

| Campo | Regla |
|---|---|
| `id_direccion` | Obligatorio, entero ≥ 1. Dirección **activa** del usuario (`GET /api/direcciones`). Inexistente, eliminada o ajena → `404 direccion_no_encontrada`. |
| `observaciones` | Opcional, ≤ 1000 caracteres (`null`/`""` = sin observaciones). |
| Cualquier otro campo | `id_usuario`, `items`, `cantidad`, `precio_unitario`, `subtotal`, `total`, `estado`, `stock`, `id_pedido`, `id_carrito`… → `400 campo_no_permitido`. Productos, cantidades y precios salen **siempre** del carrito abierto y de la base de datos. |

```json
201 {"pedido": {
  "id_pedido": 15,
  "fecha": "2026-11-26T15:30:00.123456+00:00",
  "estado": "pendiente",
  "fecha_actualizacion": "2026-11-26T15:30:00.123456+00:00",
  "entrega": {"id_direccion": 12, "departamento": "Valle del Cauca", "municipio": "Tuluá",
              "direccion": "Calle 26 # 30-15", "complemento": "Apto 301", "codigo_postal": "763021"},
  "observaciones": "Llamar antes de entregar",
  "detalles": [
    {"id_detalle": 31, "id_producto": 1, "id_variante": 2,
     "nombre": "Casco integral Ruta X1", "referencia": "CAS-INT-001", "imagen": null,
     "sku": "CAS-INT-001-M-NEG", "talla": "M", "color": "Negro mate", "compatibilidad": null,
     "cantidad": 2, "precio_unitario": "450000.00", "subtotal": "900000.00"}
  ],
  "cantidad_unidades": 2,
  "subtotal": "900000.00",
  "total": "900000.00"
}}
```

- `id_pedido` es el identificador único (RF-18), generado por PostgreSQL (`GENERATED ALWAYS AS IDENTITY`). No hay otro código comercial.
- Estado inicial: **`pendiente`**. `total = subtotal` (sin envío, impuestos ni descuentos en el alcance actual).
- Fechas en ISO 8601 con zona (UTC); mostrarlas en `America/Bogota`.
- Las líneas aparecen ordenadas por `id_variante`.

**Errores** (en todos ellos **no se registra nada**: ni pedido, ni stock, ni movimientos; el carrito queda intacto):

| HTTP | `codigo` | Cuándo |
|---|---|---|
| 400 | `validacion` / `campo_no_permitido` / `solicitud_invalida` | Cuerpo inválido. |
| 401 / 403 | `no_autenticado` / `acceso_denegado` | Sin sesión / empleado. |
| 404 | `direccion_no_encontrada` | Dirección inexistente, inactiva o ajena. |
| 409 | `carrito_vacio` | No hay carrito abierto o no tiene artículos. También al **repetir** la confirmación de un carrito ya convertido (doble clic, dos pestañas). |
| 409 | `articulos_no_disponibles` | Al menos un artículo no se puede comprar. `detalles.items` lista **todos** los problemas: `[{"id_detalle_carrito", "id_variante", "nombre", "motivo", "cantidad", "stock_disponible"}]`, con `motivo` igual a `motivo_no_disponible` del carrito (`producto_inactivo`, `categoria_inactiva`, `variante_inactiva`, `sin_stock`, `stock_insuficiente`). |
| 409 | `stock_insuficiente` | Caso extremo: el descuento condicional del stock falló (`detalles.id_variante`). |
| 500 / 503 | `error_interno` / `base_de_datos_no_disponible` | Error inesperado (sin detalles técnicos); se revierte todo. |

### Flujo de confirmación (una sola transacción)

1. Bloquear el carrito abierto del usuario (`FOR NO KEY UPDATE`). No existe o sin líneas → `409 carrito_vacio`.
2. Validar la dirección (activa y del usuario).
3. Bloquear las variantes del carrito **en orden ascendente de `id_variante`**.
4. Releer las líneas (precio vigente, stock y estados ya bloqueados) y validar **todas**: producto, categoría y variante activos, variante del producto (FK compuesta) y `cantidad ≤ stock` → si no, `409 articulos_no_disponibles`.
5. Calcular importes con `Decimal` e insertar `pedido` (`pendiente`) con la **copia** de la dirección.
6. Insertar `detalle_pedido` con `precio_unitario` = precio vigente (subtotal: columna generada por PostgreSQL).
7. Por línea: `UPDATE variante_producto SET stock = stock - n WHERE … AND activo AND stock >= n` + `movimiento_inventario` tipo `salida` (con `id_pedido`, `id_usuario` = cliente, `stock_anterior`, `stock_nuevo`, `motivo` "Venta: pedido N"). Si el UPDATE no afecta filas → se revierte todo.
8. `UPDATE carrito SET estado = 'convertido' … WHERE estado = 'abierto'` (transición condicional).
9. `COMMIT` y respuesta `201`.

**Inventario:** el stock se descuenta **al registrar el pedido** (estado `pendiente`), no cuando el empleado lo confirme. Nunca queda negativo (`UPDATE` condicional + `CHECK (stock >= 0)`).

**Solicitudes duplicadas o concurrentes:**
- Mismo carrito dos veces a la vez: la segunda espera el bloqueo del carrito y, al continuar, ya no hay carrito abierto → `409 carrito_vacio`. Un solo pedido, un solo descuento, un movimiento por variante (además, `UNIQUE (id_pedido, id_variante, tipo)` impide salidas duplicadas).
- Dos clientes por las últimas unidades: el segundo espera el bloqueo de la variante y, al releer, ve el stock ya descontado → `409 articulos_no_disponibles` con `stock_disponible` actualizado.
- Después de un pedido, el siguiente `POST /api/carrito/items` crea un carrito nuevo.

### `GET /api/pedidos/{id_pedido}` — Detalle de un pedido propio (RF-19)

`200 {"pedido": Pedido}` con el mismo formato de la creación y el **estado actual**. Importes **históricos** (`precio_unitario`, `subtotal`, `total` guardados al comprar; no se recalculan con el catálogo). La entrega es la **copia** guardada en el pedido (no cambia si se edita o elimina la dirección). Se puede consultar aunque el producto o la variante estén hoy inactivos.
Errores: `401`, `403`, `404 pedido_no_encontrado` (inexistente o de otro usuario).

**Limitación del esquema:** `detalle_pedido` guarda producto, variante, cantidad y precio, pero **no** una copia del nombre, referencia, imagen ni talla/color: se muestran los valores **actuales** del producto y la variante. Si se renombran, los pedidos antiguos muestran el nombre nuevo (database/README.md §17).

### Guía para React (carrito → dirección → confirmación → detalle)

1. Página del carrito (`GET /carrito`). Si `vacio` → deshabilitar "Continuar". Si `todos_disponibles` es `false` → pedir que retire o ajuste los artículos marcados.
2. Selección de dirección (`GET /direcciones`; preseleccionar la `principal`; enlace para crear una con `POST /direcciones`). Campo opcional de observaciones.
3. "Confirmar pedido" → `POST /pedidos` con `{id_direccion, observaciones}`. **Deshabilitar el botón mientras la petición está en curso**.
4. `201` → limpiar el carrito del estado global (o `GET /carrito`) y navegar a `/pedidos/{id_pedido}` mostrando la respuesta.
5. `409 articulos_no_disponibles` → volver al carrito (`GET /carrito`), que marcará las líneas con su motivo. `409 carrito_vacio` → `GET /carrito` (posible doble envío: si ya hay un pedido, el usuario lo verá en `GET /pedidos`, §10). `404 direccion_no_encontrada` → recargar direcciones.

## 10. Historial de pedidos propios (RF-20, RF-21) — Implementado

Roles: `cliente`, `administrador` (cada uno **sus** pedidos). Empleado → `403`. Un pedido ajeno responde `404 pedido_no_encontrado` (nunca se revela que existe).

### `GET /api/pedidos` — Historial (RF-20) con estado (RF-21)

| Parámetro | Regla |
|---|---|
| `estado` | Opcional: `pendiente`, `confirmado`, `en_preparacion`, `enviado`, `entregado`, `cancelado`. |
| `pagina`, `por_pagina` | Paginación (§1). |

Más recientes primero. Importes **históricos** (los guardados al comprar).

```json
200 {
  "pedidos": [
    {"id_pedido": 15, "fecha": "2026-12-05T15:30:00+00:00", "estado": "enviado",
     "fecha_actualizacion": "2026-12-06T13:00:00+00:00",
     "municipio_entrega": "Tuluá", "departamento_entrega": "Valle del Cauca",
     "cantidad_items": 2, "cantidad_unidades": 3, "subtotal": "900000.00", "total": "900000.00"}
  ],
  "total_resultados": 1, "pagina": 1, "por_pagina": 12, "total_paginas": 1
}
```
Sin pedidos: `200` con `"pedidos": []`. El detalle completo y el estado actual de cada uno: `GET /api/pedidos/{id}` (§9).

### Cancelación

El cliente **no** cancela pedidos: la cancelación directa por el cliente no forma parte de las 24 historias de usuario ni de los 35 RF. Si necesita anular una compra, la cancela un empleado o el administrador con `PATCH /api/gestion/pedidos/{id}/estado` (§13), que devuelve el stock; el cliente ve el nuevo estado en su historial y en el detalle (RF-21).

## 11. Administración del catálogo (RF-22 a RF-28) — Implementado

Rol: **`administrador`**. Cliente o empleado → `403`. Incluye registros **inactivos**. Nunca se borra: "eliminar" = `PATCH {"activo": false}` (borrado lógico).

### 11.1 Categorías (RF-25)

**Objeto `CategoriaAdmin`:**
```json
{"id_categoria": 1, "nombre": "Cascos", "descripcion": "Cascos integrales...", "activo": true,
 "fecha_creacion": "2026-11-24T20:00:00+00:00", "cantidad_productos": 3, "cantidad_productos_activos": 3}
```

| Método y ruta | Cuerpo | Respuesta |
|---|---|---|
| `GET /api/admin/categorias?incluir_inactivas=true` | — | `200 {"categorias": [CategoriaAdmin]}` ordenadas por nombre. `incluir_inactivas=false` para solo activas. |
| `POST /api/admin/categorias` | `{"nombre", "descripcion"?, "activo"?}` | `201 {"categoria": CategoriaAdmin}` |
| `GET /api/admin/categorias/{id}` | — | `200 {"categoria": CategoriaAdmin}` |
| `PATCH /api/admin/categorias/{id}` | Uno o más de `nombre`, `descripcion`, `activo` | `200 {"categoria": CategoriaAdmin}` |

Reglas: `nombre` 1–60 caracteres, único **sin distinguir mayúsculas** (`409 categoria_duplicada`); `descripcion` ≤ 1000 (`null` la borra). Desactivar una categoría oculta sus productos del catálogo sin modificarlos; al reactivarla reaparecen. Errores: `400 validacion` / `campo_no_permitido`, `404 categoria_no_encontrada`, `409 categoria_duplicada`.

### 11.2 Productos (RF-22, RF-23, RF-24, RF-26, RF-28)

**Objeto `ProductoAdmin`:**
```json
{"id_producto": 21, "id_categoria": 2, "categoria": "Guantes", "categoria_activa": true,
 "nombre": "Guantes Pista", "referencia": "GUA-PIS-001", "descripcion": null, "marca": "MotoAndes",
 "precio": "120000.50", "imagen": "https://cdn.ejemplo.com/guantes.jpg", "activo": true,
 "stock_total": 7, "cantidad_variantes": 2, "cantidad_variantes_activas": 2, "variantes_bajo_stock": 1,
 "visible_en_catalogo": true,
 "variantes": [VarianteAdmin]}          // solo en POST, GET /{id} y PATCH
```
**Objeto `VarianteAdmin`:** `{"id_variante", "id_producto", "talla", "color", "compatibilidad", "sku", "stock", "stock_minimo", "bajo_stock", "activo"}`.

| Método y ruta | Notas |
|---|---|
| `GET /api/admin/productos` | Parámetros: `busqueda` (nombre o referencia, parcial), `categoria` (id), `activo` (`true`/`false`), paginación. `200 {"productos": [ProductoAdmin sin variantes], "total_resultados", ...}`. Más recientes primero. |
| `POST /api/admin/productos` | RF-22. `201 {"producto": ProductoAdmin}`. Ver cuerpo abajo. |
| `GET /api/admin/productos/{id}` | `200 {"producto": ProductoAdmin}` con **todas** las variantes (activas e inactivas). |
| `PATCH /api/admin/productos/{id}` | RF-23 editar; RF-24 `{"activo": false\|true}`; RF-26 `{"imagen": "https://..."}` o `{"imagen": null}`; RF-28 `{"precio": "99000.00"}`. Parcial: uno o más de `id_categoria`, `nombre`, `referencia`, `descripcion`, `marca`, `precio`, `imagen`, `activo`. `200 {"producto": ProductoAdmin}`. |

Cuerpo de creación:
```json
{"id_categoria": 2, "nombre": "Guantes Pista", "referencia": "gua-pis-001", "precio": "120000.50",
 "descripcion": "Cuero y kevlar", "marca": "MotoAndes", "imagen": "https://cdn.ejemplo.com/guantes.jpg",
 "activo": true,
 "variantes": [
   {"talla": "M", "color": "Negro", "sku": "GUA-PIS-001-M-NEG", "stock_minimo": 3, "stock_inicial": 10},
   {"talla": "L", "color": "Negro", "sku": "GUA-PIS-001-L-NEG"}
 ]}
```

| Campo | Regla |
|---|---|
| `id_categoria` | Obligatorio; debe existir (si no, `400 validacion`). |
| `nombre` | Obligatorio, 1–150. |
| `referencia` | Obligatoria, 1–50; se guarda en **MAYÚSCULAS**; solo `A-Z 0-9 . _ / -`. Única (`409 referencia_duplicada`). |
| `precio` | Obligatorio. Cadena decimal (recomendado, p. ej. `"120000.50"`) o número; ≥ 0, máx. 2 decimales, ≤ 999999999999.99. |
| `imagen` | Opcional. **Una** imagen por producto: URL absoluta `http(s)://` ≤ 500 (el archivo se aloja fuera de la API; alcance aprobado, §17). |
| `descripcion` ≤ 5000, `marca` ≤ 80 | Opcionales. |
| `variantes` | Opcional, 1–50 elementos. **Si se omite** se crea la **variante base** (sin talla/color/compatibilidad) con `sku` = referencia. Cada variante: `sku` obligatorio (MAYÚSCULAS, `A-Z 0-9 . _ / -`, ≤ 60, único → `409 sku_duplicado`), `talla` ≤ 20, `color` ≤ 40, `compatibilidad` ≤ 150, `stock_minimo` 0–1000000 (predeterminado 5), `stock_inicial` 0–1000000 (predeterminado 0), `activo`. Combinación talla/color/compatibilidad repetida → `409 variante_duplicada`. Errores de una variante: `detalles.campos["variantes[0].sku"]`. |
| Otros (`stock`, `id_producto`, …) | `400 campo_no_permitido`. |

- Todo se crea en **una transacción**: si falla una variante, no queda ni el producto ni las demás.
- **Stock inicial:** la variante nace con stock 0; si `stock_inicial > 0` se registra un movimiento `entrada` con motivo "Inventario inicial" y el administrador como responsable (el stock nunca cambia sin su movimiento).
- **Precio (RF-28):** cambiarlo no altera pedidos anteriores (`detalle_pedido.precio_unitario` es histórico). Los carritos abiertos muestran el precio nuevo.
- **Desactivar (RF-24):** el producto sale del catálogo (`GET /api/productos/{id}` → 404), no se puede agregar al carrito (`409 producto_no_disponible`) y en carritos abiertos aparece con `motivo_no_disponible: "producto_inactivo"`. Pedidos y movimientos se conservan.

### 11.3 Variantes (RF-27)

| Método y ruta | Cuerpo | Respuesta |
|---|---|---|
| `POST /api/admin/productos/{id}/variantes` | Igual que un elemento de `variantes` (incluye `stock_inicial`) | `201 {"variante": VarianteAdmin}` |
| `PATCH /api/admin/variantes/{id}` | Uno o más de `talla`, `color`, `compatibilidad`, `sku`, `stock_minimo`, `activo` | `200 {"variante": VarianteAdmin}` |

`stock` **no** es editable (`400 campo_no_permitido`): use `POST /api/inventario/movimientos` (§12). `stock_minimo` es el **umbral de stock bajo** de RF-34. Una variante inactiva no se puede agregar al carrito ni vender. Errores: `404 producto_no_encontrado` / `variante_no_encontrada`, `409 sku_duplicado` / `variante_duplicada`.

## 12. Inventario (RF-29, RF-30, RF-31, RF-34) — Implementado

Roles: `empleado`, `administrador`. Cliente → `403`.

**Objeto `Existencia`:**
```json
{"id_variante": 4, "id_producto": 2, "nombre": "Casco abatible Urbano Pro", "referencia": "CAS-ABA-002",
 "categoria": "Cascos", "id_categoria": 1, "sku": "CAS-ABA-002-M-BLA", "talla": "M", "color": "Blanco",
 "compatibilidad": null, "stock": 3, "stock_minimo": 5, "bajo_stock": true, "faltante": 2,
 "variante_activa": true, "producto_activo": true, "categoria_activa": true}
```

| Método y ruta | Notas |
|---|---|
| `GET /api/inventario` | Existencias actuales por variante. Parámetros: `busqueda` (nombre, referencia o SKU), `categoria`, `incluir_inactivas` (`false` por defecto), paginación. `200 {"variantes": [Existencia], "total_resultados", ...}`. |
| `GET /api/inventario/stock-bajo` | **RF-34**: variantes activas de productos activos con `stock < stock_minimo`, las de mayor `faltante` primero. Mismos parámetros. |
| `GET /api/inventario/variantes/{id}` | `200 {"variante": Existencia}` (activa o no). |
| `GET /api/inventario/movimientos` | Kárdex (todos los movimientos, recientes primero). Filtros: `busqueda` (producto, referencia o SKU, parcial), `id_variante`, `tipo` (`entrada`/`salida`/`ajuste`), `id_pedido`, `desde`/`hasta`, paginación. `200 {"movimientos": [Movimiento], "total_resultados", ...}`. |
| `GET /api/inventario/movimientos/{id}` | `200 {"movimiento": Movimiento}`; `404 movimiento_no_encontrado`. |
| `PATCH /api/inventario/movimientos/{id}` | Solo **administrador**. `{"activo": bool}`: archiva o restaura (marca administrativa). **No cambia el stock** y el movimiento sigue en el kárdex. |
| `POST /api/inventario/movimientos` | **RF-29/RF-30/RF-31**. `201 {"movimiento": Movimiento, "existencia": Existencia}`. |

**Objeto `Movimiento`:**
```json
{"id_movimiento": 41, "fecha": "2026-12-12T16:20:00+00:00", "tipo": "entrada", "cantidad": 10,
 "stock_anterior": 5, "stock_nuevo": 15, "motivo": "Compra a proveedor", "activo": true, "id_pedido": null,
 "id_variante": 2, "sku": "CAS-INT-001-M-NEG", "talla": "M", "color": "Negro mate", "compatibilidad": null,
 "id_producto": 1, "producto": "Casco integral Ruta X1", "referencia": "CAS-INT-001",
 "usuario": {"id_usuario": 2, "nombre": "Eva Empleado", "rol": "empleado"}}
```

Cuerpo del registro:
```json
{"id_variante": 2, "tipo": "entrada", "cantidad": 10, "motivo": "Compra a proveedor"}
```

| Campo | Regla |
|---|---|
| `id_variante` | Obligatorio; inexistente → `404 variante_no_encontrada`. |
| `tipo` | `entrada` (suma), `salida` (resta) o `ajuste` (corrección por conteo). Los tres los registran empleado y administrador (HU-18, HU-19). |
| `cantidad` | Entero JSON. `entrada`/`salida`: 1–1000000. `ajuste`: **diferencia con signo** entre −1000000 y 1000000, distinta de 0 (`+3` suma, `-2` resta). Cadenas, decimales o booleanos → `400`. |
| `motivo` | Obligatorio, 1–255 caracteres. |
| Otros (`stock`, `stock_nuevo`, `id_usuario`, …) | `400 campo_no_permitido`. |

Reglas: el responsable es el usuario del token y la fecha la pone PostgreSQL. `UPDATE` del stock e `INSERT` del movimiento van en **la misma sentencia y transacción**; `stock_anterior`/`stock_nuevo` salen del propio `UPDATE ... RETURNING` (correctos aunque dos empleados operen a la vez). Si el resultado fuera negativo → `409 stock_insuficiente` con `detalles.stock_disponible` y **no se modifica nada**. La bitácora es inmutable: un error se corrige con un nuevo `ajuste`.

## 13. Gestión de pedidos (RF-32, RF-33) — Implementado

Roles: `empleado`, `administrador`. Cliente → `403`.

### `GET /api/gestion/pedidos` — Pedidos recibidos (RF-32)

Parámetros: `estado`, `desde`/`hasta`, `busqueda` (número de pedido exacto, o nombre/correo del cliente, parcial), paginación y, solo para el administrador, `archivo` = `vigentes` (por defecto), `archivados` o `todos` (al empleado se le responde siempre `vigentes`). Más recientes primero.

```json
200 {"pedidos": [
  {"id_pedido": 15, "fecha": "...", "estado": "pendiente", "fecha_actualizacion": "...",
   "municipio_entrega": "Tuluá", "departamento_entrega": "Valle del Cauca",
   "cantidad_items": 2, "cantidad_unidades": 3, "subtotal": "900000.00", "total": "900000.00",
   "cliente": {"id_usuario": 7, "nombre": "Ana", "apellido": "Pérez", "correo": "ana@ejemplo.com", "telefono": null}}
 ], "total_resultados": 1, "pagina": 1, "por_pagina": 12, "total_paginas": 1}
```

### `GET /api/gestion/pedidos/{id}` — Detalle y verificación (RF-32, RF-33)

`200 {"pedido": Pedido}` con el formato de §9 más:
- `cliente` (como arriba), `id_usuario_actualizacion` y `actualizado_por` (`{"id_usuario", "nombre", "rol"}`; `null` si no ha cambiado desde el registro): responsable del **último** cambio. El cliente no recibe estos campos (§9),
- `activo`, `editable`, `archivable` y `direcciones_cliente` (direcciones activas del cliente, solo si es editable),
- `transiciones_permitidas`: estados a los que puede pasar ahora (p. ej. `["confirmado", "cancelado"]`),
- en cada línea de `detalles`: `stock_actual` y `variante_activa` (**verificación informativa**: el stock del pedido ya se descontó al registrarlo).

Errores: `404 pedido_no_encontrado`.

### `PATCH /api/gestion/pedidos/{id}/estado` — Confirmar y actualizar el estado (RF-33)

```json
{"estado": "confirmado"}
```

```
pendiente ──► confirmado ──► en_preparacion ──► enviado ──► entregado
    │              │                │
    └──────────────┴────────────────┴──► cancelado
```

- Solo se aceptan las transiciones del diagrama; cualquier otra → `409 transicion_no_permitida` con `detalles.estado_actual` y `detalles.transiciones_permitidas`. `enviado` ya no se puede cancelar; `entregado` y `cancelado` son finales.
- Confirmar y avanzar **no** tocan el inventario. **Cancelar devuelve el stock** de cada línea con movimientos `entrada` asociados al pedido, en la misma transacción que el cambio de estado.
- Se registran `fecha_actualizacion` e `id_usuario_actualizacion` (quien hizo el cambio). Solo se conserva el último cambio: corregir la entrega o archivar también los actualiza.
- Concurrencia: el pedido se bloquea (`FOR NO KEY UPDATE`), la transición se valida con el estado leído **bajo el bloqueo** y el `UPDATE` es condicional sobre ese estado. Dos cambios simultáneos se aplican uno tras otro: el segundo se evalúa contra el estado que dejó el primero (p. ej. confirmar y cancelar a la vez termina siempre en `cancelado`; si la cancelación llega primero, la confirmación recibe `409`). Una cancelación doble nunca devuelve stock dos veces (transición condicional + `UNIQUE (id_pedido, id_variante, tipo)`).

`200 {"pedido": Pedido}` (vista de gestión, ya actualizada). Errores: `400 validacion` (estado desconocido), `400 campo_no_permitido`, `404`, `409 transicion_no_permitida`, `409 pedido_archivado`.

### `PATCH /api/gestion/pedidos/{id}` — Corregir la entrega

Roles: `empleado`, `administrador`. `{"observaciones"?: string|null, "id_direccion"?: int}` (al menos uno). Solo con el pedido `pendiente` o `confirmado`; `id_direccion` debe ser una dirección **activa del cliente del pedido** y se copia al pedido. No cambia estado, importes, líneas ni inventario. Registra responsable y fecha. Errores: `400 validacion`, `404`, `409 pedido_no_editable`, `409 pedido_archivado`.

### `PATCH /api/gestion/pedidos/{id}/archivo` — Archivar o restaurar

Rol: `administrador`. `{"activo": bool}`. Solo se archivan pedidos `entregado` o `cancelado` (`409 pedido_no_archivable`). Un pedido archivado (con sus líneas) sale de la bandeja y del historial del cliente, pero no se borra ni cambia estado, importes o stock. Registra responsable y fecha.

### `GET /api/admin/detalles-pedido` y `GET /api/admin/detalles-pedido/{id}` — Líneas de pedido

Rol: `administrador`. Listado general (filtros `id_pedido`, `id_producto`, `activo`, paginación; clave `detalles`) y consulta por id (clave `detalle`). Las líneas son inmutables: conservan el precio histórico (RF-19) y solo se archivan con su pedido.

## 14. Reportes, estadísticas, PDF y correo (RF-34, RF-35) — Implementado

Rol: **`administrador`**. Datos reales de PostgreSQL: sin registros, los totales son `0`/`"0.00"` y las listas `[]` (nunca datos ficticios).

Parámetros comunes: `desde`, `hasta` (`AAAA-MM-DD`, inclusive, hora de Colombia). Sin fechas: **últimos 30 días** hasta hoy. Solo `desde`: hasta hoy. Solo `hasta`: los 30 días que terminan en esa fecha. Rango máximo **731 días**; `desde > hasta` o formato inválido → `400 parametro_invalido` con `detalles.parametro`. "Ventas" = pedidos **no cancelados**. Todas las respuestas incluyen `"rango": {"desde", "hasta"}`.

| Método y ruta | Respuesta (además de `rango`) | Gráfico sugerido |
|---|---|---|
| `GET /api/reportes/resumen-pedidos` | **RF-35.** `totales` (`total_pedidos`, `pedidos_validos`, `pedidos_cancelados`, `pedidos_entregados`, `ventas_total`, `ticket_promedio`, `unidades_vendidas`, `clientes_distintos`), `por_estado` (los 6 estados, en orden, con `cantidad` y `total`), `serie_diaria` (`[{periodo, pedidos, ingresos}]`, un elemento por día, días sin ventas en 0). | Tarjetas KPI + barras por estado + línea |
| `GET /api/reportes/pedidos-por-estado` | `por_estado` | Dona / barras |
| `GET /api/reportes/ventas?agrupacion=dia\|semana\|mes` | `ventas_total`, `pedidos_validos`, `ticket_promedio`, `serie` (`periodo` = inicio del día/semana (lunes)/mes) | Línea o área |
| `GET /api/reportes/productos-mas-vendidos?limite=10` | `productos`: `[{id_producto, nombre, referencia, categoria, unidades, ingresos, pedidos}]` (`limite` 1–50) | Barras horizontales |
| `GET /api/reportes/ventas-por-categoria` | `categorias`: `[{id_categoria, categoria, unidades, ingresos}]` | Dona |
| `GET /api/reportes/clientes-frecuentes?limite=10` | `clientes`: `[{id_usuario, nombre, correo, pedidos, total_comprado}]` | Tabla / barras |
| `GET /api/reportes/inventario` | Sin fechas (existencias actuales). `totales` (`unidades`, `variantes`, `variantes_bajo_stock`, `variantes_agotadas`, `valor_inventario` = Σ stock × precio vigente) y `por_categoria` (categorías activas: `productos`, `variantes`, `unidades`, `valor_inventario`, `variantes_bajo_stock`, `variantes_agotadas`). | Barras apiladas |
| `GET /api/reportes/movimientos-inventario` | `por_tipo` (`entrada`, `salida`, `ajuste` con `movimientos`, `unidades` y, en ajuste, `ajuste_neto`) y `serie_diaria` (`[{fecha, entradas, salidas}]`). | Barras agrupadas |

Importes como cadena decimal (§1): para graficar, `Number(valor)`.

### `GET /api/reportes/{tipo}/pdf` — Informe PDF

`tipo`: `pedidos` (resumen RF-35, pedidos por estado y detalle de hasta 500 pedidos), `ventas` (resumen, productos más vendidos, ventas por categoría y por día) o `inventario` (existencias por categoría, variantes con stock bajo y movimientos del periodo). Acepta `desde`/`hasta`.

Responde `200` con `Content-Type: application/pdf` y `Content-Disposition: attachment; filename="fullbikers-ventas-2026-11-13-a-2026-12-12.pdf"` (cabecera expuesta por CORS). Tipo desconocido → `400 parametro_invalido`.

En React (el token va en la cabecera, por eso no sirve un `<a href>` directo):
```js
const r = await fetch(`${API}/reportes/ventas/pdf?desde=2026-12-01&hasta=2026-12-12`,
                      { headers: { Authorization: `Bearer ${token}` } });
const url = URL.createObjectURL(await r.blob());   // luego <a download> y URL.revokeObjectURL
```

### `GET /api/reportes/correo-destino` — Destinatario de los informes (solo lectura)

```json
200 {"destinatario": "informes@ejemplo.com", "configurado": true}
```
`destinatario`: valor de `MAIL_TO` (o `null`). `configurado`: `true` solo si existen `RESEND_API_KEY`, `MAIL_FROM` y `MAIL_TO`. El frontend lo muestra antes de confirmar el envío; no puede cambiarse por la API.

### `POST /api/reportes/enviar` — Enviar un informe PDF por correo

```json
{"tipo": "inventario", "desde": "2026-12-01", "hasta": "2026-12-12"}
```
`tipo` obligatorio; `desde`/`hasta` opcionales (mismas reglas). El informe se envía **siempre al destinatario configurado en `MAIL_TO`**; si el cuerpo incluye `destinatario` (aceptado por compatibilidad), se ignora. Genera el mismo PDF y lo envía como adjunto (Base64) mediante la **API HTTP de Resend** (HTTPS, compatible con el plan gratuito de Render).

```json
200 {"enviado": true, "destinatario": "informes@ejemplo.com", "tipo": "inventario",
     "archivo": "fullbikers-inventario-2026-12-01-a-2026-12-12.pdf",
     "rango": {"desde": "2026-12-01", "hasta": "2026-12-12"}}
```
Errores: `400 validacion` (`tipo`), `400 campo_no_permitido`, `400 parametro_invalido` (fechas), `503 correo_no_configurado` (falta `RESEND_API_KEY`, `MAIL_FROM` o `MAIL_TO`; no se genera el PDF), `502 correo_no_enviado` (con `detalles.motivo`). Configuración: `RESEND_API_KEY`, `MAIL_FROM`, `MAIL_TO`, `MAIL_TIMEOUT` (backend/README.md §5 y §5.1).

## 15. Administración de usuarios — Implementado

Rol: **`administrador`**. Permite crear empleados (el registro público solo crea clientes) y gestionar roles. **Objeto `UsuarioAdmin`:** el de §4 más `activo` y `fecha_registro`. Nunca incluye contraseñas ni hashes.

| Método y ruta | Notas |
|---|---|
| `GET /api/admin/usuarios` | Filtros: `rol`, `activo`, `busqueda` (nombre o correo), paginación. `200 {"usuarios": [UsuarioAdmin], "total_resultados", ...}` |
| `POST /api/admin/usuarios` | `{"nombre", "apellido", "correo", "contrasena", "telefono"?, "rol"}` con las reglas del registro (§4) y `rol` ∈ `cliente`, `empleado`, `administrador`. `201 {"usuario": UsuarioAdmin}`. `409 correo_ya_registrado`. |
| `GET /api/admin/usuarios/{id}` | `200 {"usuario": UsuarioAdmin}`; `404 usuario_no_encontrado`. |
| `PATCH /api/admin/usuarios/{id}` | `{"nombre"?, "apellido"?, "correo"?, "telefono"?, "rol"?, "activo"?}` (datos con las reglas de §6; `409 correo_ya_registrado`). Desactivar tiene efecto **inmediato** (la siguiente petición del usuario recibe `401`) y su carrito abierto pasa a `abandonado`. Sobre sí mismo → `409 operacion_sobre_si_mismo`. |

### 15.2 Direcciones de cualquier usuario

Rol: **`administrador`**. Objeto `Direccion` (§7) más `id_usuario`, `activo` y `usuario` (`{id_usuario, nombre, apellido, correo, rol, activo}`).

| Método y ruta | Notas |
|---|---|
| `GET /api/admin/direcciones` | Activas e inactivas. Filtros: `id_usuario`, `activo`, `busqueda` (dirección, municipio o usuario), paginación. Clave `direcciones`. |
| `GET /api/admin/direcciones/{id}` | `200 {"direccion": ...}`; `404 direccion_no_encontrada`. |
| `POST /api/admin/usuarios/{id}/direcciones` | Mismos campos y reglas de §7. `201`; `404 usuario_no_encontrado`. |
| `PATCH /api/admin/direcciones/{id}` | Campos de §7 o `{"activo": bool}`. Una inactiva no se edita (`409 direccion_inactiva`): primero se reactiva, y queda no principal. Nunca `DELETE`. Los pedidos anteriores no cambian. |

### 15.3 Carritos y líneas de carrito

Rol: **`administrador`**, solo consulta y archivado: los artículos los cambia cada cliente en su carrito (§8).

| Método y ruta | Notas |
|---|---|
| `GET /api/admin/carritos` | Filtros: `estado` (`abierto`, `convertido`, `abandonado`), `activo`, `busqueda` (usuario), paginación. Clave `carritos`. |
| `GET /api/admin/carritos/{id}` | `200 {"carrito": {..., "usuario", "detalles": [...]}}`, incluidas las líneas retiradas. |
| `PATCH /api/admin/carritos/{id}` | `{"activo": bool}`. Un carrito abierto no se archiva: `409 carrito_abierto`. |
| `GET /api/admin/detalles-carrito` | Filtros: `id_carrito`, `activo`, paginación. Clave `detalles`. |
| `GET /api/admin/detalles-carrito/{id}` | `200 {"detalle": ...}`; `404 detalle_no_encontrado`. |

### 15.4 Consulta por clave primaria y listado general de todas las entidades

| Entidad | Listado general | Por clave primaria | Crear | Editar | Borrado lógico |
|---|---|---|---|---|---|
| `usuario` | `/admin/usuarios` | `/admin/usuarios/{id}` | `POST /admin/usuarios`, registro | `PATCH` | `PATCH activo` |
| `direccion` | `/admin/direcciones` | `/admin/direcciones/{id}` | `POST /admin/usuarios/{id}/direcciones` | `PATCH` | `PATCH activo` |
| `categoria` | `/admin/categorias` | `/admin/categorias/{id}` | `POST` | `PATCH` | `PATCH activo` |
| `producto` | `/admin/productos` | `/admin/productos/{id}` | `POST` | `PATCH` | `PATCH activo` |
| `variante_producto` | `/inventario?incluir_inactivas=true` | `/inventario/variantes/{id}` | `POST /admin/productos/{id}/variantes` | `PATCH /admin/variantes/{id}` | `PATCH activo` |
| `carrito` | `/admin/carritos` | `/admin/carritos/{id}` | Automático al agregar el primer artículo | Estado: al confirmar el pedido | `PATCH activo` |
| `detalle_carrito` | `/admin/detalles-carrito` | `/admin/detalles-carrito/{id}` | `POST /carrito/items` | `PATCH /carrito/items/{id}` | `DELETE /carrito/items/{id}` (lógico) |
| `pedido` | `/gestion/pedidos?archivo=todos` | `/gestion/pedidos/{id}` | `POST /pedidos` | `PATCH` entrega y estado | `PATCH /archivo` |
| `detalle_pedido` | `/admin/detalles-pedido` | `/admin/detalles-pedido/{id}` | Al registrar el pedido | Inmutable (RF-19) | Con su pedido |
| `movimiento_inventario` | `/inventario/movimientos` | `/inventario/movimientos/{id}` | `POST` | Inmutable: se corrige con un ajuste | `PATCH activo` |

## 16. Trazabilidad de requerimientos

| RF | Endpoint(s) | Sección |
|---|---|---|
| RF-01, RF-02 | `GET /api/principal`, `GET /api/productos` | §5 |
| RF-03, RF-04 | `GET /api/productos?busqueda=&categoria=` | §5 |
| RF-05 | `GET /api/productos/{id}` | §5 |
| RF-06, RF-07 | `POST /api/auth/register` | §4 |
| RF-08, RF-09 | `POST /api/auth/login`, `POST /api/auth/logout` | §4 |
| RF-10 | `GET /api/auth/me`, `PATCH /api/perfil` | §6 |
| RF-11 | `/api/direcciones` (CRUD + `{"principal": true}`) | §7 |
| RF-12 a RF-15 | `/api/carrito`, `/api/carrito/items` | §8 |
| RF-16 a RF-19 | `POST /api/pedidos`, `GET /api/pedidos/{id}` | §9 |
| RF-20, RF-21 | `GET /api/pedidos`, `GET /api/pedidos/{id}` | §10 |
| RF-22, RF-23, RF-24, RF-26, RF-28 | `POST/GET/PATCH /api/admin/productos` | §11.2 |
| RF-25 | `/api/admin/categorias` | §11.1 |
| RF-27 | `POST /api/admin/productos/{id}/variantes`, `PATCH /api/admin/variantes/{id}` | §11.3 |
| RF-29, RF-30, RF-31 | `POST /api/inventario/movimientos`, `GET /api/inventario`, `GET /api/inventario/movimientos` | §12 |
| RF-32, RF-33 | `/api/gestion/pedidos` (incluye la cancelación operativa) | §13 |
| RF-34 | `GET /api/inventario/stock-bajo`, `PATCH /api/admin/variantes/{id}` (`stock_minimo`) | §12, §11.3 |
| RF-35 | `GET /api/reportes/resumen-pedidos`, `GET /api/reportes/pedidos/pdf` | §14 |

**Consultas adicionales de utilidad para el negocio (más allá del CRUD y de las consultas por clave primaria):** (1) historial de pedidos del cliente filtrado por estado; (2) bandeja de pedidos por estado, fecha y cliente; (3) pedidos por estado; (4) ventas por día/semana/mes; (5) ticket promedio y totales del periodo; (6) productos más vendidos; (7) ventas por categoría; (8) clientes frecuentes; (9) existencias por categoría y valor del inventario; (10) variantes con stock bajo ordenadas por faltante; (11) kárdex filtrable por variante, tipo, pedido y fechas; (12) movimientos por tipo y serie diaria de entradas/salidas; (13) búsqueda administrativa de productos activos/inactivos; (14) búsqueda de usuarios por rol y estado.

## 17. Decisiones de alcance y notas para el despliegue

- **Imágenes (RF-26) — alcance aprobado:** **una sola imagen por producto**, guardada como URL en `producto.imagen` y administrada con `POST`/`PATCH /api/admin/productos`. No forma parte del alcance una galería de varias imágenes (sin tablas ni migraciones adicionales). La API no aloja archivos: la imagen se publica en un servicio externo y se registra su URL.
- **Cancelación de pedidos — alcance aprobado:** solo operativa, por empleado o administrador (§13). No existe cancelación directa por el cliente (no está en las HU ni en los RF).
- **Correo:** se envía con la API HTTP de **Resend** (HTTPS, puerto 443). El plan gratuito de Render bloquea SMTP (puertos 25, 465 y 587, https://render.com/changelog/free-web-services-will-no-longer-allow-outbound-traffic-to-smtp-ports), pero no HTTPS. Plan gratuito de Resend: 100 correos/día y 3000/mes; 10 solicitudes/s. Sin dominio verificado (remitente `onboarding@resend.dev`) solo se puede enviar al correo del dueño de la cuenta de Resend (backend/README.md §5.1).
- **Fechas de reportes:** se interpretan en hora de Colombia (UTC−5, sin horario de verano).
- **Limitaciones conocidas:**
  - El pedido guarda solo su último cambio (`fecha_actualizacion`, `id_usuario_actualizacion`): estado, corrección de la entrega o archivado. No hay historial (decisión D5 de `database/README.md`).
  - El servidor no revoca tokens: tras `logout`, un token copiado vale hasta cumplir 60 minutos (§4). Desactivar la cuenta sí lo bloquea de inmediato.
  - El catálogo abierto en el navegador se refresca cada 20 segundos, no por notificación del servidor. El precio y la disponibilidad se validan de nuevo al registrar el pedido.
  - Sin `RESEND_API_KEY` y remitente, el envío de informes responde `503 correo_no_configurado`; la descarga del PDF no se afecta.
- **Detalle de pedidos:** nombre, referencia y características se leen del producto **actual** (§9).

## 18. Cambios para el frontend (React)

No se modificó ningún contrato existente: todo lo que hoy usa `frontend/src/api/endpoints.js` funciona igual. Para completar la integración:

1. **`endpoints.js`:** agregar `pedidosApi.listar({estado, pagina, por_pagina})`; nuevos módulos `adminCatalogoApi`, `adminUsuariosApi`, `inventarioApi`, `gestionPedidosApi` y `reportesApi` con las rutas de §11 a §15.
2. **Cliente:** página "Mis pedidos" (`GET /pedidos`, con estado y paginación). Sin botón de cancelar: la cancelación es operativa (empleado/administrador). Ya no hace falta el aviso de "historial pendiente" ante `409 carrito_vacio` (§9).
3. **Rutas por rol** (`utils/roles.js`): `puedeGestionar = tieneRol(usuario, EMPLEADO)` para `/gestion/pedidos` e `/inventario`; `esAdministrador` para `/admin/*` y `/reportes`. La API vuelve a verificar cada permiso.
4. **Empleado:** bandeja de pedidos con filtros, detalle con `transiciones_permitidas` (un botón por transición) y verificación `stock_actual`; inventario con stock bajo y formulario de entrada, salida y ajuste.
5. **Administrador:** CRUD de categorías y productos (con variantes y `stock_inicial`), edición de precio, imagen (URL) y `activo`; alta de empleados; panel de reportes con gráficos (§14) y botones "Descargar PDF" (con `fetch` + `blob`) y "Enviar por correo".
6. **Cliente HTTP (`api/client.js`):** para el PDF, leer la respuesta como `blob` en lugar de JSON. Mostrar `correo_no_configurado` (503) y `correo_no_enviado` (502) como avisos, sin cerrar la sesión.
