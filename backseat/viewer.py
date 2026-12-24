"""Random access to individual frames without loading an episode into RAM."""

import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk, ImageOps


class Viewer:
    def __init__(self, app):
        self.app = app
        self.win = w = tk.Toplevel(app.root)
        w.title("Frame viewer")
        w.geometry("930x640")
        w.minsize(800, 420)
        w.configure(bg="#111a2c")
        self.sessions = app.db.sessions()
        top = ttk.Frame(w)
        top.pack(fill="x", padx=12, pady=10)
        ttk.Button(top, text="Go", command=self.jump, width=5).pack(side="right")
        self.position = ttk.Entry(top, width=10)
        self.position.pack(side="right", padx=4)
        self.position.bind("<Return>", self.jump)
        ttk.Label(top, text="Frame or #ID").pack(side="right", padx=5)
        self.choice = ttk.Combobox(
            top,
            state="readonly",
            values=[
                f"{s['series'] or 'Unfiled'}   /   {s['episode'] or s['source']}    {s['started'][:19]}"
                for s in self.sessions
            ],
        )
        self.choice.pack(fill="x", expand=True, side="left")
        self.choice.bind("<<ComboboxSelected>>", self.load)
        self.caption = tk.Label(w, bg="#111a2c", fg="white", font=("Segoe UI", 11))
        self.caption.pack(side="bottom", pady=6)
        controls = ttk.Frame(w)
        controls.pack(side="bottom", fill="x")
        self.start = tk.IntVar(value=1)
        self.end = tk.IntVar(value=1)
        for text, action in [
            ("< Prev", lambda: self.step(-1)),
            ("Next >", lambda: self.step(1)),
            ("Set start", lambda: self.mark(self.start)),
            ("Set end", lambda: self.mark(self.end)),
            ("Ask on range", self.ask),
            ("Review episode", self.review),
            ("Game study", self.study),
        ]:
            ttk.Button(controls, text=text, command=action).pack(
                side="left", padx=4, pady=8
            )
        self.slider = tk.Scale(
            w,
            from_=1,
            to=1,
            orient="horizontal",
            showvalue=False,
            command=self.show,
            bg="#111a2c",
            fg="white",
            troughcolor="#577cd2",
            highlightthickness=0,
        )
        self.slider.pack(side="bottom", fill="x", padx=12, pady=6)
        self.display = tk.Label(w, bg="#111a2c", fg="white")
        self.display.pack(expand=True, fill="both")
        w.bind("<Left>", lambda e: self.step(-1))
        w.bind("<Right>", lambda e: self.step(1))
        self.display.bind("<Configure>", lambda e: self.show())
        self.choice.current(
            next(
                (
                    i
                    for i, s in enumerate(self.sessions)
                    if s["session_id"] == app.s.session
                ),
                len(self.sessions) - 1,
            )
        )
        self.load()

    def load(self, *_):
        self.session = self.sessions[self.choice.current()]["session_id"]
        self.ids = self.app.db.visual_ids(self.session)
        self.start.set(1)
        self.end.set(len(self.ids))
        self.slider.config(to=max(1, len(self.ids)))
        self.slider.set(1)
        self.show()

    def jump(self, event=None):
        value = self.position.get().strip()
        try:
            n = (
                self.ids.index(int(value[1:])) + 1
                if value.startswith("#")
                else int(value)
            )
            if not 1 <= n <= len(self.ids):
                raise ValueError
        except ValueError:
            self.caption.config(
                text="Choose a frame number or archive #ID from this episode."
            )
            return
        self.slider.set(n)
        self.display.focus_set()
        self.show()

    def study(self):
        if not self.ids or not self.app.ready():
            return
        if not self.app.settings["images"].get():
            self.caption.config(
                text="Enable Attach frames in Settings for a visual study."
            )
            return
        self.ask()
        self.app.request(
            "Study the selected sequence as research for an original game. Make a chronological table of visual cues, "
            "actions and feedback with frame IDs and measured intervals when supported. Distinguish observed behavior from inferred inputs. "
            "Propose original mechanics, timing experiments and tests. Avoid copying characters or art."
        )

    def step(self, delta):
        self.slider.set(self.slider.get() + delta)
        self.show()
        return "break"

    def mark(self, var):
        var.set(self.slider.get())
        self.show()

    def show(self, *_):
        if not getattr(self, "ids", []):
            self.display.config(image="", text="No saved frames in this session.")
            self.caption.config(text="")
            return
        n = self.slider.get()
        r = self.app.db.get(self.ids[n - 1])
        path = self.app.archive.frame(r or {})
        if not path:
            self.display.config(image="", text="Frame unavailable")
            return
        size = max(32, self.display.winfo_width()), max(32, self.display.winfo_height())
        with Image.open(path) as image:
            self.photo = ImageTk.PhotoImage(ImageOps.contain(image, size))
        self.display.config(image=self.photo, text="")
        t = (r["evidence"] or [{}])[0].get("offset_seconds", 0)
        self.caption.config(
            text=f"{n:,} / {len(self.ids):,}      ID #{r['id']}      {t:.3f}s      Range {self.start.get()} to {self.end.get()}"
        )

    def ask(self, whole=False):
        if not self.ids or not self.app.ready():
            return
        a, b = sorted((self.start.get(), self.end.get()))
        self.app.s.session = self.session
        self.app.series.set(self.sessions[self.choice.current()]["series"] or "")
        self.app.range_ids = self.ids[a - 1 : b] if not whole else self.ids
        self.app.mode.set("Range")
        self.app.show("Companion")
        self.app.msg.set(
            f"{len(self.app.range_ids):,} frames selected. Enter your question below."
        )
        self.win.destroy()
        self.app.ask.focus_set()
        if whole:
            self.app.recap()

    def review(self):
        self.ask(True)
