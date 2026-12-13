"""Roda o Claude Code CLI em segundo plano e devolve eventos por uma fila."""
import base64
import glob
import json
import os
import queue
import shutil
import subprocess
import threading

SYSTEM_PROMPT = (
    "Voce esta conversando com o usuario por um painel de chat dentro do Blender. "
    "Responda sempre em portugues do Brasil, de forma curta. "
    "Use as ferramentas do servidor MCP 'blender' para inspecionar e alterar a cena aberta. "
    "Inspecione a cena antes de mudar algo e nao apague nada sem o usuario pedir. "
    "Se o usuario mandar um link, o nome de um modelo ou de um produto (movel, "
    "eletrodomestico, luminaria etc.), use WebFetch para abrir o link e WebSearch para "
    "pesquisar medidas, formato, cores e materiais reais antes de modelar. "
    "Diga de onde tirou as medidas. Nao baixe nem execute arquivos da internet."
)


def find_claude():
    cands = [
        os.path.expandvars(r"%APPDATA%\npm\node_modules\@anthropic-ai\claude-code\bin\claude.exe"),
        os.path.expanduser(r"~\.local\bin\claude.exe"),
    ]
    for c in cands:
        if os.path.isfile(c) and os.path.getsize(c) > 1000:
            return c
    return shutil.which("claude.exe") or shutil.which("claude")


def find_blender_mcp():
    pat = os.path.expandvars(
        r"%LOCALAPPDATA%\Claude-Data\*\Claude Extensions\ant.dir.gh.blender.blender-mcp"
        r"\.venv\Scripts\blender-mcp.exe"
    )
    hits = glob.glob(pat)
    return hits[0] if hits else None


def clean_env():
    env = {k: v for k, v in os.environ.items()
           if not (k.startswith("CLAUDE") or k.startswith("ANTHROPIC"))}
    env["PYTHONIOENCODING"] = "utf-8"
    return env


MEDIA = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".webp": "image/webp", ".gif": "image/gif"}


def build_message(text, images=()):
    """Uma mensagem de usuario no formato stream-json, com texto e imagens."""
    content = []
    for path in images:
        mt = MEDIA.get(os.path.splitext(path)[1].lower())
        if not mt or not os.path.isfile(path):
            continue
        with open(path, "rb") as f:
            data = base64.b64encode(f.read()).decode("ascii")
        content.append({"type": "image",
                        "source": {"type": "base64", "media_type": mt, "data": data}})
    content.append({"type": "text", "text": text})
    msg = {"type": "user", "message": {"role": "user", "content": content}}
    return (json.dumps(msg) + "\n").encode("utf-8")


class Runner:
    """Um pedido por vez. Eventos na fila: ("status", txt), ("text", txt),
    ("tool", nome), ("done", session_id), ("error", txt)."""

    def __init__(self, workdir):
        self.workdir = workdir
        self.events = queue.Queue()
        self.proc = None
        self.thread = None

    @property
    def busy(self):
        return self.thread is not None and self.thread.is_alive()

    def write_mcp_config(self, mcp_exe):
        os.makedirs(self.workdir, exist_ok=True)
        path = os.path.join(self.workdir, "mcp.json")
        cfg = {"mcpServers": {"blender": {"command": mcp_exe, "args": []}}}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        return path

    def start(self, prompt, session_id, claude_exe, mcp_exe, model="", images=()):
        cfg = self.write_mcp_config(mcp_exe)
        cmd = [claude_exe, "-p", "--input-format", "stream-json",
               "--output-format", "stream-json", "--verbose",
               "--mcp-config", cfg, "--strict-mcp-config",
               "--allowedTools", "mcp__blender", "WebSearch", "WebFetch",
               "--append-system-prompt", SYSTEM_PROMPT]
        if model:
            cmd += ["--model", model]
        if session_id:
            cmd += ["--resume", session_id]
        self.thread = threading.Thread(target=self._run, args=(cmd, build_message(prompt, images)), daemon=True)
        self.thread.start()

    def cancel(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()

    def _run(self, cmd, prompt):
        put = self.events.put
        try:
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            self.proc = subprocess.Popen(
                cmd, cwd=self.workdir, env=clean_env(), creationflags=flags,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.proc.stdin.write(prompt)
            self.proc.stdin.close()
            session_id, final, is_error = None, None, False
            for raw in self.proc.stdout:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("{"):
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                t = ev.get("type")
                session_id = ev.get("session_id") or session_id
                if t == "assistant":
                    for c in ev.get("message", {}).get("content", []):
                        if c.get("type") == "text" and c.get("text", "").strip():
                            put(("text", c["text"].strip()))
                        elif c.get("type") == "tool_use":
                            put(("tool", c.get("name", "").replace("mcp__blender__", "")))
                elif t == "result":
                    final = ev.get("result") or ""
                    is_error = bool(ev.get("is_error"))
            err = self.proc.stderr.read().decode("utf-8", "replace").strip()
            self.proc.wait()
            if is_error:
                put(("error", final or err or "Erro desconhecido"))
            elif final is None:
                put(("error", err or "O Claude Code terminou sem resposta."))
            put(("done", session_id))
        except Exception as e:  # noqa: BLE001
            put(("error", "Nao consegui rodar o Claude Code: %s" % e))
            put(("done", None))
