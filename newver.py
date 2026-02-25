import json
import os
import time
import sys
from PyQt5.QtWidgets import (QApplication, QWidget, QVBoxLayout, QSplitter,
                             QLineEdit, QPushButton, QListWidget, QLabel, QTextEdit)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont
# --- Utilidades RPC ---
def send_rpc(proc, method, params, msg_id=None):
    payload = {"jsonrpc": "2.0", "method": method, "params": params}
    if msg_id is not None: payload["id"] = msg_id
    body = json.dumps(payload).encode("utf-8")
    header = f"Content-Length: {len(body)}\r\n\r\n".encode("utf-8")
    proc.stdin.write(header + body)
    proc.stdin.flush()

def read_message(proc):
    headers = b""
    while b"\r\n\r\n" not in headers:
        chunk = proc.stdout.read(1)
        if not chunk: return None
        headers += chunk
    content_length = 0
    for line in headers.decode("utf-8").split("\r\n"):
        if line.lower().startswith("content-length"):
            content_length = int(line.split(":")[1].strip())
    body = b""
    while len(body) < content_length:
        body += proc.stdout.read(content_length - len(body))
    return json.loads(body.decode("utf-8"))

def get_gtkmm_flags():
    try:
        command = ["pkg-config", "--cflags", "gtkmm-3.0"]
        return subprocess.check_output(command).decode("utf-8").strip().split()
    except:
        return ["-I/usr/include/gtkmm-3.0"] # Fallback básico

# --- Cliente Clangd ---
class ClangdClient:
    def __init__(self):
        self._setup_compile_commands() # <--- Cambio aquí
        # Es vital que el archivo test.cpp exista físicamente para que el JSON sea válido
        if not os.path.exists("test.cpp"):
            with open("test.cpp", "w") as f: f.write("// temporal")

        args = ["clangd", "--background-index", "--completion-style=detailed"]
        self.proc = subprocess.Popen(
            args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, 
            stderr=subprocess.DEVNULL, bufsize=0
        )
        self.msg_id = 1
        self.last_items = []
        self._initialize()
    def _setup_compile_commands(self):
        """Genera un archivo compile_commands.json profesional."""
        flags = get_gtkmm_flags()
        # Comando de compilación simulado
        command = ["g++", "-c", "test.cpp"] + flags
        
        db = [{
            "directory": os.getcwd(),
            "command": " ".join(command),
            "file": os.path.abspath("test.cpp")
        }]
        
        with open("compile_commands.json", "w") as f:
            json.dump(db, f, indent=4)
        
        # Eliminar el archivo .txt viejo si existe para evitar conflictos
        if os.path.exists("compile_flags.txt"):
            os.remove("compile_flags.txt")
        print("Archivo compile_commands.json generado con éxito.")

    def _initialize(self):
        print("Enviando initialize...")
        init_params = {
            "processId": os.getpid(),
            "rootUri": "file://" + os.getcwd(),
            "capabilities": {
                "textDocument": {
                    "completion": {
                        "completionItem": {"documentationFormat": ["markdown", "plaintext"]}
                    }
                }
            }
        }
        send_rpc(self.proc, "initialize", init_params, msg_id=self.msg_id)
        while True:
            msg = read_message(self.proc)
            if msg and msg.get("id") == self.msg_id: break
        send_rpc(self.proc, "initialized", {})
        self.msg_id += 1
        print("Conexión establecida.")

# --- Interfaz GUI ---
    def get_completions(self, prefix):
        # El código base
        code = f"#include <gtkmm.h>\n#include <iostream>\nusing namespace std;\nvoid f() {{\n    {prefix}\n}}"
        uri = "file://" + os.path.abspath("test.cpp")
        
        # 1. Notificar que el documento está abierto o ha cambiado (IMPORTANTE)
        # Usamos didOpen primero, pero si ya está abierto, el servidor lo maneja
        send_rpc(self.proc, "textDocument/didOpen", {
            "textDocument": {"uri": uri, "languageId": "cpp", "version": int(time.time()), "text": code}
        })
        
        # 2. Enviar una notificación de cambio para forzar el re-análisis
        send_rpc(self.proc, "textDocument/didChange", {
            "textDocument": {"uri": uri, "version": int(time.time())},
            "contentChanges": [{"text": code}]
        })

        # 3. Esperar un instante corto para que clangd procese el cambio
        time.sleep(0.2) 

        self.msg_id += 1
        # Calculamos la posición: línea 4 (0-indexed), después del prefijo
        send_rpc(self.proc, "textDocument/completion", {
            "textDocument": {"uri": uri},
            "position": {"line": 4, "character": 4 + len(prefix)}
        }, msg_id=self.msg_id)

        # 4. Leer mensajes hasta encontrar nuestra respuesta o agotar el tiempo
        timeout = time.time() + 3.0 
        while time.time() < timeout:
            msg = read_message(self.proc)
            if msg:
                # Si es un error de diagnóstico, lo ignoramos y seguimos buscando la respuesta
                if msg.get("id") == self.msg_id:
                    res = msg.get("result", {})
                    self.last_items = res.get("items", []) if isinstance(res, dict) else res
                    return self.last_items
        return []
