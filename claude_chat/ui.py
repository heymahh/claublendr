"""Interface no estilo de uma janela do Claude: conversa em cima, caixa de
mensagem embaixo, extras escondidos no botao '+'."""
import os
import textwrap

import bpy

from . import images


def _core():
    from . import RUN, SUGESTOES, state, DRAFT_NAME
    return RUN, SUGESTOES, state, DRAFT_NAME


def _wrap(text, width):
    out = []
    for para in text.splitlines() or [""]:
        out.extend(textwrap.wrap(para, width) or [""])
    return out


def _chars(context, margin=4):
    scale = context.preferences.system.ui_scale
    return max(18, int(context.region.width / (6.3 * scale)) - margin)


def draw_empty(layout, context, sugestoes):
    col = layout.column(align=True)
    col.separator(factor=2)
    r = col.row()
    r.alignment = "CENTER"
    r.label(text="Como posso ajudar?", icon="LIGHT_SUN")
    col.separator(factor=1.5)
    grid = layout.grid_flow(columns=2, even_columns=True, align=True)
    for label, icon, text in sugestoes:
        op = grid.operator("claude_chat.suggest", text=label, icon=icon, emboss=True)
        op.text = text
    layout.separator(factor=2)


def draw_message(layout, who, text, width):
    if who == "Voce":
        # mensagem do usuario: caixa a direita, como no app
        row = layout.row()
        row.separator(factor=3)
        box = row.box()
        col = box.column(align=True)
        col.scale_y = 0.8
        for line in _wrap(text, width - 6):
            col.label(text=line)
    elif who == "Erro":
        box = layout.box()
        box.alert = True
        col = box.column(align=True)
        col.scale_y = 0.8
        col.label(text="Algo deu errado", icon="ERROR")
        for line in _wrap(text, width):
            col.label(text=line)
    else:
        col = layout.column(align=True)
        col.label(text="Claude", icon="LIGHT_SUN")
        sub = col.column(align=True)
        sub.scale_y = 0.8
        for line in _wrap(text, width):
            sub.label(text=line)
    layout.separator(factor=0.6)


def target_label(tgt):
    if not tgt.usar_alvo:
        return None
    if tgt.objeto is not None:
        comp = tgt.componente
        extra = "" if comp == "INTEIRO" else " · " + comp.split(":", 1)[-1]
        return tgt.objeto.name + extra
    if tgt.ambiente != "TODOS":
        return tgt.ambiente
    return None


def draw_chips(layout, context, draft_name):
    wm = context.window_manager
    tgt = wm.claude_chat_target
    chips = []
    lbl = target_label(tgt)
    if lbl:
        chips.append((lbl, "OBJECT_DATA", "claude_chat.clear_target"))
    if tgt.usar_selecao and context.selected_objects:
        chips.append(("%d selecionado(s)" % len(context.selected_objects),
                      "RESTRICT_SELECT_OFF", "claude_chat.clear_target"))
    if images.anexos:
        chips.append(("%d imagem(ns)" % len(images.anexos), "IMAGE_DATA",
                      "claude_chat.clear_images"))
    for text, icon, op in chips:
        row = layout.row(align=True)
        row.scale_y = 0.85
        row.label(text=text, icon=icon)
        row.operator(op, text="", icon="X", emboss=False)


class CLAUDECHAT_OT_clear_target(bpy.types.Operator):
    bl_idname = "claude_chat.clear_target"
    bl_label = "Tirar alvo"
    bl_description = "Tira o foco do ambiente/movel escolhido"

    def execute(self, context):
        tgt = context.window_manager.claude_chat_target
        tgt.usar_alvo = False
        tgt.usar_selecao = False
        return {"FINISHED"}


class CLAUDECHAT_OT_clear_draft(bpy.types.Operator):
    bl_idname = "claude_chat.clear_draft"
    bl_label = "Apagar texto longo"
    bl_description = "Descarta o texto longo que ainda nao foi enviado"

    def execute(self, context):
        from . import DRAFT_NAME
        t = bpy.data.texts.get(DRAFT_NAME)
        if t:
            t.clear()
        return {"FINISHED"}


