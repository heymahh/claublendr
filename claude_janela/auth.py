"""Login do Claude Code pela interface: mostra se esta conectado e abre o login
da assinatura (claude auth login --claudeai) numa janela propria."""
import json
import subprocess
import threading

import bpy

from . import runner as rn

st = {"logged": None, "checking": False, "login_proc": None, "email": ""}


def _claude():
    from . import prefs
    p = prefs()
    return bpy.path.abspath(p.claude_path) if p.claude_path else rn.find_claude()


def _check_worker(exe):
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        out = subprocess.run([exe, "auth", "status"], env=rn.clean_env(),
                             capture_output=True, timeout=30, creationflags=flags)
        data = json.loads(out.stdout.decode("utf-8", "replace") or "{}")
        st["logged"] = bool(data.get("loggedIn"))
        st["email"] = data.get("email", "") or ""
    except Exception:  # noqa: BLE001
        st["logged"] = False
    finally:
        st["checking"] = False


def check_status():
    """Consulta o status em segundo plano (nao trava o Blender)."""
    exe = _claude()
    if not exe or st["checking"]:
        if not exe:
            st["logged"] = False
        return
    st["checking"] = True
    threading.Thread(target=_check_worker, args=(exe,), daemon=True).start()


def _logout_worker(exe):
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run([exe, "auth", "logout"], env=rn.clean_env(),
                       capture_output=True, timeout=30, creationflags=flags)
    except Exception:  # noqa: BLE001
        pass
    st["email"] = ""
    st["checking"] = False
    check_status()


def logout():
    """Sai da conta do Claude Code (claude auth logout), em segundo plano."""
    exe = _claude()
    if not exe:
        return False
    st["logged"] = None
    st["checking"] = True
    threading.Thread(target=_logout_worker, args=(exe,), daemon=True).start()
    return True


def _poll_login():
    """Enquanto a janela de login estiver aberta, confere o status a cada 3 s."""
    from . import redraw
    proc = st["login_proc"]
    check_status()
    redraw()
    if st["logged"]:
        st["login_proc"] = None
        return None
    if proc is not None and proc.poll() is not None:
        # a janela fechou: confere uma ultima vez
        st["login_proc"] = None
        bpy.app.timers.register(lambda: (check_status(), redraw(), None)[-1],
                                first_interval=2.0)
        return None
    return 3.0


class CLAUDEJANELA_OT_login(bpy.types.Operator):
    bl_idname = "claude_janela.login"
    bl_label = "Entrar com sua conta Claude"
    bl_description = ("Abre o login da sua assinatura do Claude no navegador. "
                      "Se pedir um codigo, cole na janelinha que abrir")

    def execute(self, context):
        exe = _claude()
        if not exe:
            self.report({"ERROR"}, "Claude Code nao encontrado no PC")
            return {"CANCELLED"}
        flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        st["login_proc"] = subprocess.Popen([exe, "auth", "login", "--claudeai"],
                                            env=rn.clean_env(), creationflags=flags)
        if not bpy.app.timers.is_registered(_poll_login):
            bpy.app.timers.register(_poll_login, first_interval=3.0)
        return {"FINISHED"}


class CLAUDEJANELA_OT_check_login(bpy.types.Operator):
    bl_idname = "claude_janela.check_login"
    bl_label = "Verificar conexao"
    bl_description = "Confere de novo se o Claude Code esta conectado"

    def execute(self, context):
        check_status()
        bpy.app.timers.register(_redraw_later, first_interval=2.0)
        return {"FINISHED"}


class CLAUDEJANELA_OT_logout(bpy.types.Operator):
    bl_idname = "claude_janela.logout"
    bl_label = "Sair da conta do Claude?"
    bl_description = ("Desconecta a sua conta do Claude Code neste computador. "
                      "Para usar de novo, clique em Entrar")

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        from . import RUN
        if RUN.busy:
            self.report({"WARNING"}, "Espere o Claude terminar a resposta antes de sair")
            return {"CANCELLED"}
        if not logout():
            self.report({"ERROR"}, "Claude Code nao encontrado no PC")
            return {"CANCELLED"}
        bpy.app.timers.register(_redraw_later, first_interval=1.0)
        return {"FINISHED"}


def account_row(layout):
    """Linha com a conta conectada e o botao Sair."""
    if not st["logged"]:
        return
    row = layout.row(align=True)
    sub = row.row(align=True)
    sub.active = False
    sub.label(text=st["email"] or "Conta conectada", icon="USER")
    row.operator("claude_janela.logout", text="Sair", icon="QUIT", emboss=False)


def _redraw_later():
    from . import redraw
    redraw()
    return 1.0 if st["checking"] else None


def draw(layout):
    """Cartao de login, so aparece quando nao esta conectado."""
    if st["logged"]:
        return False
    box = layout.box()
    col = box.column(align=True)
    if st["logged"] is None or st["checking"]:
        col.label(text="Verificando sua conta...", icon="SORTTIME")
        return True
    col.label(text="Conecte sua conta do Claude", icon="USER")
    sub = col.column(align=True)
    sub.active = False
    sub.label(text="Usa sua assinatura, sem API paga.")
    if st["login_proc"] is not None:
        sub.label(text="Termine o login no navegador.")
        sub.label(text="Vou conferir sozinho a cada 3 segundos.")
    row = box.row()
    row.scale_y = 1.6
    row.operator("claude_janela.login", text="Entrar", icon="URL")
    box.operator("claude_janela.check_login", text="Já entrei, verificar", icon="FILE_REFRESH",
                 emboss=False)
    return True


classes = (CLAUDEJANELA_OT_login, CLAUDEJANELA_OT_check_login, CLAUDEJANELA_OT_logout)
