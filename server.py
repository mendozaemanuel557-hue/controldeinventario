import json
import os
import tempfile
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_DIRECTORY = ROOT / "data"
DATA_FILE = DATA_DIRECTORY / "inventory.json"
HOST = "127.0.0.1"
PORT = 8000
MAX_REQUEST_SIZE = 10 * 1024 * 1024
ALLOWED_KEYS = {
    "bodega-clara-inventory-v1",
    "bodega-clara-movements-v1",
    "bodega-clara-catalog-lines-v1",
    "bodega-clara-security-v1",
    "bodega-clara-delete-security-v1",
    "bodega-clara-account-v1",
    "bodega-clara-users-v1",
}


def load_database():
    if not DATA_FILE.exists():
        return {"version": 1, "updatedAt": None, "data": {}}
    with DATA_FILE.open("r", encoding="utf-8") as database_file:
        database = json.load(database_file)
    if (
        not isinstance(database, dict)
        or database.get("version") != 1
        or not isinstance(database.get("data"), dict)
    ):
        raise ValueError("El archivo de datos del servidor tiene un formato inválido.")
    validate_data(database["data"])
    return database


def validate_data(data):
    if not isinstance(data, dict):
        raise ValueError("Los datos recibidos deben ser un objeto JSON.")
    if set(data) - ALLOWED_KEYS:
        raise ValueError("La solicitud contiene claves de almacenamiento no permitidas.")
    for key, value in data.items():
        if not isinstance(value, str):
            raise ValueError("Los valores de almacenamiento deben ser texto JSON.")
        json.loads(value)


def save_database(data):
    validate_data(data)
    DATA_DIRECTORY.mkdir(parents=True, exist_ok=True)
    database = {
        "version": 1,
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "data": data,
    }
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=DATA_DIRECTORY,
            delete=False,
            suffix=".tmp",
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(database, temporary_file, ensure_ascii=False, separators=(",", ":"))
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, DATA_FILE)
    finally:
        if temporary_path and temporary_path.exists():
            temporary_path.unlink()
    return database


class InventoryHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        if self.path == "/" or self.path.endswith(".html"):
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def translate_path(self, path):
        translated = Path(super().translate_path(path)).resolve()
        try:
            translated.relative_to(DATA_DIRECTORY.resolve())
        except ValueError:
            return str(translated)
        return str(DATA_DIRECTORY / "__private_file__")

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/data":
            try:
                database = load_database()
            except (OSError, ValueError, json.JSONDecodeError) as error:
                self.send_json(500, {"error": str(error)})
                return
            self.send_json(200, {
                "data": database["data"],
                "updatedAt": database["updatedAt"],
                "hasData": bool(database["data"]),
            })
            return
        if self.path in ("/", "/index.html"):
            return super().do_GET()
        self.send_error(404, "Ruta no encontrada")

    def do_PUT(self):
        if self.path != "/api/data":
            self.send_error(404, "Ruta no encontrada")
            return
        content_type = self.headers.get_content_type()
        if content_type != "application/json":
            self.send_json(415, {"error": "El contenido debe ser JSON."})
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(400, {"error": "Longitud de solicitud inválida."})
            return
        if content_length <= 0 or content_length > MAX_REQUEST_SIZE:
            self.send_json(413, {"error": "El tamaño de la solicitud no es válido."})
            return
        try:
            payload = json.loads(self.rfile.read(content_length))
            if not isinstance(payload, dict) or set(payload) != {"data"}:
                raise ValueError("La solicitud debe contener únicamente el objeto data.")
            database = save_database(payload["data"])
        except (UnicodeDecodeError, json.JSONDecodeError, OSError, ValueError) as error:
            self.send_json(400, {"error": str(error)})
            return
        self.send_json(200, {"updatedAt": database["updatedAt"]})


if __name__ == "__main__":
    print("Servidor de inventario: http://127.0.0.1:{}/".format(PORT))
    print("Los datos se guardan en: {}".format(DATA_FILE))
    ThreadingHTTPServer((HOST, PORT), InventoryHandler).serve_forever()