class CLAUDECHAT_PT_more(bpy.types.Panel):
    """Menu do botao '+': anexos, texto longo e alvo."""
    bl_label = "Adicionar ao pedido"
    bl_idname = "CLAUDECHAT_PT_more"
    bl_space_type = "VIEW_3D"
    bl_region_type = "HEADER"
    bl_ui_units_x = 13

    def draw(self, context):
        from . import targets
        layout = self.layout
        col = layout.column(align=True)
        col.operator("claude_chat.add_image", text="Anexar imagem", icon="IMAGE_DATA")
        col.operator("claude_chat.capture", text="Print da vista", icon="RESTRICT_VIEW_OFF")
        layout.separator()
        layout.label(text="Focar em", icon="RESTRICT_SELECT_OFF")
        targets.draw(layout, context, context.window_manager.claude_chat_target)
        from . import auth
        if auth.st["logged"]:
            layout.separator()
            layout.label(text="Conta", icon="USER")
            auth.account_row(layout)


class CLAUDECHAT_PT_panel(bpy.types.Panel):
    bl_label = "Claublendr"
    bl_idname = "CLAUDECHAT_PT_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Claublendr Painel"

    def draw_header(self, context):
        self.layout.label(text="", icon="LIGHT_SUN")

    def draw_header_preset(self, context):
        row = self.layout.row(align=True)
        row.operator("claude_chat.open_text", text="", icon="TEXT", emboss=False)
        row.operator("claude_chat.new", text="", icon="ADD", emboss=False)

    def draw(self, context):
        RUN, sugestoes, state, draft_name = _core()
        layout = self.layout
        from . import auth
        if auth.draw(layout):
            return
        width = _chars(context)
        hist = state["history"][-8:]
        if not hist:
            draw_empty(layout, context, sugestoes)
        else:
            if len(state["history"]) > len(hist):
                r = layout.row()
                r.alignment = "CENTER"
                r.operator("claude_chat.open_text", text="Ver mensagens anteriores",
                           icon="TRIA_UP", emboss=False)
            for who, text in hist:
                draw_message(layout, who, text, width)
        if state["status"]:
            r = layout.row()
            r.enabled = False
            r.label(text=state["status"], icon="SORTTIME")
        self.draw_composer(layout, context, RUN, draft_name)

    def draw_composer(self, layout, context, run, draft_name):
        from . import editor
        box = layout.box()
        draw_chips(box, context, draft_name)
        editor.draw(box, context, _chars(context, 8))
        row = box.row(align=True)
        row.popover(panel="CLAUDECHAT_PT_more", text="", icon="ADD")
        row.separator()
        sub = row.row(align=True)
        sub.alignment = "RIGHT"
        sub.scale_x = 1.3
        if run.busy:
            sub.operator("claude_chat.cancel", text="Parar", icon="SNAP_FACE")
        else:
            sub.operator("claude_chat.send", text="Enviar", icon="SORT_DESC")


def draw_chips_inline(row, context):
    """Versao compacta das etiquetas, para o cabecalho da caixa de mensagem."""
    tgt = context.window_manager.claude_chat_target
    lbl = target_label(tgt)
    if lbl:
        row.label(text=lbl, icon="OBJECT_DATA")
        row.operator("claude_chat.clear_target", text="", icon="X", emboss=False)
    if tgt.usar_selecao and context.selected_objects:
        row.label(text="%d selecionado(s)" % len(context.selected_objects),
                  icon="RESTRICT_SELECT_OFF")
    if images.anexos:
        row.label(text="%d imagem(ns)" % len(images.anexos), icon="IMAGE_DATA")
        row.operator("claude_chat.clear_images", text="", icon="X", emboss=False)


classes = (CLAUDECHAT_OT_clear_target, CLAUDECHAT_OT_clear_draft,
           CLAUDECHAT_PT_more, CLAUDECHAT_PT_panel)
