"""Claude Chat: painel na barra lateral (N) do 3D Viewport que conversa com o
Claude Code instalado no PC (login da assinatura) e mexe na cena pelo MCP."""
import json
import os
import textwrap

import bpy

WORKDIR = os.path.join(bpy.utils.user_resource("CONFIG"), "claude_janela")
STATE_FILE = os.path.join(WORKDIR, "conversa.json")
TEXT_NAME = "Claude - conversa"
DRAFT_NAME = "Claude - mensagem"

from . import runner as rn  # noqa: E402
from . import images, targets  # noqa: E402

SUGESTOES = [
    ("Material", "MATERIAL", "Troque o material/acabamento para "),
    ("Cor", "COLOR", "Mude a cor para "),
    ("Posicao", "ORIENTATION_GLOBAL", "Mova/gire para "),
    ("Medidas", "FIXED_SIZE", "Ajuste as medidas para "),
    ("Luz", "LIGHT", "Ajuste a iluminacao: "),
    ("Novo movel", "ADD", "Crie um movel novo: "),
]

state = {"history": [], "session_id": None, "status": ""}
RUN = rn.Runner(WORKDIR)


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            data = json.load(f)
        state["history"] = data.get("history", [])
        state["session_id"] = data.get("session_id")
    except (OSError, ValueError):
        pass


