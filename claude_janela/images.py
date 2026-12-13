"""Imagens anexadas ao proximo pedido (arquivo do PC ou captura do viewport)."""
import os
import shutil
import time

import bpy
from bpy_extras.io_utils import ImportHelper

MAX_SIDE = 1568  # maior lado aceito sem perda pela API de imagens
MAX_BYTES = 3_500_000

anexos = []  # caminhos prontos para envio


def anexos_dir():
    from . import WORKDIR
    d = os.path.join(WORKDIR, "anexos")
    os.makedirs(d, exist_ok=True)
    return d


def preparar(src):
    """Copia para a pasta de anexos, reduzindo se for grande. Devolve o caminho."""
    ext = os.path.splitext(src)[1].lower()
    dst = os.path.join(anexos_dir(), "%d_%s" % (int(time.time() * 1000),
                                               os.path.basename(src)))
    img = bpy.data.images.load(src, check_existing=False)
    try:
        w, h = img.size
        grande = max(w, h) > MAX_SIDE or os.path.getsize(src) > MAX_BYTES
        if not grande and ext in {".png", ".jpg", ".jpeg", ".webp"}:
            shutil.copyfile(src, dst)
            return dst
        f = MAX_SIDE / max(w, h, 1)
        if f < 1:
            img.scale(max(1, int(w * f)), max(1, int(h * f)))
        dst = os.path.splitext(dst)[0] + ".jpg"
        img.filepath_raw = dst
        img.file_format = "JPEG"
        img.save()
        return dst
    finally:
        bpy.data.images.remove(img)


class CLAUDEJANELA_OT_add_image(bpy.types.Operator, ImportHelper):
    bl_idname = "claude_janela.add_image"
    bl_label = "Anexar imagem"
    bl_description = "Anexa uma foto ou referencia (PNG, JPG, WEBP) ao proximo pedido"
    filter_glob: bpy.props.StringProperty(default="*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.tif;*.tiff",
                                          options={"HIDDEN"})
    files: bpy.props.CollectionProperty(type=bpy.types.OperatorFileListElement,
                                        options={"HIDDEN", "SKIP_SAVE"})
    directory: bpy.props.StringProperty(subtype="DIR_PATH", options={"HIDDEN"})

    def execute(self, context):
        names = [f.name for f in self.files if f.name] or [os.path.basename(self.filepath)]
        for n in names[:5]:
            try:
                anexos.append(preparar(os.path.join(self.directory, n)))
            except Exception as e:  # noqa: BLE001
                self.report({"WARNING"}, "Nao abri %s: %s" % (n, e))
        return {"FINISHED"}


class CLAUDEJANELA_OT_capture(bpy.types.Operator):
    bl_idname = "claude_janela.capture"
    bl_label = "Print da vista"
    bl_description = "Anexa uma captura do 3D Viewport para o Claude ver o que voce esta vendo"

    def execute(self, context):
        area = context.area if context.area and context.area.type == "VIEW_3D" else None
        if area is None:
            area = next((a for a in context.screen.areas if a.type == "VIEW_3D"), None)
        if area is None:
            self.report({"WARNING"}, "Nenhum 3D Viewport aberto")
            return {"CANCELLED"}
        path = os.path.join(anexos_dir(), "vista_%d.png" % int(time.time() * 1000))
        with context.temp_override(area=area):
            bpy.ops.screen.screenshot_area(filepath=path)
        if os.path.isfile(path):
            anexos.append(preparar(path))
            os.remove(path)
        return {"FINISHED"}


class CLAUDEJANELA_OT_clear_images(bpy.types.Operator):
    bl_idname = "claude_janela.clear_images"
    bl_label = "Tirar imagens"
    bl_description = "Remove as imagens anexadas ao proximo pedido"

    def execute(self, context):
        anexos.clear()
        return {"FINISHED"}


def draw(layout):
    row = layout.row(align=True)
    row.operator("claude_janela.add_image", text="Imagem", icon="IMAGE_DATA")
    row.operator("claude_janela.capture", text="Print da vista", icon="RESTRICT_VIEW_OFF")
    if anexos:
        box = layout.box()
        r = box.row()
        r.label(text="%d imagem(ns) no proximo pedido" % len(anexos), icon="IMAGE_REFERENCE")
        r.operator("claude_janela.clear_images", text="", icon="X")
        for p in anexos[-5:]:
            box.label(text=os.path.basename(p).split("_", 1)[-1])


classes = (CLAUDEJANELA_OT_add_image, CLAUDEJANELA_OT_capture, CLAUDEJANELA_OT_clear_images)
