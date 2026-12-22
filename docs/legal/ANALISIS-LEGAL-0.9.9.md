# Análisis jurídico y de preparación operativa de SahaGo — 0.9.9

**Fecha de revisión:** 19 de diciembre de 2026  
**Jurisdicción principal:** Colombia  
**Estado:** análisis preliminar de producto; no es concepto jurídico ni certificación de cumplimiento.

## 1. Alcance y supuestos del producto

SahaGo se está construyendo como un mercado digital local: comercios publican productos/servicios, consumidores consultan y compran, el comercio acepta y prepara el pedido, y un domiciliario vinculado puede aceptar la entrega. El proyecto contempla ingresos de SahaGo por suscripciones y/o comisiones, pero el contrato comercial y el flujo real de recaudo aún deben definirse. El MVP no integra pasarela de pagos: el consumidor paga directamente al comercio o según el método que el comercio indique.

**Punto crítico:** que SahaGo no custodie el dinero no significa automáticamente que sea un simple portal de contacto. La SIC ha indicado que la comisión por ventas puede ser un elemento para calificar un portal como portal de comercio electrónico sujeto al artículo 50 de la Ley 1480. La calificación depende del contrato y de la operación real, no solo del nombre comercial.

## 2. Comercio electrónico y protección al consumidor

### Obligaciones de diseño que el producto debe cubrir

- Identificar al proveedor real: nombre/razón social, NIT o documento, dirección de notificaciones y canales de contacto.
- Mostrar información clara, suficiente y verificable del producto/servicio, disponibilidad, precio final, cargos de domicilio, plazo estimado de entrega/prestación, condiciones y restricciones.
- Permitir revisar el pedido antes de confirmarlo y conservar un resumen imprimible/guardable.
- Informar quién recibe el pago y qué medios están disponibles. No mostrar una transferencia como verificada por SahaGo si no existe integración o confirmación real.
- Disponer de un canal visible de PQR, radicado, seguimiento y respuesta dentro de los quince (15) días hábiles siguientes a la recepción de la reclamación, conforme al artículo 50. El producto crea un registro PQR para reclamaciones, devoluciones, retracto, garantía y reversión, y permite controlar manualmente la fecha objetivo; no calcula festivos ni sustituye el análisis del caso. En 0.9.9 el formulario exige iniciar sesión, por lo que debe mantenerse un correo/teléfono PQR público alternativo para consumidores sin cuenta. El comercio propietario puede responder PQR asociados a su negocio; SahaGo administra los radicados generales. La fecha objetivo se asigna manualmente y debe considerar festivos.
- Mostrar un enlace visible a la Superintendencia de Industria y Comercio.

### Derechos de retracto, reversión, garantía y devoluciones

La Ley 1480, modificada por la Ley 2439 de 2024, contiene reglas de comercio electrónico y de retracto. La Sentencia C-192 de 2026 precisó el término de devolución de dinero del retracto en los términos examinados por la Corte. Las excepciones al retracto no eliminan otros derechos como garantía legal, reversión del pago cuando proceda, reclamaciones por producto no entregado o incumplimiento.

SahaGo debe diferenciar en sus contratos y flujos: (a) retracto; (b) garantía; (c) reversión de pago; (d) cancelación antes de aceptación/preparación; (e) devolución voluntaria del comercio. La versión 0.9.9 registra PQR y ofrece trazabilidad administrativa, pero **no ejecuta automáticamente reembolsos, reversos bancarios ni devoluciones**.

## 3. Privacidad y datos personales

La Ley 1581 de 2012 y su reglamentación exigen definir responsable/encargados, finalidades, autorización cuando aplique, derechos del titular, canales, medidas de seguridad, políticas y procedimientos. La versión 0.9.9 incorpora:

- documentos legales versionados, con hash de contenido y publicación bloqueada hasta registrar revisión jurídica;
- consentimiento de cuenta, comercio y domiciliario asociado a versión y finalidad;
- bloqueo del registro en producción si no existen términos y política de privacidad vigentes;
- aviso al iniciar sesión a usuarios antiguos que deban aceptar una nueva versión y bloqueo de checkout hasta completar esa aceptación;
- radicación y seguimiento de solicitudes de acceso, actualización, rectificación, supresión y revocatoria;
- auditoría con hash HMAC de IP (no IP en claro) y user-agent limitado;
- minimización de documento de identidad del domiciliario: se conserva referencia enmascarada, no el número completo.

Pendiente antes de producción: completar responsable y domicilio de notificaciones, encargados/proveedores cloud, transferencias/transmisiones internacionales, plazos de conservación, procedimiento de incidentes, política de backups y borrado y contratos de encargo. Las consultas de datos personales y los reclamos tienen términos legales distintos (10 y 15 días hábiles, respectivamente, con reglas de prórroga); 0.9.9 registra solicitudes pero no calcula vencimientos ni alertas.

