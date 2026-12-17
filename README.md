# Inventario de bodega

## Iniciar el servidor

Se requiere Python 3.10 o posterior. Desde la carpeta del proyecto, ejecuta:

```powershell
py server.py
```

Abre <http://127.0.0.1:8000/>. Mantén abierta la ventana de PowerShell mientras uses el inventario; al cerrarla, el servidor se detiene.

La aplicación guarda automáticamente cuentas, usuarios, permisos, productos, movimientos, líneas y ajustes en `data/inventory.json`.

## Abrir desde otros dispositivos de la misma red

1. Conecta la computadora del servidor y los otros dispositivos a la misma red privada (por ejemplo, el mismo Wi-Fi).
2. Ejecuta `py server.py`. La consola muestra una dirección de red y un código de acceso.
3. En el otro dispositivo, abre la dirección de red que muestra la consola y escribe el código cuando lo solicite. Después, inicia sesión con la cuenta del inventario.
4. Si Windows Firewall pregunta, permite Python solo en redes privadas. Si no pregunta y no conecta, permite el puerto TCP 8000 en el Firewall de Windows para redes privadas.

El código da acceso a todos los datos del inventario; compártelo solo con dispositivos y personas de confianza. Se guarda en `data/server-access.key`. El servidor rechaza clientes que no parezcan pertenecer a una red privada y detecta escrituras concurrentes entre dispositivos para evitar sobrescribir cambios silenciosamente. La conexión es HTTP, no cifrada: no publiques el puerto en Internet ni lo uses en una red Wi-Fi pública.

## Migrar los datos existentes del navegador

1. Abre `index.html` como lo hacías antes (`file://`) y pulsa **Exportar datos para migrar**. Confirma la descarga.
2. Inicia el servidor y abre la dirección de red mostrada por la consola.
3. En la pantalla inicial, pulsa **Importar respaldo completo** y elige el archivo descargado.

El respaldo completo incluye hashes de contraseñas y códigos QR de autorización. Guárdalo de forma segura y no lo compartas.

El botón **Descargar respaldo** del inventario sigue exportando productos y movimientos. Para una copia completa que incluya cuentas, usa la opción de exportación en la pantalla inicial.
