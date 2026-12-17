import json
import hmac
import ipaddress
import os
import secrets
import socket
import tempfile
import threading
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATA_DIRECTORY = ROOT / "data"
DATA_FILE = DATA_DIRECTORY / "inventory.json"
ACCESS_KEY_FILE = DATA_DIRECTORY / "server-access.key"
HOST = "0.0.0.0"
PORT = 8000
MAX_REQUEST_SIZE = 10 * 1024 * 1024
DATABASE_LOCK = threading.Lock()
SERVER_ACCESS_KEY = None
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
        return {"version": 1, "revision": 0, "updatedAt": None, "data": {}}
    with DATA_FILE.open("r", encoding="utf-8") as database_file:
        database = json.load(database_file)
    if (
        not isinstance(database, dict)
        or database.get("version") != 1
        or not isinstance(database.get("revision", 0), int)
        or isinstance(database.get("revision", 0), bool)
        or database.get("revision", 0) < 0
        or not isinstance(database.get("data"), dict)
    ):
        raise ValueError("El archivo de datos del servidor tiene un formato inválido.")
    validate_data(database["data"])
    database.setdefault("revision", 0)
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


def save_database(data, revision):
    validate_data(data)
    DATA_DIRECTORY.mkdir(parents=True, exist_ok=True)
    database = {
        "version": 1,
        "revision": revision,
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


def load_or_create_access_key():
    DATA_DIRECTORY.mkdir(parents=True, exist_ok=True)
    if ACCESS_KEY_FILE.exists():
        access_key = ACCESS_KEY_FILE.read_text(encoding="utf-8").strip()
        if len(access_key) < 32:
            raise ValueError("El código de acceso del servidor no es válido.")
        return access_key
    access_key = secrets.token_urlsafe(32)
    ACCESS_KEY_FILE.write_text(access_key + "\n", encoding="utf-8")
    return access_key


def local_ipv4_addresses():
    addresses = set()
    for address in socket.gethostbyname_ex(socket.gethostname())[2]:
        try:
            parsed = ipaddress.ip_address(address)
        except ValueError:
            continue
        if parsed.version == 4 and parsed.is_private and not parsed.is_loopback and not parsed.is_link_local:
            addresses.add(address)
    return sorted(addresses)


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

    def is_private_client(self):
        try:
            address = ipaddress.ip_address(self.client_address[0])
        except ValueError:
            return False
        return address.is_private or address.is_loopback

    def has_access_key(self):
        supplied_key = self.headers.get("X-Server-Key", "")
        return (
            bool(SERVER_ACCESS_KEY)
            and supplied_key.isascii()
            and hmac.compare_digest(supplied_key, SERVER_ACCESS_KEY)
        )

    def authorize_api_request(self):
        if not self.is_private_client():
            self.send_json(403, {"error": "Solo se permite el acceso desde una red privada."})
            return False
        if not self.has_access_key():
            self.send_json(401, {"error": "Ingresa el código de acceso del servidor."})
            return False
        return True

    def do_GET(self):
        if self.path == "/api/data":
            if not self.authorize_api_request():
                return
            try:
                with DATABASE_LOCK:
                    database = load_database()
            except (OSError, ValueError, json.JSONDecodeError) as error:
                self.send_json(500, {"error": str(error)})
                return
            self.send_json(200, {
                "data": database["data"],
                "revision": database["revision"],
                "updatedAt": database["updatedAt"],
                "hasData": bool(database["data"]),
            })
            return
        if self.path in ("/", "/index.html"):
            if not self.is_private_client():
                self.send_error(403, "Solo se permite el acceso desde una red privada.")
                return
            return super().do_GET()
        self.send_error(404, "Ruta no encontrada")

    def do_PUT(self):
        if self.path != "/api/data":
            self.send_error(404, "Ruta no encontrada")
            return
        if not self.authorize_api_request():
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
            if (
                not isinstance(payload, dict)
                or set(payload) != {"data", "revision"}
                or not isinstance(payload["revision"], int)
                or isinstance(payload["revision"], bool)
            ):
                raise ValueError("La solicitud debe contener data y la revisión actual.")
            with DATABASE_LOCK:
                current = load_database()
                if payload["revision"] != current["revision"]:
                    self.send_json(409, {
                        "error": "Los datos cambiaron en otro dispositivo. Recarga la aplicación antes de guardar.",
                        "revision": current["revision"],
                    })
                    return
                database = save_database(payload["data"], current["revision"] + 1)
        except (UnicodeDecodeError, json.JSONDecodeError, OSError, ValueError) as error:
            self.send_json(400, {"error": str(error)})
            return
        self.send_json(200, {
            "revision": database["revision"],
            "updatedAt": database["updatedAt"],
        })


if __name__ == "__main__":
    SERVER_ACCESS_KEY = load_or_create_access_key()
    addresses = local_ipv4_addresses()
    print("Servidor de inventario: http://127.0.0.1:{}/".format(PORT))
    for address in addresses:
        print("Acceso desde otros dispositivos: http://{}:{}/".format(address, PORT))
    if not addresses:
        print("No se detectó una dirección IPv4 privada en esta computadora.")
    print("Código de acceso al servidor: {}".format(SERVER_ACCESS_KEY))
    print("Los datos se guardan en: {}".format(DATA_FILE))
    print("Usa el código solo en dispositivos y redes de confianza.")
    ThreadingHTTPServer((HOST, PORT), InventoryHandler).serve_forever()