También debe analizarse la inscripción en el RNBD: para responsables privados la obligación depende, entre otros supuestos, del umbral de activos totales superiores a 100.000 UVT; las entidades públicas tienen reglas propias. Confirmar la situación jurídica/financiera del operador y la regulación vigente con asesoría antes de concluir que SahaGo está obligado o exento.

## 4. Domiciliarios y Ley 2466 de 2025 / Decreto 991 de 2026

La Ley 2466 de 2025 regula aspectos de trabajadores de plataformas digitales de reparto, incluida la distinción entre modalidades dependiente e independiente, transparencia sobre sistemas automatizados, revisión humana, información, registros y protección social. El Decreto 991 de 2026 desarrolló reglas de afiliación a riesgos laborales, cotización, reporte de ingresos/tiempo, novedades, accidentes, capacitación, elementos de protección y PILA.

El Decreto 991 condiciona la exigibilidad de obligaciones sustantivas de cotización, retención, reporte y recaudo al término legal contado desde la certificación oficial de plena operatividad de los ajustes de PILA y demás sistemas. **No fijar una fecha de entrada en operación sin obtener y archivar la certificación oficial del Ministerio de Salud y revisar cualquier norma posterior.** Un proyecto de decreto publicado para comentarios no equivale a norma vigente.

La versión 0.9.9 prepara datos y controles, pero no pretende liquidar aportes automáticamente:

- modalidad de vinculación pendiente/dependiente/independiente, definida por revisión humana;
- identidad verificada y referencia enmascarada;
- aceptación de condiciones del domiciliario y del aviso de sistemas automatizados;
- estado, proveedor, referencia y vigencia de cobertura ARL;
- solicitud de revisión humana ante decisiones que afecten acceso a pedidos o ingresos;
- sesiones de conexión y duración estimada de entregas, separadas y etiquetadas como indicadores operativos;
- ingreso bruto por entrega, pagador, pagos parciales y saldo pendiente, con historial;
- registro mensual de ingresos reportados, pagos y aportes cargados por administración;
- registro trimestral histórico de perfiles activos por modalidad;
- reportes de incidentes/accidentes, capacitación y entrega/acuse de elementos de protección.

**Limitaciones importantes:** las sesiones de conexión y la duración de una entrega no equivalen automáticamente al tiempo efectivo de servicio que deba reportarse. Los ingresos son datos registrados por el negocio/SahaGo y deben conciliarse con pagos reales. La pantalla de aportes es un registro administrativo, no una planilla PILA ni una afiliación ARL. No existe integración directa con operadores PILA, ARL o Ministerio del Trabajo.

La clasificación laboral depende de la realidad: control, instrucciones, autonomía, remuneración, disponibilidad, sanciones, exclusividad, organización del trabajo y quién se beneficia/dirige el servicio. No se debe marcar “independiente” solo para reducir costos. La modalidad `pending` bloquea activación en producción.

**Supuesto de modelado que debe confirmarse:** `CourierWorkProfile` es único por usuario y representa la relación de ese domiciliario con el operador/plataforma SahaGo; sus ingresos se agregan a nivel del usuario. Si en la operación real cada comercio contrata, dirige, paga o asume una modalidad/ARL diferente para el mismo domiciliario, el perfil global no basta: antes de ese modelo de operación debe crearse una ficha `CourierEngagement` por vínculo negocio-domiciliario y llevar modalidad, ARL, consentimientos y reportes por vínculo. No activar una relación multiempresa distinta basándose en un único perfil global.

## 5. Sociedad, impuestos y facturación

Antes de operar comercialmente, definir quién explota SahaGo (persona natural o sociedad), matrícula mercantil, RUT/NIT, actividad económica, cuenta bancaria, contratos y responsabilidades tributarias. Revisar con contador:

- tratamiento de ingresos por suscripciones, comisiones, publicidad y otros cargos;
- IVA, impuesto nacional al consumo u otras responsabilidades según actividad y régimen;
- retenciones aplicables y facturación electrónica de SahaGo;
- facturación del comercio al consumidor y tratamiento de domicilios;
- soporte de costos, comisiones, reembolsos y conciliación de caja.

La ficha legal del negocio incorpora una declaración de precio final: impuestos aplicables incluidos o no aplicabilidad según su situación tributaria. Es una declaración del proveedor, no una validación de la DIAN. La plataforma no determina automáticamente el régimen tributario del comercio ni genera factura electrónica en 0.9.9.

## 6. Seguridad y administración