class ClangdGui(QWidget):
    def __init__(self):
        super().__init__()
        self.client = ClangdClient()
        self.raw_results = []
        self.init_ui()
        self.apply_dark_theme()

    def apply_dark_theme(self):
        self.setStyleSheet("""
            QWidget {
                background-color: #1e1e1e;
                color: #d4d4d4;
            }
            QLineEdit {
                background-color: #3c3c3c;
                border: 1px solid #555;
                padding: 5px;
                border-radius: 4px;
                color: #ffffff;
            }
            QPushButton {
                background-color: #0e639c;
                color: white;
                border: none;
                padding: 10px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #1177bb;
            }
            QPushButton:disabled {
                background-color: #444;
            }
            QListWidget {
                background-color: #252526;
                border: 1px solid #333;
                outline: none;
            }
            QListWidget::item {
                padding: 10px;
                border-bottom: 1px solid #333;
            }
            QListWidget::item:selected {
                background-color: #37373d;
                color: #0098ff;
            }
            QTextEdit {
                background-color: #1e1e1e;
                border: 1px solid #333;
                line-height: 1.5;
            }
            QLabel {
                font-weight: bold;
                color: #858585;
            }
        """)

    def init_ui(self):
        self.setWindowTitle("GTKmm Dark Explorer")
        self.setGeometry(100, 100, 900, 900) # Más grande para acomodar la fuente
        layout = QVBoxLayout()

        # Entrada con filtro en tiempo real
        self.input_prefix = QLineEdit()
        self.input_prefix.setPlaceholderText("Escribe para autocompletar (ej: Gtk::Window)")
        self.input_prefix.textChanged.connect(self.fetch_suggestions) # Tiempo real
    def init_ui(self):
        self.setWindowTitle("C++ GTKmm Autocomplete")
        self.setGeometry(100, 100, 650, 750)
        layout = QVBoxLayout()

        self.input_prefix = QLineEdit()
        self.input_prefix.setPlaceholderText("Escribe: Gtk::")
        self.input_prefix.returnPressed.connect(self.fetch_suggestions)
        
        btn = QPushButton("Obtener Sugerencias")
        btn.clicked.connect(self.fetch_suggestions)

        layout.addWidget(QLabel("Código C++ / GTKmm:"))
        layout.addWidget(self.input_prefix)
        layout.addWidget(btn)

        splitter = QSplitter(Qt.Vertical)
        self.list_widget = QListWidget()
        self.list_widget.itemClicked.connect(self.show_details)
        
        self.doc_viewer = QTextEdit()
        self.doc_viewer.setReadOnly(True)
        
        splitter.addWidget(self.list_widget)
        splitter.addWidget(self.doc_viewer)
        layout.addWidget(splitter)
        
        self.setLayout(layout)

    def fetch_suggestions(self):
        prefix = self.input_prefix.text()
        if not prefix: return
        self.list_widget.clear()
        self.doc_viewer.clear()
        
        results = self.client.get_completions(prefix)
        self.raw_results = results
        
        for item in results:
            self.list_widget.addItem(item.get("label"))

    def show_details(self, item_widget):
        label = item_widget.text()
        match = next((i for i in self.raw_results if i.get("label") == label), None)
        if match:
            detail = match.get("detail", "N/A")
            doc = match.get("documentation", "")
            if isinstance(doc, dict): doc = doc.get("value", "")
            
            content = f"<b>Firma:</b><br><code style='color:#2980b9'>{detail}</code><br><br>"
            content += f"<b>Documentación:</b><br>{doc.replace(chr(10), '<br>')}"
            self.doc_viewer.setHtml(content)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet("""
    QWidget {
        font-size: 18pt;
    }
""")   
    win = ClangdGui()
    win.show()
    sys.exit(app.exec_())
