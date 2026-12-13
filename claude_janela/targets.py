"""Escolha do alvo do pedido: ambiente (colecao), movel (objeto) e componente."""
import bpy

_cache = {"amb": [], "comp": []}  # o Blender exige guardar os itens de enum dinamicos


def ambiente_items(self, context):
    items = [("TODOS", "Cena inteira", "Sem restringir a um ambiente")]
    for coll in bpy.data.collections:
        if coll.objects or coll.children:
            items.append((coll.name, coll.name, "Ambiente / colecao"))
    _cache["amb"] = items
    return items


def objeto_poll(self, obj):
    amb = self.ambiente
    if amb == "TODOS":
        return True
    coll = bpy.data.collections.get(amb)
    return coll is not None and obj.name in coll.all_objects


def componente_items(self, context):
    items = [("INTEIRO", "Objeto inteiro", "O movel ou objeto todo")]
    obj = self.objeto
    if obj is not None:
        for i, slot in enumerate(obj.material_slots):
            if slot.material:
                items.append(("MAT:%s" % slot.material.name, "Material: %s" % slot.material.name, ""))
        for m in obj.modifiers:
            items.append(("MOD:%s" % m.name, "Modificador: %s" % m.name, ""))
        for ch in obj.children:
            items.append(("FILHO:%s" % ch.name, "Peca: %s" % ch.name, ""))
    _cache["comp"] = items
    return items


class ClaudeJanelaTarget(bpy.types.PropertyGroup):
    usar_alvo: bpy.props.BoolProperty(
        name="Focar em um alvo", default=False,
        description="Diz ao Claude exatamente o que voce quer mudar")
    ambiente: bpy.props.EnumProperty(name="Ambiente", items=ambiente_items)
    objeto: bpy.props.PointerProperty(
        name="Movel/objeto", type=bpy.types.Object, poll=objeto_poll)
    componente: bpy.props.EnumProperty(name="Componente", items=componente_items)
    usar_selecao: bpy.props.BoolProperty(
        name="Usar o que esta selecionado", default=False,
        description="Manda os objetos selecionados no viewport como alvo")


def _obj_info(obj):
    d = obj.dimensions
    colls = ", ".join(c.name for c in obj.users_collection)
    return "'%s' (tipo %s, colecao %s, medidas %.2f x %.2f x %.2f m)" % (
        obj.name, obj.type, colls, d.x, d.y, d.z)


def describe(context, tgt):
    """Texto de contexto que vai junto com o pedido."""
    parts = []
    if tgt.usar_selecao:
        sel = list(context.selected_objects)[:20]
        if sel:
            parts.append("Objetos selecionados no viewport: " +
                         "; ".join(_obj_info(o) for o in sel) + ".")
    if tgt.usar_alvo:
        if tgt.ambiente != "TODOS":
            parts.append("Ambiente (colecao): '%s'." % tgt.ambiente)
        if tgt.objeto is not None:
            parts.append("Movel/objeto alvo: %s." % _obj_info(tgt.objeto))
            comp = tgt.componente
            if comp.startswith("MAT:"):
                parts.append("Mudar so o material '%s' desse objeto." % comp[4:])
            elif comp.startswith("MOD:"):
                parts.append("Mudar so o modificador '%s' desse objeto." % comp[4:])
            elif comp.startswith("FILHO:"):
                parts.append("Mudar so a peca '%s' (filha desse objeto)." % comp[6:])
    if not parts:
        return ""
    return "[Contexto escolhido no painel]\n" + "\n".join(parts) + "\n\n"


def draw(layout, context, tgt):
    box = layout.box()
    row = box.row()
    row.prop(tgt, "usar_alvo", icon="RESTRICT_SELECT_OFF")
    if tgt.usar_alvo:
        col = box.column(align=True)
        col.prop(tgt, "ambiente", text="", icon="OUTLINER_COLLECTION")
        col.prop(tgt, "objeto", text="", icon="OBJECT_DATA")
        if tgt.objeto is not None:
            col.prop(tgt, "componente", text="", icon="MATERIAL")
            box.operator("claude_janela.focus_target", icon="ZOOM_SELECTED")
    n = len(context.selected_objects)
    box.prop(tgt, "usar_selecao", text="Usar selecao do viewport (%d)" % n)
