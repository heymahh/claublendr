"""Campo de varias linhas dentro do painel.

O Blender nao tem campo de texto multilinha no painel, entao o texto e
desenhado como linhas do proprio painel e um operador modal captura o teclado
enquanto voce digita: Enter pula linha, Ctrl+Enter envia, Esc sai."""
import textwrap

import bpy

ed = {"active": False, "caret": 0}
CARET = "│"  # barra fina que marca onde o texto entra
MIN_LINES = 5
MAX_LINES = 14


def get_text(context):
    return context.window_manager.claude_janela_prompt


def set_text(context, s):
    context.window_manager.claude_janela_prompt = s


def _line_start(s, i):
    return s.rfind("\n", 0, i) + 1


def _line_end(s, i):
    j = s.find("\n", i)
    return len(s) if j < 0 else j


def apply_key(s, c, ev_type, unicode, ctrl, clipboard="", alt=False):
    """Edita o texto s com o cursor em c. Devolve (s, c, acao)."""
    if ev_type in {"RET", "NUMPAD_ENTER"}:
        if ctrl:
            return s, c, "send"
        return s[:c] + "\n" + s[c:], c + 1, None
    if ev_type == "ESC":
        return s, c, "exit"
    if ev_type == "BACK_SPACE":
        if c == 0:
            return s, c, None
        if ctrl:
            j = c
            while j > 0 and s[j - 1] == " ":
                j -= 1
            while j > 0 and s[j - 1] not in " \n":
                j -= 1
            return s[:j] + s[c:], j, None
        return s[:c - 1] + s[c:], c - 1, None
    if ev_type == "DEL":
        return s[:c] + s[c + 1:], c, None
    if ev_type == "LEFT_ARROW":
        return s, max(0, c - 1), None
    if ev_type == "RIGHT_ARROW":
        return s, min(len(s), c + 1), None
    if ev_type == "HOME":
        return s, (0 if ctrl else _line_start(s, c)), None
    if ev_type == "END":
        return s, (len(s) if ctrl else _line_end(s, c)), None
    if ev_type in {"UP_ARROW", "DOWN_ARROW"}:
        st = _line_start(s, c)
        col = c - st
        if ev_type == "UP_ARROW":
            if st == 0:
                return s, 0, None
            prev = _line_start(s, st - 1)
            return s, min(prev + col, st - 1), None
        en = _line_end(s, c)
        if en >= len(s):
            return s, len(s), None
        nxt_end = _line_end(s, en + 1)
        return s, min(en + 1 + col, nxt_end), None
    if ctrl and ev_type == "V":
        clip = clipboard.replace("\r\n", "\n").replace("\r", "\n")
        return s[:c] + clip + s[c:], c + len(clip), None
    if ctrl and ev_type == "A":
        return s, len(s), None
    if unicode and (not ctrl or alt) and (unicode >= " " or unicode == "\t"):
        return s[:c] + unicode + s[c:], c + len(unicode), None
    return s, c, "ignore"


def display_lines(s, caret, width, show_caret):
    """Quebra o texto em linhas para o painel, com o cursor no lugar certo."""
    if show_caret:
        s = s[:caret] + CARET + s[caret:]
    out, caret_row = [], 0
    for para in s.split("\n"):
        wrapped = textwrap.wrap(para, width, drop_whitespace=False,
                                replace_whitespace=False) or [""]
        for w in wrapped:
            if CARET in w:
                caret_row = len(out)
            out.append(w)
    # mostra no maximo MAX_LINES, acompanhando o cursor
    if len(out) > MAX_LINES:
        start = max(0, min(caret_row - MAX_LINES + 2, len(out) - MAX_LINES))
        out = out[start:start + MAX_LINES]
    while len(out) < MIN_LINES:
        out.append("")
    return out


def redraw_ui():
    for win in bpy.context.window_manager.windows:
        for area in win.screen.areas:
            if area.type == "VIEW_3D":
                for r in area.regions:
                    if r.type == "UI":
                        r.tag_redraw()


PASS_TYPES = {"MOUSEMOVE", "INBETWEEN_MOUSEMOVE", "WHEELUPMOUSE", "WHEELDOWNMOUSE",
              "MIDDLEMOUSE", "TRACKPADPAN", "TRACKPADZOOM", "TIMER", "WINDOW_DEACTIVATE",
              "LEFT_SHIFT", "RIGHT_SHIFT", "LEFT_CTRL", "RIGHT_CTRL", "LEFT_ALT",
              "RIGHT_ALT", "OSKEY"}


class CLAUDEJANELA_OT_type(bpy.types.Operator):
    bl_idname = "claude_janela.type"
    bl_label = "Escrever mensagem"
    bl_description = ("Clique para escrever. Enter pula linha, Ctrl+Enter envia, "
                      "Esc ou clique fora para sair")

    def invoke(self, context, event):
        if ed["active"]:
            return {"CANCELLED"}
        r = context.region
        self.box = (r.x, r.y, r.x + r.width, r.y + r.height)
        ed["active"] = True
        ed["caret"] = len(get_text(context))
        context.window_manager.modal_handler_add(self)
        redraw_ui()
        return {"RUNNING_MODAL"}

    def finish(self):
        ed["active"] = False
        redraw_ui()

    def inside(self, event):
        x0, y0, x1, y1 = self.box
        return x0 <= event.mouse_x <= x1 and y0 <= event.mouse_y <= y1

    def modal(self, context, event):
        if not ed["active"]:
            return {"FINISHED"}
        if event.type in PASS_TYPES:
            return {"PASS_THROUGH"}
        if event.type in {"LEFTMOUSE", "RIGHTMOUSE"}:
            if event.value == "PRESS" and not self.inside(event):
                self.finish()
                return {"FINISHED", "PASS_THROUGH"}
            return {"PASS_THROUGH"}
        if event.value not in {"PRESS", "NOTHING"} and event.type != "TEXTINPUT":
            return {"RUNNING_MODAL"}
        s = get_text(context)
        c = min(ed["caret"], len(s))
        s2, c2, act = apply_key(s, c, event.type, event.unicode, event.ctrl,
                                context.window_manager.clipboard, event.alt)
        if act == "exit":
            self.finish()
            return {"FINISHED"}
        if act == "send":
            self.finish()
            bpy.ops.claude_janela.send()
            return {"FINISHED"}
        if act == "ignore":
            if event.ctrl or event.oskey or event.type.startswith("F"):
                return {"PASS_THROUGH"}
            return {"RUNNING_MODAL"}
        if s2 != s:
            set_text(context, s2)
        ed["caret"] = c2
        redraw_ui()
        return {"RUNNING_MODAL"}


def draw(layout, context, width):
    """Desenha o campo de varias linhas (clicavel) dentro do painel."""
    s = get_text(context)
    active = ed["active"]
    box = layout.box()
    if not s and not active:
        # vazio: uma area grande inteira clicavel
        col = box.column()
        col.scale_y = 5.0
        col.operator("claude_janela.type", text="Escreva sua mensagem...",
                     icon="GREASEPENCIL", emboss=False)
        return box
    col = box.column(align=True)
    for line in display_lines(s, ed["caret"], width, active):
        row = col.row(align=True)
        row.alignment = "LEFT"
        row.operator("claude_janela.type", text=line or " ", emboss=False)
    hint = box.row()
    hint.active = False
    if active:
        hint.label(text="Enter: nova linha  ·  Ctrl+Enter: enviar  ·  Esc: sair")
    else:
        hint.label(text="Clique no texto para continuar escrevendo")
    return box


classes = (CLAUDEJANELA_OT_type,)
