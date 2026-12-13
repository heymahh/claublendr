"""Ponte local entre o Blender e a janela de chat (processo separado).

Um servidor HTTP em 127.0.0.1 (porta aleatoria, com token) recebe comandos da
janela. Tudo que mexe no bpy roda no thread principal do Blender, por um timer,
entao o Blender nunca trava esperando a janela."""
import json
import queue
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import bpy

srv = {"httpd": None, "port": 0, "token": "", "thread": None}
_jobs = queue.Queue()


def _run_jobs():
    while True:
        try:
            fn, args, box, done = _jobs.get_nowait()
        except queue.Empty:
            break
        try:
            box["result"] = fn(*args)
        except Exception as e:  # noqa: BLE001
            box["error"] = str(e)
        done.set()
    return 0.1 if srv["httpd"] else None


def call_main(fn, *args, timeout=20):
    """Executa fn no thread principal do Blender e espera o resultado."""
    box, done = {}, threading.Event()
    _jobs.put((fn, args, box, done))
    if not done.wait(timeout):
        raise TimeoutError("O Blender esta ocupado, tente de novo")
    if "error" in box:
        raise RuntimeError(box["error"])
    return box.get("result")


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # silencioso
        pass

    def do_POST(self):
        from . import api
        n = int(self.headers.get("Content-Length", 0))
        try:
            req = json.loads(self.rfile.read(n) or b"{}")
            if req.get("token") != srv["token"]:
                self._reply(403, {"error": "token invalido"})
                return
            fn = api.OPS.get(req.get("op"))
            if fn is None:
                self._reply(404, {"error": "comando desconhecido"})
                return
            self._reply(200, {"ok": True, "data": call_main(fn, req.get("args") or {})})
        except Exception as e:  # noqa: BLE001
            self._reply(200, {"ok": False, "error": str(e)})

    def _reply(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def start():
    if srv["httpd"]:
        return srv["port"], srv["token"]
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    srv.update(httpd=httpd, port=httpd.server_address[1], token=secrets.token_hex(16))
    srv["thread"] = threading.Thread(target=httpd.serve_forever, daemon=True)
    srv["thread"].start()
    if not bpy.app.timers.is_registered(_run_jobs):
        bpy.app.timers.register(_run_jobs, first_interval=0.1, persistent=True)
    return srv["port"], srv["token"]


def stop():
    httpd = srv["httpd"]
    srv["httpd"] = None
    if httpd:
        httpd.shutdown()
        httpd.server_close()


def find_pythonw():
    """Python do sistema com tkinter (o do Blender nao tem)."""
    import glob
    import os
    import shutil
    cands = [shutil.which("pythonw.exe")]
    cands += sorted(glob.glob(os.path.expandvars(
        r"%LOCALAPPDATA%\Programs\Python\Python3*\pythonw.exe")), reverse=True)
    cands += sorted(glob.glob(os.path.expandvars(
        r"%LOCALAPPDATA%\Python\pythoncore-3*\pythonw.exe")), reverse=True)
    for c in cands:
        if c and os.path.isfile(c) and "WindowsApps" not in c:
            return c
    return None


window = {"proc": None}


class CLAUDEJANELA_OT_open_window(bpy.types.Operator):
    bl_idname = "claude_janela.open_window"
    bl_label = "Abrir janela do Claude"
    bl_description = ("Abre o chat numa janela propria, por cima do Blender, com caixa "
                      "de texto de verdade")

    def execute(self, context):
        import os
        import subprocess
        p = window["proc"]
        if p is not None and p.poll() is None:
            self.report({"INFO"}, "A janela do Claude ja esta aberta")
            return {"FINISHED"}
        py = find_pythonw()
        if not py:
            self.report({"ERROR"}, "Nao achei o Python do Windows (pythonw.exe)")
            return {"CANCELLED"}
        port, token = start()
        script = os.path.join(os.path.dirname(__file__), "janela", "chat_window.py")
        window["proc"] = subprocess.Popen([py, "-I", script, str(port), token])
        return {"FINISHED"}


classes = (CLAUDEJANELA_OT_open_window,)
