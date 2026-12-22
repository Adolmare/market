# SahaGo MVP 0.1 — desarrollo local

Requisitos: Python 3.12 o 3.13, Node.js 22.12+ (o una versión LTS compatible), Git opcional. Ejecutar desde PowerShell en la carpeta descomprimida. La primera versión usa SQLite y una sola app de dominio Django para simplificar. Los archivos de migraciones iniciales se generan localmente.

## Backend
```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py makemigrations market
python manage.py migrate
python manage.py seed_categories
python manage.py createsuperuser
python manage.py test
python manage.py runserver
```
Si PowerShell bloquea la activación, usar `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned` o ejecutar `.venv\Scripts\python.exe` directamente.

## Frontend (otra terminal, desde la raíz del proyecto)
```powershell
cd frontend
npm install
npm run dev
```
Visita http://localhost:5173 y el administrador http://127.0.0.1:8000/admin/. El proxy de Vite reenvía /api al backend. No hay que instalar CORS para este flujo local.

## Prueba de extremo a extremo
1. Registra una cuenta de comerciante. En Mi negocio crea un negocio y añade un producto.
2. Inicia sesión con el superusuario en Django Admin y aprueba el negocio en Market > Business (o Negocios según traducción).
3. Cierra sesión en SahaGo y registra una segunda cuenta de cliente. Busca el negocio o el producto y consulta disponibilidad; también se permite una consulta libre sin producto.
4. Vuelve a iniciar sesión con el comerciante; en Mi negocio envía una cotización con precio unitario y domicilio.
5. Vuelve al cliente: Mis pedidos > consulta cotizada > introduce dirección y teléfono > confirmar domicilio. El total se calcula en el servidor.
6. El comerciante acepta el pedido y avanza a preparando, en camino y entregado. El cliente puede actualizar su vista para comprobar los cambios.

## Límites
Prototipo local, no listo para producción: DEBUG=True, clave de desarrollo, tokens sin expiración, sin verificación de correo, sin recuperación de cuenta, sin HTTPS ni gestión robusta de secretos. Sin chat continuo (consulta y respuesta única), sin inventario de cantidades, carrito múltiple, imágenes, GPS, pagos en línea ni domiciliarios independientes. Los pedidos son de una sola consulta con cantidad, contra entrega, y se atienden por el negocio. La aprobación es manual. Antes de producción migrar a PostgreSQL, configurar seguridad, pruebas concurrentes, paginación, moderación, privacidad y operación de entregas. No registrar datos reales en esta instalación de prueba.

Verificación en entorno de generación: sintaxis Python; no se pudieron instalar Django/DRF ni dependencias npm para ejecutar pruebas o compilación completa. Ejecuta los comandos de pruebas localmente antes de continuar.