def save_state():
    os.makedirs(WORKDIR, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({"history": state["history"][-200:],
                   "session_id": state["session_id"]}, f, ensure_ascii=False, indent=1)


def add(who, text):
    state["history"].append([who, text])
    sync_text_block()


def sync_text_block():
    txt = bpy.data.texts.get(TEXT_NAME)
    if txt is None:
        return
    lines = []
    for who, text in state["history"]:
        lines.append("%s:\n%s\n" % (who, text))
    txt.from_string("\n".join(lines))


def redraw():
    wm = bpy.context.window_manager
    for win in wm.windows:
        for area in win.screen.areas:
            if area.type in {"VIEW_3D", "TEXT_EDITOR"}:
                area.tag_redraw()


def poll_events():
    changed = False
    while True:
        try:
            kind, val = RUN.events.get_nowait()
        except Exception:  # queue.Empty
            break
        changed = True
        if kind == "text":
            add("Claude", val)
        elif kind == "tool":
            from .api import PASSOS
            if val not in PASSOS and val[:1].isupper():
                continue  # ferramentas internas do Claude Code, nao interessam
            passo = PASSOS.get(val, "Usando %s" % val.replace("_", " "))
            state["status"] = passo + "..."
            state.setdefault("steps", []).append(passo)
        elif kind == "error":
            if state["history"] and state["history"][-1] == ["Claude", val]:
                state["history"].pop()
            if "authenticate" in val or "Not logged in" in val or "login" in val.lower():
                auth.st["logged"] = False
                val += ("\n\nO Claude Code precisa de login. Abra o PowerShell, rode "
                        "'claude auth login', entre com sua conta do Claude e tente de novo.")
            add("Erro", val)
        elif kind == "done":
            if val:
                state["session_id"] = val
            state["status"] = ""
            state["steps"] = []
            save_state()
    if changed:
        redraw()
    return 0.3 if (RUN.busy or not RUN.events.empty()) else None


def prefs():
    return bpy.context.preferences.addons[__package__].preferences


class CLAUDEJANELA_Prefs(bpy.types.AddonPreferences):
    bl_idname = __package__
    claude_path: bpy.props.StringProperty(
        name="Claude Code (claude.exe)", subtype="FILE_PATH",
        description="Vazio = detectar sozinho")
    mcp_path: bpy.props.StringProperty(
        name="Servidor MCP do Blender (blender-mcp.exe)", subtype="FILE_PATH",
        description="Vazio = usar o que o app do Claude instalou")
    model: bpy.props.StringProperty(
        name="Modelo", description="Vazio = padrao da sua assinatura (ex.: sonnet, opus)")

    def draw(self, context):
        col = self.layout.column()
        col.prop(self, "claude_path")
        col.prop(self, "mcp_path")
        col.prop(self, "model")
        col.label(text="Detectado: %s" % (rn.find_claude() or "Claude Code nao encontrado"))
        col.label(text="Detectado: %s" % (rn.find_blender_mcp() or "blender-mcp nao encontrado"))


class CLAUDEJANELA_OT_send(bpy.types.Operator):
    bl_idname = "claude_janela.send"
    bl_label = "Enviar"
    bl_description = "Envia a mensagem para o Claude"

    def execute(self, context):
        wm = context.window_manager
        draft = bpy.data.texts.get(DRAFT_NAME)
        long_msg = draft.as_string().strip() if draft else ""
        msg = "\n".join(x for x in (long_msg, wm.claude_janela_prompt.strip()) if x)
        if not msg and not images.anexos:
            self.report({"WARNING"}, "Escreva um pedido primeiro")
            return {"CANCELLED"}
        if not msg:
            msg = "Veja a(s) imagem(ns) anexada(s)."
        if RUN.busy:
            self.report({"WARNING"}, "O Claude ainda esta respondendo")
            return {"CANCELLED"}
        p = prefs()
        claude = bpy.path.abspath(p.claude_path) if p.claude_path else rn.find_claude()
        mcp = bpy.path.abspath(p.mcp_path) if p.mcp_path else rn.find_blender_mcp()
        if not claude or not mcp:
            add("Erro", "Nao achei o %s. Configure o caminho nas preferencias do add-on."
                % ("Claude Code" if not claude else "servidor MCP do Blender"))
            return {"CANCELLED"}
        ctx = targets.describe(context, wm.claude_janela_target)
        imgs = list(images.anexos)
        shown = msg
        if ctx:
            shown = "%s\n(%s)" % (msg, ctx.split("\n", 1)[1].strip().replace("\n", " "))
        if imgs:
            shown += "\n[+%d imagem(ns)]" % len(imgs)
        add("Voce", shown)
        wm.claude_janela_prompt = ""
        if draft:
            draft.clear()
        images.anexos.clear()
        state["status"] = "Pensando..."
        state["steps"] = []
        RUN.start(ctx + msg, state["session_id"], claude, mcp, p.model.strip(), imgs)
        if not bpy.app.timers.is_registered(poll_events):
            bpy.app.timers.register(poll_events, first_interval=0.3)
        save_state()
        return {"FINISHED"}


class CLAUDEJANELA_OT_new(bpy.types.Operator):
    bl_idname = "claude_janela.new"
    bl_label = "Nova conversa"
    bl_description = "Comeca uma conversa nova (o Claude esquece a anterior)"

    def execute(self, context):
        RUN.cancel()
        state.update(history=[], session_id=None, status="")
        save_state()
        sync_text_block()
        return {"FINISHED"}


class CLAUDEJANELA_OT_cancel(bpy.types.Operator):
    bl_idname = "claude_janela.cancel"
    bl_label = "Parar"
    bl_description = "Interrompe a resposta atual"

    def execute(self, context):
        RUN.cancel()
        return {"FINISHED"}


class CLAUDEJANELA_OT_open_text(bpy.types.Operator):
    bl_idname = "claude_janela.open_text"
    bl_label = "Ver conversa inteira"
    bl_description = "Abre a conversa completa no Text Editor (da pra copiar o texto)"

    def execute(self, context):
        if TEXT_NAME not in bpy.data.texts:
            bpy.data.texts.new(TEXT_NAME)
        sync_text_block()
        txt = bpy.data.texts[TEXT_NAME]
        for area in context.screen.areas:
            if area.type == "TEXT_EDITOR":
                area.spaces.active.text = txt
                return {"FINISHED"}
        self.report({"INFO"}, "Abra um Text Editor e escolha '%s'" % TEXT_NAME)
        return {"FINISHED"}


class CLAUDEJANELA_OT_compose(bpy.types.Operator):
    bl_idname = "claude_janela.compose"
    bl_label = "Escrever pedido"
    bl_description = "Abre uma janela larga para escrever o pedido com calma"

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=720, confirm_text="Enviar")

    def draw(self, context):
        col = self.layout.column()
        col.scale_y = 1.4
        col.prop(context.window_manager, "claude_janela_prompt", text="")
        self.layout.label(text="Texto bem longo, com varias linhas? Use 'Texto longo' no painel.",
                          icon="INFO")

    def execute(self, context):
        return bpy.ops.claude_janela.send()