La versión 0.9.9 incorpora TOTP para superadministradores, secretos cifrados con clave derivada de `SECRET_KEY`, protección contra reutilización de códigos, auditoría de eventos sensibles, cabeceras de seguridad y CSP en Caddy. En producción el MFA es obligatorio por configuración.

Pendiente: prueba de penetración, revisión de dependencias, rotación/gestión de secretos, monitoreo, backups con restauración probada, plan de continuidad, revisión de permisos multiempresa y procedimiento de respuesta a incidentes. La auditoría de aplicación no reemplaza logs de infraestructura.

## 7. Estado funcional de 0.9.9

| Área | Estado en código | Límite conocido |
|---|---|---|
| Identificación del comercio | Perfil legal, verificación admin y datos en ficha pública | La verificación la realiza una persona; falta cotejo externo |
| Consentimiento y privacidad | Versionado, hash, historial y solicitudes de titulares | No hay borrado/retención automatizados ni RNBD automático |
| PQR | Registro, estado, fecha objetivo manual y dashboard | No se calcula calendario de festivos ni se envía respuesta a SIC |
| Resumen de compra | Vista imprimible/guardable antes de confirmar | No es factura electrónica |
| Finanzas comercio | Registro de pagos declarados, historial y CSV | No verifica transferencias ni procesa dinero |
| Ingreso domiciliario | Ingreso bruto por entrega y abonos | Requiere registro real del pagador; sin billetera/payout |
| Tiempo domiciliario | Sesiones y estimación de tiempo de entrega | No equivale a reporte legal certificado de tiempo efectivo |
| Seguridad social | Campos ARL y registro administrativo de aportes | Sin afiliación ARL ni integración PILA |
| Accidentes y seguridad | Incidentes, capacitación y EPP | Reporte a ARL es manual |
| Sistemas automatizados | Aviso versionado y solicitud de revisión humana | La política debe describir exactamente cada algoritmo desplegado |
| Piloto | Checklist por negocio y activación manual | No certifica cumplimiento ni reemplaza auditoría |

## 8. Condiciones mínimas antes de un piloto público

1. Concepto de abogado colombiano sobre el rol de SahaGo como portal de comercio electrónico y como plataforma digital de reparto.
2. Definir empresa operadora, contratos con comercios y domiciliarios, pagador de cada entrega y modelo de remuneración.
3. Revisar/publicar los siete documentos legales con referencia de concepto jurídico; no publicar plantillas con campos `[COMPLETAR]`.
4. Verificar el perfil legal y la declaración tributaria de cada comercio piloto.
5. Definir modalidad real de cada domiciliario, identidad, ARL, cobertura, condiciones, capacitación, EPP y protocolo de accidentes.
6. Confirmar fecha oficial de operatividad PILA para Decreto 991 y preparar procedimiento de reporte/aportes antes de su exigibilidad.
7. Probar PQR, retracto, garantía, reversión y reembolso con responsables y plazos.
8. Configurar MFA, TLS, secretos, PostgreSQL, backups y pruebas de restauración.
9. Ejecutar pruebas Django completas y build de producción; revisar aislamiento multiempresa.
10. Activar pilotos solo por negocio y con aprobación expresa de administración.

## Fuentes normativas y de autoridad consultadas

- Ley 1480 de 2011 — Estatuto del Consumidor, artículo 50 (identidad del proveedor, precio total, resumen descargable, enlace SIC, PQR y respuesta en 15 días hábiles): https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=44306
- Ley 1581 de 2012 — Protección de datos personales: https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=49981
- Decreto 1074 de 2015 — Reglamentación sector Comercio, Industria y Turismo: https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=76608
- Ley 2439 de 2024 — medidas de protección al consumidor en comercio electrónico (consultar texto oficial vigente en SUIN-Juriscol).
- Sentencia C-192 de 2026 — Corte Constitucional, interpretación del término de devolución de dinero en retracto.
- Ley 2466 de 2025 — reforma laboral y plataformas digitales de reparto (consultar texto oficial vigente en SUIN-Juriscol).
- Decreto 991 de 2026 — reglamentación de seguridad social y operación de plataformas digitales de reparto; verificar certificación de plena operatividad PILA y normas posteriores antes de fijar exigibilidad.
- SIC, concepto sobre portal de contacto vs. portal de comercio electrónico y comisión por ventas: https://sedeelectronica.sic.gov.co/sites/default/files/boletin-juridico/conceptos/2251097%20Consumidor.pdf

**Nota:** este documento sirve como matriz de diseño y asuntos para abogado/contador. No sustituye asesoría jurídica, tributaria ni laboral, ni una revisión de los contratos y la operación real.
