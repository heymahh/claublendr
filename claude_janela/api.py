"""Comandos que a janela de chat pode pedir ao Blender (rodam no thread principal)."""
import os

import bpy

from . import auth, images, targets

PASSOS = {
    "get_objects_summary": "Lendo a cena",
    "get_object_detail_summary": "Olhando os detalhes do objeto",
    "execute_blender_code": "Executando no Blender",
    "get_screenshot_of_window_as_image": "Olhando a tela do Blender",
    "get_screenshot_of_area_as_image": "Olhando a vista",
    "render_viewport_to_path": "Gerando uma imagem da vista",
    "render_thumbnail_to_path": "Gerando uma miniatura",
    "search_api_docs": "Consultando a documentacao",
    "get_python_api_docs": "Consultando a documentacao",
    "search_manual_docs": "Consultando o manual",
    "jump_to_view3d_object_by_name": "Indo ate o objeto",
    "WebSearch": "Pesquisando na internet",
    "WebFetch": "Abrindo o link",
}


def _core():
    import sys
    return sys.modules[__package__]


def _override():
    """Contexto com a janela e o 3D Viewport principais, para rodar operadores."""
    wm = bpy.context.window_manager
    win = wm.windows[0]
    area = max((a for a in win.screen.areas if a.type == "VIEW_3D"),
               key=lambda a: a.width * a.height, default=None)
    kw = {"window": win, "screen": win.screen}
    if area:
        kw.update(area=area, region=next(r for r in area.regions if r.type == "WINDOW"))
    return kw


def op_state(args):
    core = _core()
    st = core.state
    tgt = bpy.context.window_manager.claude_janela_target
    from . import ui
    return {
        "history": st["history"][-80:],
        "status": st["status"],
        "steps": st.get("steps", []),
        "busy": core.RUN.busy,
        "logged": auth.st["logged"],
        "login_open": auth.st["login_proc"] is not None,
        "email": auth.st["email"],
        "target": ui.target_label(tgt) or "",
        "selection": len(bpy.context.view_layer.objects.selected) if tgt.usar_selecao else 0,
        "images": [os.path.basename(p).split("_", 1)[-1] for p in images.anexos],
    }


def op_send(args):
    text = (args.get("text") or "").strip()
    if not text and not images.anexos:
        return {"sent": False}
    wm = bpy.context.window_manager
    wm.claude_janela_prompt = text
    with bpy.context.temp_override(**_override()):
        r = bpy.ops.claude_janela.send()
    return {"sent": "FINISHED" in r}


def op_cancel(args):
    _core().RUN.cancel()
    return {}


def op_new(args):
    with bpy.context.temp_override(**_override()):
        bpy.ops.claude_janela.new()
    return {}


def op_add_image(args):
    path = args.get("path", "")
    if not os.path.isfile(path):
        raise RuntimeError("Arquivo nao encontrado")
    images.anexos.append(images.preparar(path))
    return {}


def op_capture(args):
    with bpy.context.temp_override(**_override()):
        bpy.ops.claude_janela.capture()
    return {}


def op_clear_images(args):
    images.anexos.clear()
    return {}


def op_targets(args):
    """Listas para os seletores de alvo da janela."""
    wm = bpy.context.window_manager
    tgt = wm.claude_janela_target
    ctx = bpy.context
    amb = [i[0] for i in targets.ambiente_items(tgt, ctx)]
    sel_amb = args.get("ambiente", tgt.ambiente)
    if sel_amb == "TODOS":
        objs = [o.name for o in bpy.context.view_layer.objects]
    else:
        coll = bpy.data.collections.get(sel_amb)
        objs = [o.name for o in coll.all_objects] if coll else []
    comps = [("INTEIRO", "Objeto inteiro")]
    obj = bpy.data.objects.get(args.get("objeto", tgt.objeto.name if tgt.objeto else ""))
    if obj:
        comps += [("MAT:%s" % s.material.name, "Material: %s" % s.material.name)
                  for s in obj.material_slots if s.material]
        comps += [("MOD:%s" % m.name, "Modificador: %s" % m.name) for m in obj.modifiers]
        comps += [("FILHO:%s" % c.name, "Peca: %s" % c.name) for c in obj.children]
    return {"ambientes": amb, "objetos": sorted(objs)[:400], "componentes": comps,
            "atual": {"usar": tgt.usar_alvo, "ambiente": tgt.ambiente,
                      "objeto": tgt.objeto.name if tgt.objeto else "",
                      "componente": tgt.componente, "selecao": tgt.usar_selecao}}


def op_set_target(args):
    tgt = bpy.context.window_manager.claude_janela_target
    tgt.usar_alvo = bool(args.get("usar", True))
    tgt.ambiente = args.get("ambiente") or "TODOS"
    tgt.objeto = bpy.data.objects.get(args.get("objeto") or "")
    comp = args.get("componente") or "INTEIRO"
    try:
        tgt.componente = comp
    except TypeError:
        tgt.componente = "INTEIRO"
    tgt.usar_selecao = bool(args.get("selecao", False))
    _core().redraw()
    return {}


def op_clear_target(args):
    tgt = bpy.context.window_manager.claude_janela_target
    tgt.usar_alvo = False
    tgt.usar_selecao = False
    return {}


def op_login(args):
    with bpy.context.temp_override(**_override()):
        bpy.ops.claude_janela.login()
    return {}


def op_logout(args):
    if _core().RUN.busy:
        raise RuntimeError("Espere o Claude terminar a resposta antes de sair")
    if not auth.logout():
        raise RuntimeError("Claude Code nao encontrado no PC")
    return {}


def op_check_login(args):
    auth.check_status()
    return {}


OPS = {n[3:]: f for n, f in globals().items() if n.startswith("op_")}
