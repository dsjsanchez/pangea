# Especificación de implementación — Backend e-commerce
**Brief para agente de programación | MVP | Ecuador | v1.0**
## 1. Misión y alcance
Actúa como ingeniero backend senior. Construye un backend funcional, seguro, probado y ejecutable localmente para una tienda de productos propios y productos de supermercados (Supermaxi y Mi Comisariato como fuentes candidatas). El catálogo objetivo es de aproximadamente 48.000 productos con actualización diaria. La API servirá a una web responsive y a una futura app móvil. Entrega Django Admin para operación interna; no construyas el frontend comercial ni la app móvil.
El MVP incluye usuarios, direcciones, catálogo, ofertas por comercio, inventario propio, carrito, checkout, pedidos, pagos, delivery básico, administración e importación de catálogo. No incluye marketplace de vendedores autónomos, despacho avanzado, facturación electrónica ni optimización de rutas, salvo aprobación posterior.
## 2. Decisiones técnicas
- Python 3.12+ y Django LTS compatible (preferir 5.2), Django REST Framework, PostgreSQL, Redis, Celery y Celery Beat. Fijar versiones compatibles en el lockfile.
- Django ORM y migraciones nativas; drf-spectacular para OpenAPI; JWT con Simple JWT, rotación de refresh y revocación; Django Admin con sesiones y CSRF.
- Docker Compose: web, postgres, redis, worker y beat (una sola instancia de beat); Gunicorn para producción. Almacenamiento S3 compatible configurable, local para desarrollo.
- Monolito modular; no microservicios, Kubernetes ni Elasticsearch. Scrapy para fuentes autorizadas; Playwright solo cuando sea imprescindible y permitido. Workers separados de la API.
- Usar UTC para persistencia, America/Guayaquil para presentación y horario de importación; USD, Decimal y nunca float para dinero. Configurar impuestos, tarifas y políticas; no asumir tasas legales.
## 3. Instrucciones al agente
Inspecciona primero el repositorio y conserva código existente útil. Si está vacío, inicialízalo. Implementa por fases con migraciones, tests y documentación en cada fase. No entregues únicamente scaffolding ni pseudocódigo. No inventes credenciales, contratos de terceros ni selectores de supermercados. Usa adaptadores simulados claramente identificados donde falte acceso real. Registra supuestos y bloqueos en DECISIONS.md; no realices operaciones externas reales sin autorización. Mantén API versionada /api/v1/ y nombres de código en inglés.
# 4. Arquitectura y modelo de datos
## Organización del repositorio
config/ (settings base, local, production, urls, celery); apps/ (accounts, catalog, inventory, carts, orders, payments, delivery, integrations, common); tests/; docker/; docs/; manage.py; compose.yaml; .env.example; README.md; pyproject.toml y lockfile.
Cada app contiene models, serializers, views, urls, admin, services, tasks y tests cuando aplique. La lógica transaccional vive en services; serializers validan entradas; vistas orquestan; no poner lógica crítica en signals. No crear repositorios genéricos redundantes sobre Django ORM.
## Entidades y restricciones
- User: email único normalizado, contraseña hasheada, nombre, teléfono, activo. Modelo custom desde la primera migración. Address: propietario, dirección, ciudad, referencia, coordenadas opcionales.
- Store: nombre, tipo OWN/EXTERNAL, estado. Category: jerarquía opcional, slug único. Product: nombre, marca, descripción, SKU interno único, código de barras opcional, unidad, imagen y estado.
- Offer: producto, comercio, ID externo, precio USD, disponibilidad (AVAILABLE/UNAVAILABLE/UNKNOWN), URL de origen, last_seen_at, updated_at. Restricción única (store, external_id); índice por producto/comercio. No fusionar productos por nombre sin revisión; permitir ofertas sin correspondencia mediante producto provisional.
- Inventory: oferta propia, stock_on_hand, reserved; restricciones no negativas y reserved <= stock_on_hand. No simular stock físico para productos externos. PriceHistory: oferta, precio anterior/nuevo, fecha y origen.
- Cart y CartItem: usuario, oferta, cantidad positiva; un carrito activo por usuario, una línea por oferta. Order: usuario, dirección snapshot, estado, moneda, subtotal, impuestos, delivery, total, timestamps y clave de idempotencia por usuario.
- OrderItem: snapshot de producto, comercio, unidad, cantidad, precio e impuestos. PaymentAttempt: pedido, proveedor, referencia única, monto, estado y metadatos sanitizados. PaymentEvent: identificador único del proveedor y resultado de procesamiento.
- Delivery: pedido, responsable opcional, estado, tarifa, fechas. ImportRun: fuente, estado, métricas, inicio/fin, error resumido. AuditLog: actor, acción, entidad y fecha sin datos sensibles innecesarios.
## Integridad y concurrencia
Usar transaction.atomic y select_for_update para inventario y checkout; restricciones e índices en BD. Guardar snapshots inmutables de precios y direcciones. Encolar tareas tras commit. Implementar recuperación/reconciliación de tareas críticas y reintentos idempotentes. Evitar N+1 mediante select_related/prefetch_related y paginación.
# 5. Contrato API y permisos
Todas las rutas usan /api/v1/. JSON, errores consistentes con code, message, details; fechas ISO 8601; montos como cadenas decimales. Paginación por defecto 25, máximo 100. OpenAPI debe reflejar entradas, salidas y errores.
## Rutas mínimas
- Auth: POST /auth/register/, /auth/login/, /auth/refresh/, /auth/logout/, /auth/password-reset/ y /auth/password-reset/confirm/. GET/PATCH /me/. CRUD /addresses/ (solo propietario).
- Catálogo público: GET /categories/, /stores/, /products/, /products/{id}/, /products/{id}/offers/. Filtros por búsqueda, categoría, comercio, rango de precio y disponibilidad; orden estable.
- Carrito autenticado: GET /cart/; POST /cart/items/; PATCH/DELETE /cart/items/{id}/. Validar oferta y cantidad. No confiar en precios enviados por cliente.
- Checkout: POST /checkout/quote/ para recalcular precios y entrega; POST /orders/ con Idempotency-Key y confirmación de cotización. GET /orders/ y /orders/{id}/; POST /orders/{id}/cancel/ sujeto al estado.
- Pagos: POST /orders/{id}/payments/; GET /orders/{id}/payments/; POST /webhooks/payments/{provider}/. Validar autenticidad del webhook y reconciliar con el proveedor según contrato real.
- Delivery: GET /orders/{id}/delivery/; operaciones internas de asignación y cambio de estado en admin. Exponer API de repartidor solo si se confirma ese rol.
- Operación: Django Admin /admin/; GET /health/live/ y /health/ready/. OpenAPI /api/schema/ y Swagger /api/docs/ (restringidos en producción si corresponde).
## Roles
Cliente: solo recursos propios y catálogo público. Operador: catálogo, inventario y pedidos conforme a permisos. Administrador: permisos explícitos de gestión; superusuario reservado para mantenimiento. Repartidor: opcional, únicamente entregas asignadas. Aplicar filtros de propietario y permisos por objeto; nunca confiar en IDs enviados por el cliente.
## Reglas de respuesta
201 para creación, 400 para validación, 401/403 para autenticación/permisos, 404 para recursos no accesibles, 409 para stock, cotización vencida o conflicto de idempotencia, 429 para límites. Una misma clave con cuerpo distinto debe rechazarse. Una misma solicitud repetida debe devolver el pedido existente.
# 6. Checkout, pagos y delivery
## Flujo de compra
1. El cliente agrega ofertas al carrito. El servidor calcula una cotización con vigencia configurable, disponibilidad, impuestos y tarifa de entrega.
2. Al confirmar, revalidar precios y stock; si cambian, devolver conflicto y nueva cotización. Reservar inventario propio atómicamente y crear pedido pendiente de pago. Para externos, informar que la disponibilidad no está garantizada y aplicar política configurable de confirmación.
3. Crear intento de pago idempotente. No marcar pagado por retorno del navegador; hacerlo solo después de confirmación auténtica del proveedor. Si hay fallo o expiración, liberar reservas de forma segura; si llega pago tardío, reconciliar y escalar a revisión, no duplicar pedido.
4. Tras pago confirmado, convertir reserva en salida de inventario propio según política definida, iniciar preparación y asignar entrega. Conservar historial de cambios. Cancelaciones y devoluciones deben aplicar compensaciones explícitas y auditables.
## Estados y reglas
Pedido: PENDING_PAYMENT → PAID → PREPARING → OUT_FOR_DELIVERY → DELIVERED. CANCELLED y PAYMENT_REVIEW son estados alternativos controlados. Pago: CREATED → PENDING → SUCCEEDED/FAILED/EXPIRED; REFUNDED cuando se confirme devolución real. Delivery: PENDING → ASSIGNED → PICKED_UP → DELIVERED, con FAILED/CANCELLED según transición. Validar transiciones en servicios y registrar actor. No permitir cancelación automática de pedidos ya pagados sin política de devolución.
## Datafast
Crear interfaz PaymentProvider (create_payment, verify_event, get_status, refund si soportado). Implementar FakePaymentProvider para pruebas locales y adaptador Datafast solo con documentación oficial, credenciales sandbox y homologación disponibles. Si el cliente comienza con enlace de pago, soportarlo únicamente con reconciliación verificable. No almacenar PAN, CVV ni secretos en logs. Verificar importe, moneda, referencia y autenticidad antes de confirmar. Reintentos no deben generar cobros dobles.
## Delivery básico
Tarifa configurable por zona o fija, dirección validada y estado visible para el cliente. El operador puede asignar responsable, actualizar estados y registrar incidencias. El modelo de repartidor como cliente/usuario que compra en supermercados requiere confirmación del flujo comercial; no asumir contratos, comisiones ni liquidaciones automáticas.
# 7. Catálogo e importación diaria
Construir una interfaz SourceAdapter con fetch/parse/normalize y una fuente fixture reproducible. Activar fuentes reales solo con autorización, revisión de términos, límites de acceso y documentación disponible. Preferir API, feed o archivo autorizado. No evadir controles de acceso, CAPTCHA ni bloqueos. No descargar imágenes de terceros sin derecho de uso.
- Programar un job diario configurable (propuesta: 03:00 Ecuador) por fuente. Usar lock por comercio con expiración/renovación y reintentos acotados con backoff; evitar ejecuciones duplicadas.
- Procesar por páginas y lotes (p. ej., 500 registros), normalizar monedas, unidades, IDs, categorías y precios; validar antes de persistir. Usar upsert por (store, external_id) y registrar cambios de precio solo cuando ocurran.
- Guardar métricas: encontrados, válidos, creados, actualizados, sin cambios, rechazados y duración. Si una corrida es incompleta o presenta caída anómala, no desactivar masivamente ofertas; emitir alerta y conservar última versión válida.
- Solo marcar ofertas ausentes tras una corrida completa y conforme a umbrales configurados. No sobrescribir inventario ni precios propios con fuentes externas. Mostrar fecha de última actualización y disponibilidad desconocida cuando corresponda.
- Proveer comando de importación manual, ejecución Celery, consulta de ImportRun en admin y pruebas con fixtures. Generar datos sintéticos de 48.000 ofertas para verificar rendimiento sin tocar sitios reales.
## Django Admin
Configurar list_display, search_fields, list_filter, autocomplete_fields y paginación. Administrar productos propios, categorías, ofertas, inventario, pedidos, clientes, tarifas y fuentes. Campos de pagos, snapshots, historial y auditoría deben ser de solo lectura; acciones sensibles pasan por servicios y permisos. Permitir importación CSV validada con reporte de errores; no permitir edición masiva que evite reglas de negocio.
## Seguridad y operación
Variables de entorno para secretos; DEBUG desactivado en producción; HTTPS, cookies seguras, CORS limitado, CSRF en admin y rate limits de login/checkout. Validar archivos, tamaños y tipos; evitar SSRF en integraciones. Logs estructurados con request_id y order_id, sin tokens ni PII innecesaria. Backups PostgreSQL con restauración probada, health checks, alertas por fallos de pagos/importaciones y política de retención configurable. Redis no es fuente de verdad de pedidos o stock.
# 8. Fases y criterios de entrega
## Orden de implementación
Fase 1: configuración, Docker, CI, usuario, permisos, migraciones, catálogo y admin. Fase 2: inventario, carrito, cotización, pedido y tests de concurrencia. Fase 3: adaptador de pagos simulado, webhooks, reconciliación, delivery y administración. Fase 4: importador, tareas programadas, fixtures y métricas. Fase 5: hardening, pruebas de integración, documentación y preparación de despliegue. Integraciones reales se habilitan cuando estén disponibles sus dependencias.
## Criterios de aceptación verificables
- El proyecto inicia desde cero con docker compose up --build, migraciones documentadas y comando para generar usuario admin y datos de prueba sin contraseñas fijas en producción.
- Un cliente puede registrarse, consultar catálogo, agregar ofertas, cotizar, crear pedido, simular pago exitoso y consultar entrega. Otro cliente no puede acceder a sus datos.
- Dos compras concurrentes no venden más stock del disponible; repetir checkout, webhook o tarea no duplica pedidos, pagos ni cambios de inventario. Probar fallo, expiración y pago tardío.
- Importar 48.000 ofertas sintéticas dos veces no duplica filas; cambios generan historial; una importación parcial no elimina ofertas. Documentar tiempo, entorno y consultas lentas. Objetivo inicial propuesto: p95 <= 500 ms para listado paginado a 20 solicitudes/s en entorno de prueba documentado; medir, no fingir resultados.
- Admin permite gestionar catálogo e inventario y operar pedidos sin romper invariantes. Pruebas de permisos, validación, transiciones, integración y seguridad pasan en CI con PostgreSQL real para concurrencia.
- Entregar README con comandos de instalación, migraciones, tests, workers, variables y despliegue; OpenAPI exportado; diagrama de entidades; DECISIONS.md y listado de pendientes. Ejecutar lint, tests y smoke test antes de declarar finalizada cada fase. Reportar resultados reales y fallos pendientes.
## Decisiones pendientes de confirmación
Credenciales y contrato Datafast; autorización y mecanismo de acceso a catálogos; reglas de impuestos/facturación; recargos y margen sobre productos externos; disponibilidad y sustituciones; zonas y tarifas de entrega; cancelaciones y devoluciones; roles del repartidor; proveedor de correo/S3 y hosting. No bloquear el MVP local por estas dependencias: utilizar configuración y adaptadores de prueba explícitos, pero no declarar integración productiva completa.