class CLAUDEJANELA_OT_long_text(bpy.types.Operator):
    bl_idname = "claude_janela.long_text"
    bl_label = "Texto longo"
    bl_description = ("Abre uma janela de texto com varias linhas. Escreva la e "
                      "depois clique Enviar no painel")

    def execute(self, context):
        txt = bpy.data.texts.get(DRAFT_NAME) or bpy.data.texts.new(DRAFT_NAME)
        bpy.ops.wm.window_new()
        win = context.window_manager.windows[-1]
        area = win.screen.areas[0]
        area.type = "TEXT_EDITOR"
        sp = area.spaces.active
        sp.text = txt
        sp.show_word_wrap = True
        sp.font_size = 14
        return {"FINISHED"}


class CLAUDEJANELA_OT_suggest(bpy.types.Operator):
    bl_idname = "claude_janela.suggest"
    bl_label = "Sugestao"
    bl_description = "Comeca o pedido com esta frase"
    text: bpy.props.StringProperty()

    def execute(self, context):
        from . import editor
        wm = context.window_manager
        wm.claude_janela_prompt = self.text + wm.claude_janela_prompt
        editor.ed["caret"] = len(self.text)
        return bpy.ops.claude_janela.type("INVOKE_DEFAULT")


class CLAUDEJANELA_OT_focus_target(bpy.types.Operator):
    bl_idname = "claude_janela.focus_target"
    bl_label = "Mostrar no viewport"
    bl_description = "Seleciona e enquadra o movel escolhido"

    def execute(self, context):
        obj = context.window_manager.claude_janela_target.objeto
        if obj is None or obj.name not in context.view_layer.objects:
            return {"CANCELLED"}
        if context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        context.view_layer.objects.active = obj
        for area in context.screen.areas:
            if area.type == "VIEW_3D":
                region = next(r for r in area.regions if r.type == "WINDOW")
                with context.temp_override(area=area, region=region):
                    bpy.ops.view3d.view_selected()
                break
        return {"FINISHED"}


from . import ui, editor, auth, bridge  # noqa: E402

classes = (CLAUDEJANELA_Prefs, targets.ClaudeJanelaTarget, CLAUDEJANELA_OT_send,
           CLAUDEJANELA_OT_new, CLAUDEJANELA_OT_cancel, CLAUDEJANELA_OT_open_text,
           CLAUDEJANELA_OT_compose, CLAUDEJANELA_OT_long_text, CLAUDEJANELA_OT_suggest,
           CLAUDEJANELA_OT_focus_target, *images.classes, *ui.classes, *editor.classes, *auth.classes, *bridge.classes)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    wm = bpy.types.WindowManager
    wm.claude_janela_prompt = bpy.props.StringProperty(
        name="Mensagem", description="Escreva para o Claude")
    wm.claude_janela_target = bpy.props.PointerProperty(type=targets.ClaudeJanelaTarget)
    load_state()
    auth.check_status()
    bpy.app.timers.register(auth._redraw_later, first_interval=1.0)


def unregister():
    bridge.stop()
    p = bridge.window["proc"]
    if p is not None and p.poll() is None:
        p.terminate()
    RUN.cancel()
    if bpy.app.timers.is_registered(poll_events):
        bpy.app.timers.unregister(poll_events)
    del bpy.types.WindowManager.claude_janela_target
    del bpy.types.WindowManager.claude_janela_prompt
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
