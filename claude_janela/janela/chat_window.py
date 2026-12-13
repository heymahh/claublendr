"""Janela de chat do Claude que flutua por cima do Blender.

Roda num Python do sistema (tkinter) e conversa com o add-on do Blender por
HTTP local. Uso: pythonw chat_window.py <porta> <token>"""
import json
import os
import tempfile
import time
import queue
import sys
import threading
import tkinter as tk
import urllib.request
from tkinter import filedialog, ttk

PORT, TOKEN = int(sys.argv[1]), sys.argv[2]

BG = "#262624"
PANEL = "#30302e"
INPUT = "#1f1e1d"
TEXT = "#ececec"
MUTED = "#9b9a95"
BUBBLE = "#3d3d3a"
ACCENT_SOFT = "#4b3a31"  # balao das suas mensagens
ACCENT = "#d97757"
ERROR = "#e5786d"
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff")
FONT = ("Segoe UI", 11)
FONT_SMALL = ("Segoe UI", 9)
FONT_BOLD = ("Segoe UI Semibold", 11)


def call(op, **args):
    """Chama um comando no Blender. Devolve data ou levanta erro."""
    body = json.dumps({"token": TOKEN, "op": op, "args": args}).encode("utf-8")
    req = urllib.request.Request("http://127.0.0.1:%d/" % PORT, data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=25) as r:
        res = json.loads(r.read().decode("utf-8"))
    if not res.get("ok"):
        raise RuntimeError(res.get("error", "erro"))
    return res.get("data")


def logo_image(size):
    """Logo do Claublendr: balao de conversa com um cubo 3D e uma faisca."""
    from PIL import Image, ImageDraw
    S = 8
    big = size * S
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    # balao: gradiente laranja recortado pela mascara do balao com rabinho
    mask = Image.new("L", (big, big), 0)
    m = ImageDraw.Draw(mask)
    m.rounded_rectangle([0, 0, big - 1, big * 0.84], radius=big * 0.26, fill=255)
    m.polygon([(big * 0.16, big * 0.70), (big * 0.42, big * 0.80), (big * 0.10, big * 0.99)], fill=255)
    grad = Image.new("RGBA", (1, big))
    top, bot = (244, 154, 108), (196, 82, 52)
    for y in range(big):
        t = y / (big - 1)
        grad.putpixel((0, y), tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)) + (255,))
    img.paste(grad.resize((big, big)), (0, 0), mask)
    d = ImageDraw.Draw(img)
    # cubo isometrico com tres faces de tons diferentes
    cx, cy, s = big * 0.45, big * 0.44, big * 0.25
    k = 0.866
    T = (cx, cy - s); L = (cx - s * k, cy - s / 2); R = (cx + s * k, cy - s / 2)
    M = (cx, cy); LB = (cx - s * k, cy + s / 2); RB = (cx + s * k, cy + s / 2); B = (cx, cy + s)
    d.polygon([T, R, M, L], fill=(255, 255, 255, 255))
    d.polygon([L, M, B, LB], fill=(255, 226, 210, 255))
    d.polygon([M, R, RB, B], fill=(255, 196, 170, 255))
    # faisca de 4 pontas no canto
    sx, sy, r = big * 0.78, big * 0.20, big * 0.11
    q = 0.22
    d.polygon([(sx, sy - r), (sx + r * q, sy - r * q), (sx + r, sy), (sx + r * q, sy + r * q),
               (sx, sy + r), (sx - r * q, sy + r * q), (sx - r, sy), (sx - r * q, sy - r * q)],
              fill=(255, 255, 255, 255))
    sx, sy, r = big * 0.84, big * 0.42, big * 0.045
    d.polygon([(sx, sy - r), (sx + r * q, sy - r * q), (sx + r, sy), (sx + r * q, sy + r * q),
               (sx, sy + r), (sx - r * q, sy + r * q), (sx - r, sy), (sx - r * q, sy - r * q)],
              fill=(255, 255, 255, 230))
    return img.resize((size, size), Image.LANCZOS)


def app_logo(size):
    from PIL import ImageTk
    return ImageTk.PhotoImage(logo_image(size))


