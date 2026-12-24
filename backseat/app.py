"""Backseat Intelligence desktop."""

import json
import re
import os
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

from PIL import Image, ImageTk

from .core import Archive, data_dir, provider
from .perception import WhisperCppTranscriber, list_audio_devices, list_monitors
from .session import Session
from .viewer import Viewer
from .sequence import estimate
import shutil
from .handoff import (
    export_session,
    open_draft,
    open_thread,
    share_snapshot,
    transfer_parts,
)

WHITE = "#ffffff"
BG = "#f3f6fc"
INK = "#142545"
MUTED = "#516682"
BLUE = "#215ae6"
NAV = "#19191f"
SOFT = "#e5eeff"
FONT = "Segoe UI" if os.name == "nt" else "Helvetica"


def frame(parent, color=WHITE, **kw):
    return tk.Frame(parent, bg=color, **kw)


def label(parent, text, size=10, color=INK, bold=False, **kw):
    return tk.Label(
        parent,
        text=text,
        bg=parent["bg"],
        fg=color,
        font=(FONT, size, "bold" if bold else "normal"),
        anchor="w",
        justify="left",
        **kw,
    )


def button(parent, text, fn, primary=False):
    return tk.Button(
        parent,
        text=text,
        command=fn,
        bg=BLUE if primary else SOFT,
        fg=WHITE if primary else BLUE,
        font=(FONT, 10, "bold"),
        bd=0,
        relief="flat",
        activebackground="#b5d0ff",
        activeforeground=INK,
        cursor="hand2",
        padx=13,
        pady=7,
    )


