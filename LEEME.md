# RECARGAS SNK

Tienda de recargas y panel privado. El catálogo, las fotos y el número de WhatsApp se guardan en una base SQLite del servidor. Los clientes consultan el mismo catálogo desde cualquier dispositivo cuando la tienda está publicada.

## Catálogo incluido

Al iniciar con una base nueva se cargan 32 productos. Incluye 6 paquetes de diamantes Free Fire, 2 membresías, 14 paquetes de Robux por usuario y 10 de recarga interna. Los precios de partida se guardan en USDT y en Bs a una tasa de 1.120 Bs por USDT. Cada precio se puede editar desde el panel. La conversión inicial queda guardada por producto.

La carga inicial se ejecuta una sola vez por base de datos y conserva un catálogo existente que ya tenga productos. El WhatsApp inicial de pedidos es +58 412 727 0559. El administrador puede cambiarlo y subir fotos desde el panel.

## Abrir en Windows

1. Instala Python 3.11 o superior y descomprime el archivo ZIP.
2. Abre PowerShell dentro de la carpeta `recargas-snk`.
3. Ejecuta estas líneas. La primera solicita tu contraseña de administrador de forma oculta. Usa una contraseña única de al menos 12 caracteres.

```powershell
$env:SNK_ADMIN_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'Contraseña del panel' -AsSecureString)).Password
py -3 app.py
```

Si tu equipo reconoce `python` en lugar de `py`, ejecuta `python app.py`. Mantén PowerShell abierto mientras uses la tienda local.

## Abrir en Linux o macOS

```bash
printf 'Contraseña del panel: '
stty -echo
IFS= read -r SNK_ADMIN_PASSWORD
stty echo
printf '\n'
export SNK_ADMIN_PASSWORD
python3 app.py
```

## Usar la tienda

- Tienda local en http://127.0.0.1:8000/
- Panel privado en http://127.0.0.1:8000/admin
- En el panel, configura tu WhatsApp con código de país y sin espacios. Agrega los juegos, paquetes, precios en Bs o USDT y fotos. Cada producto puede quedar visible u oculto.
- Cuando el cliente elige un paquete, selecciona la moneda y escribe su ID o usuario, el sitio abre WhatsApp con el pedido listo para enviar. El cobro, la validación del pago y la entrega se gestionan por WhatsApp.
- Para mover o respaldar la tienda, detén el servidor y copia la carpeta `data`. Los cambios de contraseña cierran las sesiones anteriores.

## Publicar para clientes

El paquete incluye un Dockerfile. Usa un alojamiento compatible con contenedores y configura un volumen persistente montado en `/data`. Define `SNK_ADMIN_PASSWORD` como secreto y `SNK_SECURE_COOKIE=1`, con HTTPS habilitado en el alojamiento. Expón el puerto 8000 o asigna `PORT` al que requiera la plataforma. El Dockerfile ejecuta Gunicorn. La contraseña, el alojamiento, el número de WhatsApp y los precios los aporta el dueño de la tienda.

El paquete incluye un servidor. Para publicar, hace falta un alojamiento que ejecute Python o Docker y que conserve el volumen de datos.