class ThinScrollbar(tk.Canvas):
    """Barra de rolagem fina e discreta: some quando nao precisa e clareia no hover."""

    def __init__(self, parent, command, width=6):
        super().__init__(parent, width=width + 4, bg=BG, highlightthickness=0, bd=0)
        self.command = command
        self.w = width
        self.first, self.last = 0.0, 1.0
        self.color, self.hover = "#3a3a37", "#5a5955"
        self.thumb = None
        self.drag_y = None
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Enter>", lambda e: self.itemconfig("thumb", fill=self.hover))
        self.bind("<Leave>", lambda e: self.itemconfig("thumb", fill=self.color))
        self.bind("<ButtonPress-1>", self.press)
        self.bind("<B1-Motion>", self.motion)
        self.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag_y", None))

    def set(self, first, last):
        self.first, self.last = float(first), float(last)
        self.redraw()

    def redraw(self):
        self.delete("thumb")
        if self.last - self.first >= 0.999:
            return  # tudo cabe: sem barra
        h = self.winfo_height()
        y0 = max(2, self.first * h)
        y1 = min(h - 2, max(y0 + 24, self.last * h))
        x0, x1 = 2, 2 + self.w
        r = self.w / 2
        self.create_oval(x0, y0, x1, y0 + 2 * r, fill=self.color, width=0, tags="thumb")
        self.create_oval(x0, y1 - 2 * r, x1, y1, fill=self.color, width=0, tags="thumb")
        self.create_rectangle(x0, y0 + r, x1, y1 - r, fill=self.color, width=0, tags="thumb")

    def press(self, e):
        h = max(1, self.winfo_height())
        if self.first * h <= e.y <= self.last * h:
            self.drag_y = e.y - self.first * h
        else:
            self.command("moveto", max(0.0, e.y / h - (self.last - self.first) / 2))

    def motion(self, e):
        if self.drag_y is not None:
            h = max(1, self.winfo_height())
            self.command("moveto", max(0.0, (e.y - self.drag_y) / h))


class Worker:
    """Faz as chamadas fora do thread da interface, para a janela nunca travar."""

    def __init__(self, root):
        self.root = root
        self.results = queue.Queue()

    def run(self, op, cb=None, **args):
        def go():
            try:
                data, err = call(op, **args), None
            except Exception as e:  # noqa: BLE001
                data, err = None, str(e)
            self.results.put((cb, data, err))
        threading.Thread(target=go, daemon=True).start()

    def pump(self):
        while True:
            try:
                cb, data, err = self.results.get_nowait()
            except queue.Empty:
                break
            if cb:
                cb(data, err)
        self.root.after(80, self.pump)