class Desktop:
    def __init__(self, root):
        self.root = root
        root.title("Backseat Intelligence")
        root.geometry("1120x740")
        root.minsize(940, 680)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Unmap>", self.hide)
        self.archive = Archive(data_dir())
        self.db = self.archive.store
        self.s = Session(self.archive)
        self.mode = tk.StringVar(value="Episode")
        self.series = tk.StringVar()
        self.episode = tk.StringVar()
        self.every = tk.BooleanVar(value=True)
        self.range_ids = []
        self.photos = []
        self.latest_folder = None
        self.file = ""
        self.last = -100
        self.pending = None
        self.page = ""
        self.thumb = None
        self.prefs = self.archive.root / "settings.json"
        try:
            saved = json.loads(self.prefs.read_text(encoding="utf8"))
        except (OSError, ValueError):
            saved = {}
        defaults = dict(
            mode="Off",
            model="gpt-6.3-astra",
            cli="",
            first=True,
            excluded="vault, banking",
            whisper="",
            weights="",
        )
        self.settings = {
            k: (tk.BooleanVar if isinstance(v, bool) else tk.StringVar)(
                root, value=saved.get(k, v)
            )
            for k, v in defaults.items()
        }
        for k in ["consent", "images", "auto", "history"]:
            self.settings[k] = tk.BooleanVar(root, value=False)
        self.source = tk.StringVar(value="Media")
        self.devices = {"Off": None}
        self.audio = tk.StringVar(value="Off")
        self.display = tk.StringVar(value="Select display")
        self.monitors = {}
        self.query = tk.StringVar()
        self.layer = tk.StringVar(value="All layers")
        self.msg = tk.StringVar(
            value="Choose a source to begin. Your archive stays on this device."
        )
        self.state = tk.StringVar(value="●  Ready")
        self.stats = tk.StringVar()
        self.logo = ImageTk.PhotoImage(
            Image.open(Path(__file__).with_name("logo.png")).resize(
                (68, 68), Image.Resampling.LANCZOS
            )
        )
        root.iconphoto(True, self.logo)
        side = frame(root, NAV, width=185)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Label(side, image=self.logo, bg=NAV).pack(anchor="w", padx=13, pady=(22, 0))
        label(side, "Backseat", 19, WHITE, True).pack(anchor="w", padx=18)
        label(side, "Intelligence", 13, "#99bbff").pack(
            anchor="w", padx=18, pady=(0, 32)
        )
        self.nav = {}
        for name in ("Companion", "Timeline", "Memory", "Settings"):
            b = button(side, name, lambda n=name: self.show(n))
            b.config(anchor="w", padx=16, pady=11)
            b.pack(fill="x", padx=10, pady=2)
            self.nav[name] = b
        label(side, "", 10, "#b7c8ef", textvariable=self.stats).pack(
            side="bottom", pady=20
        )
        bar = frame(root, padx=22, pady=14)
        bar.pack(fill="x")
        self.indicator = label(bar, "", 11, BLUE, True, textvariable=self.state)
        self.indicator.pack(side="left")
        for title, fn in [
            ("Stop", self.stop),
            ("Pause", self.toggle),
            ("Start observing", self.start),
        ]:
            b = button(bar, title, fn, title.startswith("Start"))
            b.pack(side="right", padx=4)
            if title == "Pause":
                self.pausebtn = b
        footer = frame(root, WHITE, padx=16, pady=6)
        footer.pack(side="bottom", fill="x")
        label(footer, "", 10, MUTED, textvariable=self.msg, wraplength=720).pack(
            anchor="w"
        )
        self.body = frame(root, BG)
        self.body.pack(fill="both", expand=True, padx=24, pady=14)
        self.badge = tk.Toplevel(root)
        self.badge.withdraw()
        self.badge.overrideredirect(True)
        self.badge.attributes("-topmost", True)
        self.badge.geometry("+16+32")
        tk.Button(
            self.badge,
            text="●  Observing    ■ Stop",
            bg="#ae2038",
            fg="white",
            font=(FONT, 11, "bold"),
            padx=12,
            pady=5,
            command=self.stop,
        ).pack()
        self.pages = {}
        for name, make in zip(
            self.nav, [self.companion, self.timeline, self.memory, self.options]
        ):
            page = frame(self.body, BG)
            self.pages[name] = page
            label(page, name, 21, INK, True).pack(anchor="w", pady=(0, 12))
            make(page)
        self.show("Companion")
        self.tick()

    def show(self, name):
        for n, p in self.pages.items():
            p.pack_forget()
            self.nav[n].config(
                bg=BLUE if name == n else NAV, fg=WHITE if name == n else "#c1c9dc"
            )
        self.pages[name].pack(fill="both", expand=True)
        self.page = name
        if name in ("Timeline", "Memory"):
            self.refresh()

    def combo(self, parent, var, items, width):
        box = ttk.Combobox(
            parent,
            textvariable=var,
            values=items,
            width=width,
            state="readonly",
            font=(FONT, 10),
        )
        box.pack(side="left", padx=(0, 8), ipady=4)
        return box

    def companion(self, page):
        composer = frame(page, WHITE, padx=14, pady=12)
        composer.pack(side="bottom", fill="x", pady=(0, 0))
        label(
            composer,
            "Ask about the sequence or type 'show frame 371'",
            10,
            INK,
            True,
        ).pack(anchor="w", pady=(0, 5))
        row = frame(composer)
        row.pack(fill="x")
        button(row, "Ask", self.send, True).pack(side="right", padx=(8, 0))
        border = frame(row, BLUE, padx=2, pady=2)
        border.pack(fill="x", expand=True)
        self.ask = tk.Entry(
            border,
            bg=WHITE,
            fg=INK,
            insertbackground=INK,
            relief="flat",
            font=(FONT, 12),
            width=12,
        )
        self.ask.pack(fill="x", ipadx=8, ipady=9)
        self.ask.bind("<Return>", lambda *_: self.send())
        self.root.bind(
            "<Control-l>", lambda *_: (self.show("Companion"), self.ask.focus_set())
        )
        top = frame(page, padx=16, pady=14)
        top.pack(fill="x")
        row = frame(top)
        row.pack(fill="x")
        self.combo(row, self.source, ["Media", "Window", "Display", "Audio"], 10).bind(
            "<<ComboboxSelected>>", self.select
        )
        button(row, "Choose file", self.choose).pack(side="left")
        self.filename = label(row, "No file selected", 10, MUTED, width=16)
        self.filename.pack(side="left", padx=10)
        button(row, "Model settings", lambda: self.show("Settings")).pack(side="right")
        row = frame(top)
        row.pack(fill="x", pady=(10, 0))
        label(row, "Series", 10, INK, True).pack(side="left", padx=(0, 6))
        self.series_box = ttk.Combobox(
            row, textvariable=self.series, width=16, postcommand=self.series_list
        )
        self.series_box.pack(side="left", padx=(0, 6))
        label(row, "Episode", 10, INK, True).pack(side="left", padx=(0, 5))
        ttk.Entry(row, textvariable=self.episode, width=14).pack(
            side="left", padx=(0, 6)
        )
        tk.Checkbutton(row, text="Every frame", variable=self.every, bg=WHITE).pack(
            side="left"
        )
        button(row, "View frames", self.viewer).pack(side="right")
        row = frame(top)
        self.device_row = row
        row.pack_forget()
        self.monbox = self.combo(row, self.display, [], 19)
        self.audiobox = self.combo(row, self.audio, ["Off"], 27)
        button(row, "Find devices", self.devices_list).pack(side="left")
        self.hint = label(
            top,
            "Media uses the sound in the file. Live audio is off by default.",
            10,
            MUTED,
            wraplength=680,
        )
        self.hint.pack(anchor="w", pady=(7, 0))
        chat = frame(page, padx=16, pady=12)
        chat.pack(fill="both", expand=True, pady=(14, 0))
        header = frame(chat)
        header.pack(fill="x")
        self.zipbutton = button(header, "ZIP folder", self.reveal)
        button(header, "Open in Codex", self.handoff).pack(side="right")
        button(header, "Review", self.recap).pack(side="right", padx=5)
        mode = ttk.Combobox(
            header,
            textvariable=self.mode,
            values=["Episode", "Series", "Range", "Latest", "Notes"],
            state="readonly",
            width=9,
        )
        mode.pack(side="right", padx=5)
        label(header, "Conversation", 13, INK, True).pack(side="left")
        scrollbar = ttk.Scrollbar(chat)
        scrollbar.pack(side="right", fill="y")
        self.chat = tk.Text(
            chat,
            font=(FONT, 11),
            wrap="word",
            bd=0,
            highlightthickness=0,
            bg=WHITE,
            fg=INK,
            height=5,
            pady=6,
        )
        self.chat.config(yscrollcommand=scrollbar.set)
        scrollbar.config(command=self.chat.yview)
        self.chat.pack(fill="both", expand=True)
        self.chat.tag_config(
            "title", font=(FONT, 10, "bold"), foreground=BLUE, spacing1=6
        )
        self.say(
            "Backseat",
            "Choose a file or a live source. I’ll keep a timeline here. Connect a model for reactions and questions.",
        )

    def say(self, who, text):
        self.chat.config(state="normal")
        self.chat.insert("end", who + "\n", "title")
        self.chat.insert("end", text + "\n\n")
        self.chat.see("end")
        self.chat.config(state="disabled")

    def select(self, *_):
        hints = {
            "Window": "Windows only. Bring the authorized window forward within four seconds of starting. A title or focus change stops capture.",
            "Display": "Select a dedicated display. Everything visible on it may be saved, including notifications.",
            "Audio": "Select one input or optional Windows system output. Only measurements and optional transcripts are kept.",
            "Media": "Media uses the sound in the file. Live audio is off by default.",
        }
        self.hint.config(text=hints[self.source.get()])
        if self.source.get() == "Media":
            self.device_row.pack_forget()
        else:
            self.device_row.pack(fill="x", before=self.hint, pady=(10, 0))
        if self.source.get() != "Media":
            self.devices_list()

    def devices_list(self):
        try:
            self.monitors = {x["label"]: x["id"] for x in list_monitors()}
            self.monbox.configure(values=list(self.monitors))
        except Exception:
            self.msg.set("Displays unavailable. Check OS permissions.")
        try:
            self.devices = {
                "Off": None,
                **{
                    str(x["id"]) + " · " + x["label"]: x["id"]
                    for x in list_audio_devices()
                },
            }
            if os.name == "nt":
                self.devices["System output"] = "System output"
            self.audiobox.configure(values=list(self.devices))
        except Exception:
            self.msg.set("Audio inputs unavailable. Check PortAudio and OS permission.")

    def choose(self):
        if self.s.running:
            return
        path = filedialog.askopenfilename(title="Select authorized local media")
        if path:
            self.file = path
            self.source.set("Media")
            self.select()
            self.filename.config(text=Path(path).name[:29])

    def timeline(self, page):
        row = frame(page, BG)
        row.pack(fill="x", pady=(0, 10))
        self.combo(
            row,
            self.layer,
            ["All layers", "sensory", "working", "episodic", "semantic"],
            13,
        ).bind("<<ComboboxSelected>>", lambda *_: self.refresh())
        search = tk.Entry(row, textvariable=self.query, font=(FONT, 11), relief="flat")
        search.pack(side="left", fill="x", expand=True, ipady=7)
        search.bind("<Return>", lambda *_: self.refresh())
        button(row, "Search", self.refresh, True).pack(side="left", padx=5)
        button(row, "Export ZIP", self.export).pack(side="right")
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "TCombobox", bordercolor="#dde6f4", arrowcolor=BLUE, arrowsize=13, padding=3
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", BG)],
            foreground=[("readonly", INK)],
        )
        style.configure(
            "Treeview.Heading",
            background=SOFT,
            foreground=INK,
            padding=6,
            font=(FONT, 10, "bold"),
        )
        style.configure(
            "Treeview",
            rowheight=32,
            font=(FONT, 10),
            background=WHITE,
            foreground=INK,
            fieldbackground=WHITE,
            borderwidth=0,
        )
        style.map("Treeview", background=[("selected", BLUE)])
        self.tree = ttk.Treeview(
            page, columns=("id", "when", "kind", "text"), show="headings", height=5
        )
        for key, title, width in [
            ("id", "ID", 52),
            ("when", "UTC", 138),
            ("kind", "Type", 100),
            ("text", "Experience", 320),
        ]:
            self.tree.heading(key, text=title, anchor="w")
            self.tree.column(key, width=width, stretch=key == "text")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda *_: self.inspect())
        row = frame(page, BG)
        row.pack(side="bottom", fill="x", pady=(8, 0))
        for title, fn in [
            ("React", self.react),
            ("Add theory", self.theory),
            ("Copy session ID", self.copy),
            ("Delete selected", lambda: self.delete(False)),
            ("Erase all", lambda: self.delete(True)),
        ]:
            button(row, title, fn).pack(side="left", padx=(0, 5))
        card = frame(page, padx=10, pady=10)
        card.pack(fill="x", pady=(10, 0))
        self.preview = tk.Label(card, bg=WHITE)
        self.preview.pack(side="left")
        self.detail = tk.Text(
            card,
            height=7,
            wrap="word",
            font=(FONT, 10),
            fg=INK,
            bg=WHITE,
            bd=0,
            padx=10,
            state="disabled",
        )
        self.detail.pack(fill="x", expand=True)

    def memory(self, page):
        label(
            page, "Evidence-linked concepts, predictions and working context", 11, MUTED
        ).pack(anchor="w", pady=(0, 10))
        self.theories = ttk.Treeview(
            page, columns=("id", "type", "text"), show="headings"
        )
        for key, width in [("id", 65), ("type", 145), ("text", 420)]:
            self.theories.column(key, width=width, stretch=key == "text")
            self.theories.heading(key, text=key.title(), anchor="w")
        self.theories.pack(fill="both", expand=True)
        row = frame(page, BG)
        row.pack(fill="x", pady=10)
        button(row, "Revise theory", self.revise, True).pack(side="left")
        button(row, "View in timeline", self.locate).pack(side="left", padx=8)
        label(row, "Add a theory from a timeline entry.", 10, MUTED).pack(side="left")

    def options(self, page):
        card = frame(page, padx=16, pady=10)
        card.pack(fill="both", expand=True)
        row = frame(card)
        row.pack(fill="x")
        self.combo(row, self.settings["mode"], ["Off", "Codex", "Ollama"], 11)
        button(row, "Check connection", self.check).pack(side="left")
        button(row, "Save preferences", self.save, True).pack(side="right")
        for key, title in [
            ("model", "Model ID"),
            ("cli", "Codex executable"),
            ("excluded", "Exclude titles / apps"),
            ("whisper", "Whisper.cpp binary"),
            ("weights", "Whisper model file"),
        ]:
            row = frame(card)
            row.pack(fill="x", pady=3)
            label(row, title, 10, MUTED, width=20).pack(side="left")
            tk.Entry(
                row, textvariable=self.settings[key], font=(FONT, 10), bg=BG, bd=0
            ).pack(side="left", fill="x", expand=True, ipady=5)
            if key in ("cli", "whisper", "weights"):
                button(row, "Browse", lambda k=key: self.pick(k)).pack(side="right")
        for key, title in [
            (
                "first",
                "First viewing · ground replies in evidence, with no spoiler guarantee",
            ),
            (
                "consent",
                "Allow Codex to send questions, observations, transcripts and context to OpenAI",
            ),
            (
                "images",
                "Attach the selected sequence to questions and one frame to reactions",
            ),
            ("auto", "Request occasional automatic reactions during observation"),
            ("history", "Include other sessions when asking questions"),
        ]:
            tk.Checkbutton(
                card,
                text=title,
                variable=self.settings[key],
                anchor="w",
                bg=WHITE,
                activebackground=WHITE,
                fg=INK,
                font=(FONT, 10),
            ).pack(fill="x")
        label(
            card,
            "Sign in separately with codex login before starting. Leave the executable blank for PATH.\nConsent resets on launch. Separate exclusions with commas. Stop before sign-ins.\nLocal data · "
            + str(self.archive.root),
            9,
            MUTED,
            wraplength=670,
        ).pack(anchor="w", pady=6)

    def pick(self, k):
        if self.s.running:
            return
        name = filedialog.askopenfilename()
        if name:
            self.settings[k].set(name)

    def config(self):
        return {k: v.get() for k, v in self.settings.items()}

    def save(self):
        self.prefs.write_text(
            json.dumps(
                {
                    k: v
                    for k, v in self.config().items()
                    if k not in ["images", "consent", "auto", "history"]
                }
            ),
            encoding="utf8",
        )
        self.msg.set(
            "Preferences saved. Capture choices and sharing permissions are temporary."
        )

    def check(self):
        if self.s.running or self.s.busy:
            return
        try:
            backend = provider(self.config())
        except ValueError as e:
            return self.msg.set(str(e))
        self.msg.set("Checking connection…")

        def test():
            try:
                self.s.events.put(("notice", backend.status()["detail"]))
            except Exception:
                self.s.events.put(("notice", "Connection check failed."))

        threading.Thread(target=test, daemon=True).start()

    def hide(self, event):
        if event.widget == self.root and self.s.running:
            self.s.pause()

    def start(self):
        opts = self.config()
        source = self.source.get()
        if self.s.running or self.s.busy:
            return
        if source == "Media" and not self.file:
            return self.msg.set("Choose a file first.")
        if source == "Display" and self.display.get() not in self.monitors:
            return self.msg.set("Select a display first.")
        self.range_ids = []
        self.mode.set("Episode")
        opts.update(
            every=self.every.get() and source in ("Media", "Window"),
            series=self.series.get().strip()[:100],
            episode=self.episode.get().strip()[:100],
        )
        audio = None if source == "Media" else self.devices.get(self.audio.get())
        if source == "Audio" and audio is None:
            return self.msg.set("Select an input first.")
        opts.update(
            source=source,
            path=self.file,
            monitor=self.monitors.get(self.display.get()),
            audio=audio,
        )
        if opts["whisper"] or opts["weights"]:
            try:
                opts["transcriber"] = WhisperCppTranscriber(
                    opts["whisper"], opts["weights"]
                )
            except Exception:
                return self.msg.set("Select a valid Whisper binary and model.")
        target = {
            "Media": Path(self.file).name,
            "Display": self.display.get(),
            "Window": "Foreground window in 4 seconds",
            "Audio": "Audio only",
        }[source]
        notice = (
            target
            + "\nAudio · "
            + ("Embedded track" if source == "Media" else self.audio.get())
        )
        notice += "\n\nSave selected frames, measurements and optional transcripts locally. Use only authorized content. Stop before sensitive activity. Private windows and secrets may be missed."
        if opts["every"]:
            notice += "\n\nEvery frame can use several GB per episode. Local video decodes every frame. Windows delivers a best-effort stream. Stop to finish."
        if opts.get("series"):
            notice += (
                "\nSeries: " + opts["series"] + " / " + (opts["episode"] or target)
            )
        if opts["auto"] and opts["mode"] != "Off":
            notice += "\nAutomatic requests are at most one every 15 seconds while processing. A 20-minute live session could use about 80 requests. ChatGPT limits apply for Codex."
            if opts["mode"] == "Codex" and not opts["consent"]:
                return self.msg.set(
                    "Enable hosted consent or turn off automatic reactions."
                )
            notice += (
                "\n\nAutomatic requests to "
                + opts["mode"]
                + " include recent text"
                + (" and images." if opts["images"] else ".")
            )
        if not messagebox.askokcancel("Start observing?", notice, parent=self.root):
            return
        self.last = -100
        self.pending = None
        self.state.set("●  Observing · " + source)
        self.indicator.config(fg="#bd273a")
        self.root.update_idletasks()
        if source != "Media":
            self.badge.deiconify()
            self.badge.update_idletasks()
        self.s.start(opts)
        self.msg.set("Observing " + target + " · minimize to pause")
        self.say("New experience", target)

    def stop(self):
        if not self.s.running and not self.s.busy:
            return
        self.s.stop()
        self.pending = None
        self.msg.set("Stopped. Pending model replies will be discarded.")

    def toggle(self):
        if not self.s.running:
            return
        if self.s.paused.is_set():
            self.s.resume()
        else:
            self.s.pause()
        self.pending = None

    def ready(self):
        if self.s.running or self.s.busy:
            self.msg.set("Stop capture and wait for the current request first.")
            return False
        return True

    def refresh(self):
        if self.page == "Memory":
            self.theories.delete(*self.theories.get_children())
            rows = (
                self.db.list_theories()
                + self.db.timeline(40, layer="working")
                + self.db.timeline(40, layer="episodic")
            )
            for r in rows:
                if not self.theories.exists(str(r["id"])):
                    self.theories.insert(
                        "",
                        "end",
                        iid=str(r["id"]),
                        values=(r["id"], r["kind"], r["text"][:150]),
                    )
            return
        old = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        layer = self.layer.get()
        rows = self.db.search(
            self.query.get()[:200],
            limit=300,
            layer=None if layer == "All layers" else layer,
        )
        for r in rows:
            self.tree.insert(
                "",
                "end",
                iid=str(r["id"]),
                values=(
                    r["id"],
                    r["timestamp"][5:19].replace("T", " "),
                    r.get("modality", r["kind"]),
                    r["text"].splitlines()[0][:160],
                ),
            )
        if rows:
            self.tree.selection_set(
                old[0] if old and self.tree.exists(old[0]) else str(rows[0]["id"])
            )
        self.inspect()

    def selected(self):
        ids = (self.theories if self.page == "Memory" else self.tree).selection()
        return self.db.get(int(ids[0])) if ids else None

    def inspect(self):
        r = self.selected()
        self.detail.config(state="normal")
        self.detail.delete("1.0", "end")
        self.preview.configure(image="")
        self.thumb = None
        if r:
            text = f"{r['source']}   ·   {r['layer']}   ·   confidence {r['confidence']:.2f}\n{r['text']}\nEvidence {r['evidence_ids']}   {json.dumps(r['evidence'], ensure_ascii=False)}\nSession {r['session_id']}"
            self.detail.insert("end", text)
            img = self.archive.frame(r)
            if img:
                with Image.open(img) as im:
                    im.thumbnail((215, 125))
                    self.thumb = ImageTk.PhotoImage(im)
                    self.preview.configure(image=self.thumb)
        self.detail.config(state="disabled")

    def copy(self):
        r = self.selected()
        if r:
            self.root.clipboard_clear()
            self.root.clipboard_append(r["session_id"])
            self.msg.set("Session ID copied.")

    def locate(self):
        r = self.selected()
        if not r:
            return
        self.query.set("")
        self.layer.set("All layers")
        self.show("Timeline")
        k = str(r["id"])
        if not self.tree.exists(k):
            self.tree.insert(
                "", "0", iid=k, values=(k, r["timestamp"][:16], r["kind"], r["text"])
            )
        self.tree.selection_set(k)
        self.tree.see(k)

    def theory(self):
        r = self.selected()
        if not r:
            return
        kind = simpledialog.askstring(
            "New interpretation",
            "Type hypothesis, concept or prediction",
            initialvalue="hypothesis",
        )
        if kind not in {"hypothesis", "concept", "prediction"}:
            return
        text = simpledialog.askstring(
            "Evidence #" + str(r["id"]), "What do you think this suggests?"
        )
        if text and text.strip():
            self.db.add_reflection(
                text, [r["id"]], kind=kind, session_id=r["session_id"]
            )
            self.refresh()

    def revise(self):
        r = self.selected()
        if not r:
            return
        k = simpledialog.askinteger("New evidence", "Supporting timeline ID")
        support = self.db.get(k) if k else None
        if not support or support["session_id"] != r["session_id"]:
            return self.msg.set("Choose an entry in this theory's session.")
        text = simpledialog.askstring(
            "Revise theory", "What changed?", initialvalue=r["text"]
        )
        if text:
            try:
                self.db.revise_theory(r["id"], text, [k])
                self.refresh()
            except ValueError as e:
                self.msg.set(str(e))

    def export(self):
        if not self.ready():
            return
        name = filedialog.asksaveasfilename(
            defaultextension=".zip", initialfile="Backseat.zip"
        )
        if name:
            try:
                self.archive.export(name)
                self.msg.set("Exported local archive. Keep it private.")
            except OSError:
                self.msg.set("Choose a new writable file name.")

    def delete(self, all_rows):
        if not self.ready():
            return
        row = self.selected()
        if not row and not all_rows:
            return
        if not messagebox.askyesno(
            "Permanent deletion",
            "Remove "
            + (
                "the entire archive"
                if all_rows
                else "this entry and dependent memories"
            )
            + " and associated frames? Existing exports remain.",
        ):
            return
        self.archive.delete(None if all_rows else row["id"])
        self.chat.config(state="normal")
        self.chat.delete("1.0", "end")
        self.photos.clear()
        self.range_ids = []
        self.chat.config(state="disabled")
        self.theories.delete(*self.theories.get_children())
        self.s.session = ""
        self.refresh()
        self.msg.set("Deleted local entries and their saved frames.")

    def series_list(self):
        self.series_box["values"] = sorted(
            {s["series"] for s in self.db.sessions() if s["series"]}
        )

    def viewer(self):
        if not self.db.sessions():
            return self.msg.set("Observe a video first.")
        Viewer(self)

    def selection(self, key=None):
        session = self.db.get(key)["session_id"] if key else self.s.session
        if not key and self.mode.get() == "Series":
            title = self.series.get().strip()
            if not title:
                raise ValueError("Choose a series name first.")
            sessions = self.db.sessions(title)
            if not sessions:
                raise ValueError("No saved episodes under this name.")
            return [
                (r["session_id"], self.db.visual_ids(r["session_id"])) for r in sessions
            ]
        if not session:
            raise ValueError("Choose an episode in View frames.")
        if not key and self.mode.get() == "Range":
            if not self.range_ids:
                raise ValueError("Mark a range in View frames first.")
            return [(session, self.range_ids)]
        ids = self.db.visual_ids(session, key)
        if not key and self.mode.get() == "Latest":
            ids = ids[-10:]
        return [(session, ids)]

    def recap(self):
        if not self.ready():
            return
        if self.mode.get() == "Notes":
            return self.request(
                "Summarize the prior episode notes chronologically. Distinguish uncertain inferences and identify what still needs visual confirmation."
            )
        if not self.settings["images"].get():
            return self.msg.set("Enable Attach frames in Settings for a visual review.")
        self.request(
            "Give a thorough chronological recap of the selected sequence. Cover major events, brief actions, participants, setting changes, cause and effect where visible, unresolved questions and frame or time references. Separate episodes. Do not invent unseen dialogue."
        )

    def request(self, question="", key=None, auto=False):
        options = self.config()
        if self.s.busy:
            return self.msg.set("A review is already running.")
        if options["mode"] == "Off":
            return self.msg.set("Select a model in Settings.")
        if options["mode"] == "Codex" and not options["consent"]:
            return self.msg.set("Hosted processing is off in Settings.")
        count = 0
        scope = (
            "matching sessions"
            if options["history"] and not key
            else "the selected session"
        )
        series = self.series.get().strip()[:100]
        if question and not key and self.mode.get() in ("Series", "Notes"):
            if not series:
                return self.msg.set("Choose a series name first.")
            if self.s.running:
                return self.msg.set("Stop observing before switching episodes.")
            options["history"] = False
            options["series_context"] = series
            scope = f"{series} (including up to six prior episode or series notes)"
            if self.mode.get() == "Notes":
                options.update(images=False, notes_only=True)
            elif not options["images"]:
                return self.msg.set("Enable Attach frames or select Notes.")
        if question and options["images"]:
            try:
                selection = self.selection(key)
            except ValueError as exc:
                return self.msg.set(str(exc))
            count = sum(len(keys) for _, keys in selection)
            if not count:
                return self.msg.set("No frames found in the selection.")
            options["selection"] = selection
            if not key and self.mode.get() == "Series":
                scope += f" across {len(selection)} sessions"
        if not auto and (options["mode"] == "Codex" or count > 10):
            info = estimate(
                count if question else int(options["images"]),
                hosted=options["mode"] == "Codex",
            )
            if count > 10:
                info += "\nReduced-size grids include each frame. Fine details can be missed."
            if not messagebox.askokcancel(
                "Review with " + options["mode"] + "?",
                info
                + "\nIncludes your question and text from "
                + scope
                + ". Stop cancels remaining batches.",
                default="cancel",
            ):
                return
        if options.get("series_context") and not options.get("notes_only"):
            self.s.session = selection[-1][0]
        try:
            self.s.react(
                options,
                question,
                key,
                None if options["history"] else self.s.session or None,
            )
            if question:
                self.say("You", question)
                if self.ask.get().strip() == question:
                    self.ask.delete(0, "end")
            self.msg.set("Waiting for " + options["model"] + "…")
        except ValueError as e:
            self.msg.set(str(e))

    def handoff(self):
        if not self.ready():
            return
        if self.mode.get() == "Notes":
            return self.msg.set("Choose Series or Episode for a Codex handoff.")
        try:
            selection = self.selection()
        except ValueError as exc:
            return self.msg.set(str(exc))
        count = sum(len(keys) for _, keys in selection)
        include = False
        if count:
            choice = messagebox.askyesnocancel(
                "Include frames?",
                f"Include all {count:,} selected images? No exports only conversation text.",
            )
            if choice is None:
                return
            include = choice
        if not messagebox.askokcancel(
            "Create Codex handoff?",
            f"Save up to 1,000 episodic entries per session ({len(selection)} sessions), including questions, "
            f"and {count if include else 0:,} images in a local folder and ZIP? They survive Erase all. "
            "Review before sending in Codex. Your local path appears in the draft.",
        ):
            return
        options = self.config()
        generation = self.s.generation
        series = self.series.get().strip()[:100] if self.mode.get() == "Series" else ""
        self.msg.set("Preparing local folder and ZIP...")
        self.s.busy = True

        def work():
            try:
                folder = export_session(
                    self.archive,
                    selection[-1][0],
                    include,
                    selection,
                    lambda: generation == self.s.generation,
                    series,
                )
                _, frames, total = transfer_parts(folder)
                self.s.events.put(
                    ("prepared", (generation, options, folder, len(frames), total))
                )
            except Exception as exc:
                self.s.events.put(("notice", "Export stopped. " + str(exc)))
                self.s.events.put(("idle", None))

        threading.Thread(target=work, daemon=True).start()

    def prepared(self, data):
        generation, options, folder, count, total = data
        self.latest_folder = folder
        self.zipbutton.pack(side="right", padx=2)
        self.s.busy = False
        if generation != self.s.generation:
            return
        if (
            options["mode"] != "Codex"
            or not options["consent"]
            or (count and not options["images"])
        ):
            self.msg.set(
                "ZIP ready. Enable Codex sharing and image permission in Settings for direct transfer."
            )
            self.reveal()
            return
        direct = messagebox.askyesnocancel(
            "Send directly to Codex?",
            estimate(count, total)
            + "\nYes sends this transcript and selected images to OpenAI in a new saved Codex thread. Over ten images use grids. No opens a file-based draft. Cancel keeps only the local ZIP and folder.",
            default="cancel",
        )
        if direct is None:
            self.msg.set("ZIP ready. Nothing sent.")
            return
        if not direct:
            self.event("handoff", folder)
            return
        self.s.busy = True

        def transfer():
            try:

                def update(i, total, tid):
                    self.s.turns += 1
                    self.s.events.put(
                        ("notice", f"Sending to Codex · part {i} of {total}")
                    )

                result = share_snapshot(
                    folder,
                    provider(options),
                    lambda: generation == self.s.generation,
                    update,
                )
                if generation == self.s.generation:
                    self.s.events.put(("shared", result))
            except Exception as exc:
                self.s.events.put(
                    (
                        "notice",
                        str(exc)
                        + " Check ZIP folder. Earlier turns may remain in Codex.",
                    )
                )
            finally:
                self.s.events.put(("idle", None))

        threading.Thread(target=transfer, daemon=True).start()

    def reveal(self):
        if self.latest_folder:
            if os.name == "nt":
                os.startfile(str(self.latest_folder))
            else:
                import subprocess

                subprocess.Popen(["open", str(self.latest_folder)])

    def photo(self, key):
        record = self.db.get(key)
        path = self.archive.frame(record or {})
        if not path:
            return self.msg.set(f"Frame #{key} is unavailable or is not a saved image.")

        def enlarge(event=None):
            if not self.archive.frame(record):
                return
            w = tk.Toplevel(self.root)
            w.title(f"Frame #{key}")

            def save():
                target = filedialog.asksaveasfilename(
                    parent=w,
                    defaultextension=".jpg",
                    initialfile=f"frame-{key}.jpg",
                    filetypes=[("JPEG", "*.jpg")],
                )
                if target and self.archive.frame(record):
                    if self.archive.frames in Path(target).resolve().parents:
                        return messagebox.showerror(
                            "Choose another folder", "Save outside Backseat evidence."
                        )
                    shutil.copyfile(path, target)

            button(w, "Save JPEG", save, True).pack(side="bottom", pady=8)
            with Image.open(path) as im:
                im.thumbnail(
                    (
                        int(w.winfo_screenwidth() * 0.88),
                        int(w.winfo_screenheight() * 0.78),
                    )
                )
                w.photo = ImageTk.PhotoImage(im)
            tk.Label(w, image=w.photo).pack()

        with Image.open(path) as im:
            im.thumbnail((440, 165))
            pic = ImageTk.PhotoImage(im)
        self.photos.append(pic)
        self.chat.config(state="normal")
        self.chat.insert(
            "end", f"Frame #{key}   ·   Click to enlarge or save\n", "title"
        )
        self.chat.image_create("end", image=pic)
        self.chat.insert("end", "\n")
        tag = f"photo{len(self.photos)}"
        self.chat.tag_add(tag, "end-3l", "end-1c")
        self.chat.tag_bind(tag, "<Button-1>", enlarge)
        self.chat.see("end")
        self.chat.config(state="disabled")
        self.msg.set(f"Frame #{key} loaded from your local archive.")

    def send(self):
        q = self.ask.get().strip()
        if q:
            photo = re.search(r"(?i)\bframe\s*#?\s*(\d{1,18})\b", q)
            if photo and (
                re.search(
                    r"(?i)\b(show|display|send|open|photo|picture|image|screenshot)\b",
                    q,
                )
                or photo.group() == q
            ):
                self.say("You", q)
                self.ask.delete(0, "end")
                return self.photo(int(photo.group(1)))
            target = re.match(r"^#([0-9]{1,18})\s+(.+)$", q)
            if target:
                key = int(target.group(1))
                record = self.db.get(key)
                if not record or not self.archive.frame(record):
                    return self.msg.set("Choose a saved visual frame ID from Timeline.")
                if self.s.running and record["session_id"] != self.s.session:
                    return self.msg.set("Stop observing before switching sessions.")
                if not self.s.running:
                    self.s.session = record["session_id"]
                return self.request(q, key=key)
            if (
                not self.s.session
                and self.mode.get() not in ("Series", "Notes")
                and not self.settings["history"].get()
            ):
                return self.msg.set(
                    "Select a timeline experience and click React, or enable history in Settings."
                )
            self.request(q)

    def react(self):
        row = self.selected()
        if row:
            self.s.session = row["session_id"] if not self.s.running else self.s.session
            self.show("Companion")
            self.request(key=row["id"])

    def event(self, kind, data):
        s = self.s
        if kind == "sample":
            gen, row = data
            if s.stopped.is_set() or (
                s.config["source"] != "Media"
                and (s.paused.is_set() or gen != s.generation)
            ):
                path = self.archive.frame(row)
                if path:
                    path.unlink(missing_ok=True)
                return
            k = self.archive.record(row, s.session)
            s.count += 1
            if row["kind"] == "visual" or s.count == 1 or row.get("transcript"):
                if (
                    not s.config.get("every")
                    or s.count == 1
                    or s.count % 240 == 0
                    or row.get("transcript")
                ):
                    self.say(
                        "Evidence #" + str(k), row.get("transcript") or row["summary"]
                    )
                self.pending = k
            if self.page == "Timeline" and (
                not s.config.get("every") or s.count % 60 == 0
            ):
                self.refresh()
        elif kind == "end":
            s.running = False
            self.badge.withdraw()
            if self.msg.get().startswith("Observing "):
                self.msg.set(f"Finished · {s.count} observations saved locally.")
            if (
                self.pending
                and not s.busy
                and not s.stopped.is_set()
                and not s.paused.is_set()
            ):
                opt = self.config()
                if (
                    opt["auto"]
                    and opt["mode"] != "Off"
                    and time.monotonic() - self.last > 15
                    and all(s.config[k] == v for k, v in opt.items())
                ):
                    self.request(key=self.pending, auto=True)
            self.pending = None
        elif kind == "prepared":
            self.prepared(data)
        elif kind == "folder":
            self.latest_folder = data
            self.zipbutton.pack(side="right", padx=2)
        elif kind == "shared":
            tid, text = data
            self.say("Codex", text)
            try:
                open_thread(tid)
                self.msg.set(
                    "Saved thread requested in Codex. ZIP folder contains a backup."
                )
            except OSError:
                self.msg.set("Codex thread saved. Open codex://threads/" + tid)
        elif kind == "handoff":
            self.latest_folder = data
            self.zipbutton.pack(side="right", padx=2)
            try:
                open_draft(data)
                self.msg.set(
                    "Codex draft opened. If files are unavailable, click ZIP folder and attach Backseat.zip."
                )
            except Exception:
                self.msg.set("Click ZIP folder and attach Backseat.zip in Codex.")
        elif kind == "chapter":
            gen, session, group, text, model = data
            if gen == s.generation:
                self.db.add_reflection(
                    text,
                    group,
                    session_id=session,
                    source=model,
                    question=s.question,
                    review_series=s.review_series,
                )
                self.say(f"Review #{group[0]} to #{group[-1]}", text)
        elif kind == "idle":
            s.busy = False
        elif kind == "notice":
            self.msg.set(data)
        elif kind == "answer":
            gen, text, ids, session, model = data
            if gen != s.generation:
                return
            self.db.add_reflection(
                text,
                ids,
                session_id=session,
                source=model,
                question=s.question,
                review_series=s.review_series,
            )
            self.db.add_working(text[:500], ids, session_id=session, confidence=0.5)
            proof = (
                "Frames " + ", ".join(f"#{i}" for i in s.frame_ids)
                if s.frame_ids and len(s.frame_ids) <= 10
                else "Text only"
            )
            if len(s.frame_ids) > 10:
                proof = f"{len(s.frame_ids):,} frames reviewed"
            text = re.sub(
                r"!\[[^]]*\]\([^)]+\)", "[Use Show frame ID to view locally]", text
            )
            self.say(model + " · " + proof, text)
            self.msg.set("Reaction saved with evidence links.")
            if self.page in ("Memory", "Timeline"):
                self.refresh()

    def tick(self):
        s = self.s
        try:
            deadline = time.monotonic() + 0.045
            with self.db.write_batch():
                while not s.events.empty() and time.monotonic() < deadline:
                    if (
                        s.running
                        and s.config["source"] == "Media"
                        and s.paused.is_set()
                        and not s.stopped.is_set()
                    ):
                        break
                    self.event(*s.events.get_nowait())
            if (
                s.running
                and self.root.state() in ("iconic", "withdrawn")
                and not s.paused.is_set()
            ):
                s.pause()
            if (
                s.running
                and not s.busy
                and self.pending
                and not s.paused.is_set()
                and not s.stopped.is_set()
            ):
                opt = self.config()
                if (
                    opt["auto"]
                    and opt["mode"] != "Off"
                    and time.monotonic() - self.last > 15
                    and all(opt[k] == s.config[k] for k in opt)
                ):
                    self.last = time.monotonic()
                    self.request(key=self.pending, auto=True)
                    self.pending = None
            paused = s.running and s.paused.is_set()
            self.pausebtn.config(text="Resume" if paused else "Pause")
            if paused or not s.running:
                self.badge.withdraw()
            elif s.config["source"] != "Media" and not self.badge.winfo_ismapped():
                self.badge.deiconify()
            self.state.set(
                "●  Paused"
                if paused
                else "●  Observing · " + s.config["source"]
                if s.running
                else "●  Ready"
            )
            self.indicator.config(fg="#bd273a" if s.running and not paused else BLUE)
            if s.running and s.config["source"] == "Window" and not paused:
                remain = 4 - int(time.monotonic() - s.started_at)
                if remain > 0:
                    self.state.set(f"Focus your window · {remain}s")
            self.stats.set(f"{s.count} observations\n{s.turns} model requests")
        except Exception as e:
            s.stop()
            self.msg.set("Processing stopped · " + type(e).__name__)
        finally:
            self.root.after(35 if s.running else 100, self.tick)

    def close(self):
        self.s.stop()
        if self.s.running:
            self.root.after(100, self.close)
            return
        self.db.close()
        self.root.destroy()


def main():
    if os.name != "nt":
        os.umask(0o077)
    root = tk.Tk()
    Desktop(root)
    root.mainloop()


if __name__ == "__main__":
    main()
