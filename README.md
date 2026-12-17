# Inventario de bodega

## Iniciar el servidor

Se requiere Python 3.10 o posterior. Desde la carpeta del proyecto, ejecuta:

```powershell
py server.py
```

Abre <http://127.0.0.1:8000/>. Mantén abierta la ventana de PowerShell mientras uses el inventario; al cerrarla, el servidor se detiene.

La aplicación guarda automáticamente cuentas, usuarios, permisos, productos, movimientos, líneas y ajustes en `data/inventory.json`. El servidor escucha únicamente en el equipo local; no está publicado para otros dispositivos ni en Internet.

## Migrar los datos existentes del navegador

1. Abre `index.html` como lo hacías antes (`file://`) y pulsa **Exportar datos para migrar**. Confirma la descarga.
2. Inicia el servidor y abre <http://127.0.0.1:8000/>.
3. En la pantalla inicial, pulsa **Importar respaldo completo** y elige el archivo descargado.

El respaldo completo incluye hashes de contraseñas y códigos QR de autorización. Guárdalo de forma segura y no lo compartas.

El botón **Descargar respaldo** del inventario sigue exportando productos y movimientos. Para una copia completa que incluya cuentas, usa la opción de exportación en la pantalla inicial.