class App:
    def __init__(self, root):
        self.root = root
        self.w = Worker(root)
        self.last_hist = None
        self.bubbles = []
        self.state = {}
        self.fails = 0
        root.title("Claublendr")
        root.configure(bg=BG)
        sw = root.winfo_screenwidth()
        root.geometry("440x680+%d+80" % (sw - 500))
        root.minsize(340, 360)
        root.attributes("-topmost", True)
        self.build_header()
        foot = tk.Frame(self.root, bg=BG)
        foot.pack(side="bottom", fill="x", padx=14, pady=(0, 6))
        tk.Label(foot, text="Claublendr by Mauricio Steiguer @heymahh",
                 bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(side="bottom", pady=(4, 0))
        coffee = tk.Label(foot, text="\u2615 Buy me a coffee", bg="#FFDD00", fg="#000000",
                          font=("Segoe UI Semibold", 8), padx=8, pady=2, cursor="hand2")
        coffee.pack(side="bottom")
        coffee.bind("<Button-1>", lambda e: __import__("webbrowser").open(
            "https://buymeacoffee.com/heymahh"))
        self.build_login()
        self.build_messages()
        self.build_composer()
        self.w.pump()
        self.poll()

    # ---------- cabecalho ----------
    def build_header(self):
        h = tk.Frame(self.root, bg=BG)
        h.pack(fill="x", padx=14, pady=(10, 4))
        try:
            self.logo = app_logo(26)
            self.icon = app_logo(64)
            self.small_logo = app_logo(16)
            self.root.iconphoto(True, self.icon)
            tk.Label(h, image=self.logo, bg=BG).pack(side="left", padx=(0, 8))
            title = "Claublendr"
        except Exception:  # noqa: BLE001 (sem Pillow: usa o simbolo de texto)
            title = "Claublendr"
        tk.Label(h, text=title, bg=BG, fg=TEXT, font=("Segoe UI Semibold", 14)
                 ).pack(side="left")
        self.pin = tk.BooleanVar(value=True)
        gear = tk.Menubutton(h, text="\u2699", bg=BG, fg=MUTED, font=("Segoe UI Symbol", 15),
                             relief="flat", activebackground=PANEL, activeforeground=TEXT,
                             cursor="hand2", padx=6, bd=0, highlightthickness=0)
        gmenu = tk.Menu(gear, tearoff=0, bg=PANEL, fg=TEXT, activebackground=BUBBLE,
                        activeforeground=TEXT, selectcolor=ACCENT, font=FONT)
        gmenu.add_checkbutton(label="Sempre por cima", variable=self.pin,
                              command=self.toggle_pin)
        gmenu.add_separator()
        self.gmenu, self.account_key = gmenu, None
        self.update_account_menu(None, "")
        gear["menu"] = gmenu
        gear.pack(side="right")
        self.btn(h, "Nova conversa", self.new_chat, small=True).pack(side="right", padx=6)
        self.target_bar = tk.Frame(self.root, bg=BG)
        self.target_bar.pack(fill="x", padx=14)
        self.target_lbl = tk.Label(self.target_bar, text="", bg=PANEL, fg=TEXT,
                                   font=FONT_SMALL, padx=8, pady=3)
        self.target_x = tk.Label(self.target_bar, text="\u2715", bg=PANEL, fg=MUTED,
                                 font=FONT_SMALL, padx=6, pady=3, cursor="hand2")
        self.target_x.bind("<Button-1>", lambda e: self.w.run("clear_target"))
        self.target_lbl.bind("<Button-1>", lambda e: self.open_target())

    def update_account_menu(self, logged, email):
        """Itens de conta no fim do menu da engrenagem: conta, Entrar ou Sair."""
        key = (logged, email)
        if key == self.account_key:
            return
        self.account_key = key
        m = self.gmenu
        m.delete(2, "end")  # 0 = Sempre por cima, 1 = separador
        if logged:
            m.add_command(label=email or "Conta conectada", state="disabled")
            m.add_command(label="Sair da conta", command=self.logout)
        elif logged is False:
            m.add_command(label="Entrar com sua conta Claude", command=self.login)
        else:
            m.add_command(label="Verificando a conta...", state="disabled")

    def logout(self):
        from tkinter import messagebox
        if self.state.get("busy"):
            messagebox.showinfo("Claublendr", "Espere o Claude terminar a resposta antes de sair.",
                                parent=self.root)
            return
        if messagebox.askyesno("Sair da conta",
                               "Sair da sua conta do Claude neste computador?\n\n"
                               "O Claude Code fica desconectado ate voce clicar em Entrar de novo.",
                               parent=self.root):
            self.w.run("logout", lambda d, e: e and messagebox.showerror(
                "Claublendr", e, parent=self.root))

    def toggle_pin(self):
        self.root.attributes("-topmost", self.pin.get())

    def btn(self, parent, text, cmd, small=False, accent=False):
        return tk.Button(parent, text=text, command=cmd, relief="flat", bd=0,
                         bg=ACCENT if accent else PANEL, fg="#ffffff" if accent else TEXT,
                         activebackground="#c4643f" if accent else BUBBLE,
                         activeforeground="#ffffff", font=FONT_SMALL if small else FONT_BOLD,
                         padx=10, pady=3 if small else 5, cursor="hand2")

    # ---------- login ----------
    def build_login(self):
        f = self.login_frame = tk.Frame(self.root, bg=BG)
        tk.Label(f, text="Conecte sua conta do Claude", bg=BG, fg=TEXT,
                 font=("Segoe UI Semibold", 14)).pack(pady=(80, 6))
        tk.Label(f, text="Usa sua assinatura, sem API paga.", bg=BG, fg=MUTED,
                 font=FONT).pack()
        self.login_hint = tk.Label(f, text="", bg=BG, fg=MUTED, font=FONT_SMALL,
                                   wraplength=320, justify="center")
        self.login_hint.pack(pady=8)
        self.btn(f, "Entrar", self.login, accent=True).pack(pady=6, ipadx=20)
        self.btn(f, "J\u00e1 entrei, verificar", lambda: self.w.run("check_login"),
                 small=True).pack()

    def login(self):
        self.w.run("login")
        self.login_hint.config(text="Termine o login no navegador. Se aparecer um codigo, "
                                    "cole na janelinha preta e aperte Enter.")

    # ---------- mensagens ----------
    def build_messages(self):
        f = self.msg_frame = tk.Frame(self.root, bg=BG)
        self.msgs = tk.Text(f, bg=BG, fg=TEXT, font=FONT, wrap="word", bd=0,
                            highlightthickness=0, padx=14, pady=10, cursor="arrow",
                            spacing1=2, spacing3=2)
        sb = ThinScrollbar(f, command=self.msgs.yview)
        def on_scroll(first, last):
            sb.set(first, last)
            self.update_down_btn(float(last))
        self.msgs.configure(yscrollcommand=on_scroll)
        # seta para ir ate a ultima mensagem (aparece quando voce sobe na conversa)
        self.down_btn = tk.Label(f, text="\u2193", bg=BUBBLE, fg=TEXT,
                                 font=("Segoe UI Semibold", 14), padx=10, pady=2,
                                 cursor="hand2")
        self.down_btn.bind("<Button-1>", lambda e: self.msgs.see("end"))
        sb.pack(side="right", fill="y")
        self.msgs.pack(side="left", fill="both", expand=True)
        t = self.msgs
        t.tag_configure("user", background=BUBBLE, lmargin1=70, lmargin2=70, rmargin=4,
                        spacing1=6, spacing3=6)
        t.tag_configure("name", foreground=ACCENT, font=FONT_BOLD, spacing1=2)
        t.tag_configure("gap", font=("Segoe UI", 4))
        t.tag_configure("claude", lmargin1=2, lmargin2=2, spacing3=4)
        t.tag_configure("step", foreground=MUTED, font=("Segoe UI", 9, "italic"),
                        lmargin1=6, lmargin2=6)
        t.tag_configure("error", foreground=ERROR, lmargin1=2, lmargin2=2)
        t.tag_configure("hello", foreground=MUTED, justify="center", font=("Segoe UI", 13),
                        spacing1=120)
        # permite selecionar e copiar, mas nao editar
        t.bind("<Key>", lambda e: None if (e.state & 4 and e.keysym.lower() in "ca") else "break")

    def claude_name(self, t):
        t.insert("end", "\n", "name")
        if getattr(self, "small_logo", None):
            t.image_create("end", image=self.small_logo, padx=2)
        t.insert("end", " Claude\n", "name")

    def update_down_btn(self, last):
        if last < 0.995:
            self.down_btn.place(relx=1.0, rely=1.0, x=-30, y=-12, anchor="se")
            self.down_btn.lift()
        else:
            self.down_btn.place_forget()

    # ---------- baloes ----------
    def split_user(self, text):
        """Separa o pedido do texto tecnico de contexto que o painel anexa."""
        import re
        imgs = re.search(r"\n\[\+(\d+) imagem\(ns\)\]\s*$", text)
        n_img = int(imgs.group(1)) if imgs else 0
        if imgs:
            text = text[:imgs.start()]
        ctx = ""
        m = re.search(r"\n\((.*)\)\s*$", text, re.S)
        if m and ("Objetos selecionados" in m.group(1) or "Ambiente" in m.group(1)
                  or "alvo" in m.group(1)):
            names = re.findall(r"'([^']+)'", m.group(1))
            ctx = ", ".join(dict.fromkeys(n for n in names if "(" not in n))[:90]
            text = text[:m.start()]
        return text.strip(), ctx, n_img

    def bubble(self, side, text, bg, fg=TEXT, extra=None, small=None):
        t = self.msgs
        W = max(260, t.winfo_width())
        row = tk.Frame(t, bg=BG)
        tk.Frame(row, bg=BG, width=W - 34, height=1).pack()
        anchor = "e" if side == "right" else "w"
        box = tk.Frame(row, bg=bg, padx=12, pady=8)
        box.pack(anchor=anchor, padx=(40, 0) if side == "right" else (0, 30))
        if small:
            tk.Label(box, text=small, bg=bg, fg=MUTED, font=FONT_SMALL, justify="left",
                     wraplength=int(W * 0.70)).pack(anchor="w")
        lbl = tk.Label(box, text=text, bg=bg, fg=fg, font=FONT, justify="left",
                       wraplength=int(W * (0.68 if side == "right" else 0.80)))
        if text:
            lbl.pack(anchor="w")
        if extra:
            tk.Label(box, text=extra, bg=bg, fg=MUTED, font=FONT_SMALL, justify="left",
                     wraplength=int(W * 0.70)).pack(anchor="w", pady=(4, 0))
        for w in (box, lbl):
            w.bind("<Button-3>", lambda e, s=text: self.copy_menu(e, s))
            w.bind("<MouseWheel>", lambda e: t.yview_scroll(int(-e.delta / 120), "units"))
        row.bind("<MouseWheel>", lambda e: t.yview_scroll(int(-e.delta / 120), "units"))
        t.window_create("end", window=row)
        t.insert("end", "\n")
        self.bubbles.append((row, side))

    def copy_menu(self, event, text):
        m = tk.Menu(self.root, tearoff=0, bg=PANEL, fg=TEXT, activebackground=BUBBLE,
                    activeforeground=TEXT, font=FONT)

        def copy():
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
        m.add_command(label="Copiar texto", command=copy)
        m.tk_popup(event.x_root, event.y_root)

    def claude_header(self):
        t = self.msgs
        t.insert("end", "\n", "gap")
        if getattr(self, "small_logo", None):
            t.image_create("end", image=self.small_logo, padx=2)
        t.insert("end", " Claude\n", "name")

    def render(self, st):
        hist = st.get("history", [])
        W = self.msgs.winfo_width()
        key = json.dumps([hist, st.get("steps"), st.get("busy"), st.get("status"), W // 40])
        if key == self.last_hist:
            return
        self.last_hist = key
        t = self.msgs
        at_end = t.yview()[1] > 0.98
        t.configure(state="normal")
        for row, _ in getattr(self, "bubbles", []):
            row.destroy()
        self.bubbles = []
        t.delete("1.0", "end")
        if not hist:
            t.insert("end", "Como posso ajudar?\n", "hello")
        prev = None
        for who, text in hist[-60:]:
            if who == "Voce":
                msg, ctx, n_img = self.split_user(text)
                extra = []
                if ctx:
                    extra.append("\U0001F3AF " + ctx)
                if n_img:
                    extra.append("\U0001F5BC %d imagem(ns)" % n_img)
                t.insert("end", "\n", "gap")
                self.bubble("right", msg, ACCENT_SOFT, extra="  ".join(extra) or None)
            elif who == "Erro":
                if prev != "Claude":
                    self.claude_header()
                self.bubble("left", text.strip(), PANEL, fg=ERROR, small="Algo deu errado")
            else:
                if prev != "Claude":
                    self.claude_header()
                self.bubble("left", text.strip().replace("**", "").replace("`", ""), PANEL)
            prev = "Claude" if who in ("Claude", "Erro") else who
        if st.get("busy"):
            if prev != "Claude":
                self.claude_header()
            grouped = []
            for s_ in st.get("steps", []):
                if grouped and grouped[-1][0] == s_:
                    grouped[-1][1] += 1
                else:
                    grouped.append([s_, 1])
            steps = "\n".join("\u2713 " + g + (" (%dx)" % n if n > 1 else "")
                              for g, n in grouped[-6:])
            self.bubble("left", (st.get("status") or "Pensando...") , PANEL, fg=MUTED,
                        small=steps or None)
        if at_end or st.get("busy") or not getattr(self, "_opened", False):
            self._opened = True
            t.update_idletasks()
            t.see("end")
            # os baloes so sabem a altura depois de desenhados: rola de novo
            self.root.after(150, lambda: t.see("end"))
            self.root.after(400, lambda: t.see("end"))

    # ---------- caixa de mensagem ----------
    def build_composer(self):
        c = self.composer = tk.Frame(self.root, bg=PANEL, padx=10, pady=8)
        self.note = tk.Label(c, text="", bg=PANEL, fg=ERROR, font=FONT_SMALL, anchor="w")
        self.note.pack(fill="x")
        self.chips = tk.Frame(c, bg=PANEL)
        self.chips.pack(fill="x")
        self.input = tk.Text(c, height=4, bg=INPUT, fg=TEXT, insertbackground=TEXT,
                             font=FONT, wrap="word", bd=0, highlightthickness=1,
                             highlightbackground=BUBBLE, highlightcolor=ACCENT,
                             padx=10, pady=8, undo=True, maxundo=-1)
        self.input.pack(fill="both", expand=True, pady=(4, 6))
        self.input.bind("<Control-Return>", self.send)
        self.input.bind("<Control-KP_Enter>", self.send)
        self.input.bind("<Control-v>", self.paste)
        self.input.bind("<Control-V>", self.paste)
        self.input.bind("<Shift-Insert>", self.paste)
        row = tk.Frame(c, bg=PANEL)
        row.pack(fill="x")
        plus = tk.Menubutton(row, text="+", bg=PANEL, fg=TEXT, font=("Segoe UI", 14),
                             relief="flat", activebackground=BUBBLE, activeforeground=TEXT,
                             cursor="hand2", padx=6)
        menu = tk.Menu(plus, tearoff=0, bg=PANEL, fg=TEXT, activebackground=BUBBLE,
                       activeforeground=TEXT, font=FONT)
        menu.add_command(label="Anexar imagem...", command=self.add_image)
        menu.add_command(label="Print da vista do Blender", command=lambda: self.w.run(
            "capture", lambda d, e: self.refresh()))
        menu.add_separator()
        menu.add_command(label="Focar em ambiente / movel...", command=self.open_target)
        menu.add_command(label="Usar o que esta selecionado", command=lambda: self.w.run(
            "set_target", lambda d, e: self.refresh(), usar=False, selecao=True))
        plus["menu"] = menu
        plus.pack(side="left")
        tk.Label(row, text="Enter pula linha \u00b7 Ctrl+Enter envia", bg=PANEL, fg=MUTED,
                 font=FONT_SMALL).pack(side="left", padx=8)
        self.send_btn = self.btn(row, "Enviar", self.send, accent=True)
        self.send_btn.pack(side="right")

    def send(self, event=None):
        if self.state.get("busy"):
            self.w.run("cancel")
            return "break"
        text = self.input.get("1.0", "end-1c")
        if not text.strip() and not self.state.get("images"):
            return "break"
        self.input.delete("1.0", "end")
        self.input.edit_reset()
        self.w.run("send", lambda d, e: self.refresh(), text=text)
        return "break"

    def new_chat(self):
        self.w.run("new", lambda d, e: self.refresh())

    def add_image(self):
        paths = filedialog.askopenfilenames(
            parent=self.root, title="Escolha a imagem",
            filetypes=[("Imagens", "*.png *.jpg *.jpeg *.webp *.gif *.bmp *.tif *.tiff"),
                       ("WebP", "*.webp"), ("Todos os arquivos", "*.*")])
        for p in paths[:5]:
            self.w.run("add_image", self.image_added, path=p)

    def paste(self, event=None):
        """Ctrl+V: se a area de transferencia tiver imagem (print ou arquivo
        copiado no Explorer), anexa; se for texto, cola normalmente."""
        try:
            from PIL import ImageGrab
            clip = ImageGrab.grabclipboard()
        except Exception:  # noqa: BLE001
            clip = None
        if clip is None:
            return None  # texto: deixa o Tk colar
        if isinstance(clip, list):
            files = [f for f in clip if f.lower().endswith(IMG_EXT)]
            if not files:
                return None
            for f in files[:5]:
                self.w.run("add_image", self.image_added, path=f)
            return "break"
        path = os.path.join(tempfile.gettempdir(), "claude_colado_%d.png" % int(time.time() * 1000))
        img = clip.convert("RGBA") if clip.mode not in ("RGB", "RGBA") else clip
        img.save(path, "PNG")
        self.w.run("add_image", self.image_added, path=path)
        return "break"

    def image_added(self, data, err):
        if err:
            self.flash("Nao consegui anexar: " + err)
        self.refresh()

    def flash(self, text):
        self.note.config(text=text)
        self.root.after(6000, lambda: self.note.config(text=""))

    def draw_chips(self, st):
        for wdg in self.chips.winfo_children():
            wdg.destroy()
        imgs = st.get("images", [])
        if imgs:
            ch = tk.Frame(self.chips, bg=BUBBLE)
            ch.pack(side="left", padx=(0, 6))
            tk.Label(ch, text="\U0001F5BC %d imagem(ns)" % len(imgs), bg=BUBBLE, fg=TEXT,
                     font=FONT_SMALL, padx=6).pack(side="left")
            x = tk.Label(ch, text="\u2715", bg=BUBBLE, fg=MUTED, font=FONT_SMALL,
                         padx=4, cursor="hand2")
            x.pack(side="left")
            x.bind("<Button-1>", lambda e: self.w.run("clear_images",
                                                      lambda d, er: self.refresh()))

    # ---------- alvo ----------
    def open_target(self):
        self.w.run("targets", self._target_dialog)

    def _target_dialog(self, data, err):
        if err:
            return
        d = tk.Toplevel(self.root, bg=BG, padx=16, pady=12)
        d.title("Focar em")
        d.attributes("-topmost", True)
        d.transient(self.root)
        cur = data["atual"]
        vals = {}

        def combo(label, values, value):
            tk.Label(d, text=label, bg=BG, fg=MUTED, font=FONT_SMALL).pack(anchor="w")
            cb = ttk.Combobox(d, values=values, width=42, font=FONT)
            cb.set(value)
            cb.pack(fill="x", pady=(0, 8))
            return cb

        amb_names = ["Cena inteira" if a == "TODOS" else a for a in data["ambientes"]]
        amb = combo("Ambiente", amb_names, "Cena inteira" if cur["ambiente"] == "TODOS"
                    else cur["ambiente"])
        obj = combo("Movel / objeto", [""] + data["objetos"], cur["objeto"])
        comp_lbls = [c[1] for c in data["componentes"]]
        comp = combo("Componente", comp_lbls, dict(data["componentes"]).get(
            cur["componente"], "Objeto inteiro"))
        vals["comps"] = data["componentes"]

        def amb_key():
            v = amb.get()
            return "TODOS" if v in ("", "Cena inteira") else v

        def reload(*_):
            def done(dd, e):
                if e:
                    return
                obj["values"] = [""] + dd["objetos"]
                comp["values"] = [c[1] for c in dd["componentes"]]
                vals["comps"] = dd["componentes"]
                if comp.get() not in comp["values"]:
                    comp.set("Objeto inteiro")
            self.w.run("targets", done, ambiente=amb_key(), objeto=obj.get())
        amb.bind("<<ComboboxSelected>>", reload)
        obj.bind("<<ComboboxSelected>>", reload)

        def ok():
            key = next((k for k, lbl in vals["comps"] if lbl == comp.get()), "INTEIRO")
            self.w.run("set_target", lambda dd, e: self.refresh(), usar=True,
                       ambiente=amb_key(), objeto=obj.get(), componente=key)
            d.destroy()
        row = tk.Frame(d, bg=BG)
        row.pack(fill="x", pady=(6, 0))
        self.btn(row, "Usar este alvo", ok, accent=True).pack(side="right")
        self.btn(row, "Cancelar", d.destroy, small=True).pack(side="right", padx=8)

    # ---------- atualizacao ----------
    def refresh(self):
        self.w.run("state", self.apply_state)

    def poll(self):
        self.refresh()
        self.root.after(700, self.poll)

    def apply_state(self, st, err):
        if err:
            self.fails += 1
            if self.fails > 15:  # o Blender fechou
                self.root.destroy()
            return
        self.fails = 0
        self.state = st
        logged = st.get("logged")
        self.update_account_menu(logged, st.get("email", ""))
        if logged is False:
            self.msg_frame.pack_forget()
            self.composer.pack_forget()
            self.login_frame.pack(fill="both", expand=True)
            return
        self.login_frame.pack_forget()
        if not self.composer.winfo_ismapped():
            self.composer.pack(side="bottom", fill="x", padx=10, pady=10)
            self.msg_frame.pack(fill="both", expand=True)
        self.render(st)
        self.draw_chips(st)
        tgt = st.get("target") or ("%d selecionado(s)" % st["selection"]
                                   if st.get("selection") else "")
        if tgt:
            self.target_lbl.config(text="\U0001F3AF " + tgt)
            self.target_lbl.pack(side="left", pady=(2, 4))
            self.target_x.pack(side="left", pady=(2, 4))
        else:
            self.target_lbl.pack_forget()
            self.target_x.pack_forget()
        self.send_btn.config(text="Parar" if st.get("busy") else "Enviar")


def main():
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
