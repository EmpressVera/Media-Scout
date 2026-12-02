"""Windows desktop UI for local semantic media search."""

import io
import json
import os
import queue
import subprocess
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from .adapters import ADAPTERS
from .index import Match, MediaIndex, ScanResult
from .media import IMAGE_SUFFIXES, read_image
from .windows import reveal_file

BACKGROUND = "#10151f"
PANEL = "#182130"
CARD = "#1d293b"
PREVIEW = "#111927"
TEXT = "#edf2fa"
MUTED = "#a8b7ce"
ACCENT = "#9fdcf2"
FONT = "Segoe UI"
DEVICES = {"Auto": "auto", "CPU": "cpu", "NVIDIA CUDA": "cuda"}
FILTERS = {"All media": "all", "Images": "image", "Videos": "video"}


def data_directory() -> Path:
    default = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share")) / "MediaScout"
    return Path(os.environ.get("MEDIA_SCOUT_DATA", default)).resolve()


def timestamp(seconds: float) -> str:
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes}:{seconds:02}"


class SearchEngine:
    def __init__(self, data: Path):
        self.data = data
        self.model = None
        self.model_spec = None

    def index(self, adapter_id: str, folder: Path, media: Path):
        adapter = ADAPTERS[adapter_id]
        fingerprint = adapter.fingerprint(folder)
        index = MediaIndex(self.data, media, adapter_id, fingerprint, adapter.dimensions)
        return index, fingerprint

    def load(self, adapter_id: str, folder: Path, device: str, fingerprint: str):
        spec = (adapter_id, folder, device, fingerprint)
        if self.model_spec != spec:
            self.model = self.model_spec = None
            self.model = ADAPTERS[adapter_id](folder, device)
            self.model_spec = spec
        return self.model


class App:
    def __init__(self, window: tk.Tk, data: Path):
        self.window = window
        self.data = data
        self.engine = SearchEngine(data)
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.photos = []
        self.controls = []
        self.matches = []
        self.errors = []
        self.busy = False
        self.columns = None
        self.last_query = None
        self.settings_path = data / "settings.json"
        settings = self.read_settings()
        self.adapters = {adapter.name: key for key, adapter in ADAPTERS.items()}
        initial_adapter = ADAPTERS.get(settings.get("adapter"), next(iter(ADAPTERS.values())))
        self.adapter = tk.StringVar(value=initial_adapter.name)
        device = settings.get("device")
        self.device = tk.StringVar(value=device if device in DEVICES else "Auto")
        self.model_dir = tk.StringVar(value=settings.get("model_dir", ""))
        self.media_dir = tk.StringVar(value=settings.get("media_dir", ""))
        self.query = tk.StringVar()
        self.filter = tk.StringVar(value="All media")
        self.results_title = tk.StringVar(value="Results")
        self.status = tk.StringVar(value="Choose your model and media folders to get started.")
        self.settings_changed()
        self.build()
        self.window.after(60, self.poll)

    def read_settings(self) -> dict:
        try:
            saved = json.loads(self.settings_path.read_text(encoding="utf-8"))
            return {key: value for key, value in saved.items() if isinstance(value, str)}
        except (OSError, ValueError, AttributeError):
            return {}

    def save_settings(self):
        self.data.mkdir(parents=True, exist_ok=True)
        temporary = self.settings_path.with_suffix(f".{os.getpid()}.tmp")
        temporary.write_text(json.dumps({
            "adapter": self.adapters[self.adapter.get()], "device": self.device.get(),
            "model_dir": self.model_dir.get(), "media_dir": self.media_dir.get(),
        }, indent=2), encoding="utf-8")
        temporary.replace(self.settings_path)

    def styles(self):
        style = ttk.Style(self.window)
        style.theme_use("clam")
        style.configure("TButton", background=CARD, foreground=TEXT, borderwidth=0,
                        padding=(12, 8), font=(FONT, 10))
        style.map("TButton", background=[("active", "#30425e")],
                  foreground=[("disabled", "#8393aa")])
        style.configure("Accent.TButton", background=ACCENT, foreground=BACKGROUND, font=(FONT, 10, "bold"))
        style.map("Accent.TButton", background=[("active", "#c0ecfa"), ("disabled", CARD)],
                  foreground=[("disabled", "#8393aa")])
        style.configure("TCombobox", fieldbackground=CARD, background=CARD, foreground=TEXT,
                        arrowcolor=TEXT, padding=6, borderwidth=0)
        style.map("TCombobox", fieldbackground=[("readonly", CARD)], foreground=[("readonly", TEXT)])
        style.configure("TEntry", fieldbackground=CARD, foreground=TEXT, insertcolor=TEXT, padding=9)
        style.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=CARD, borderwidth=0)
        style.configure("Vertical.TScrollbar", background=CARD, troughcolor=BACKGROUND, borderwidth=0,
                        arrowcolor=MUTED)
        self.window.option_add("*TCombobox*Listbox.background", CARD)
        self.window.option_add("*TCombobox*Listbox.foreground", TEXT)

    def label(self, parent, text="", *, variable=None, background=BACKGROUND, color=TEXT, size=11,
              bold=False, **options):
        return tk.Label(parent, text=text, textvariable=variable, bg=background, fg=color,
                        font=(FONT, size, "bold" if bold else "normal"), **options)

    def button(self, parent, text, command, *, accent=False):
        button = ttk.Button(parent, text=text, command=command, style="Accent.TButton" if accent else "TButton")
        self.controls.append(button)
        return button

    def combo(self, parent, variable, choices, command=None, **options):
        combo = ttk.Combobox(parent, textvariable=variable, values=list(choices), state="readonly", **options)
        self.controls.append(combo)
        if command:
            combo.bind("<<ComboboxSelected>>", command)
        return combo

    def build(self):
        window = self.window
        window.title("Media Scout")
        window.geometry("1160x780")
        window.minsize(850, 620)
        window.configure(bg=BACKGROUND)
        window.protocol("WM_DELETE_WINDOW", self.close)
        self.styles()

        sidebar = tk.Frame(window, bg=PANEL, width=258)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        side = tk.Frame(sidebar, bg=PANEL)
        side.pack(fill="both", expand=True, padx=20, pady=24)
        self.label(side, "Media Scout", background=PANEL, size=20, bold=True).pack(anchor="w", pady=(0, 23))
        self.label(side, "Model", background=PANEL, color=MUTED, bold=True).pack(anchor="w")
        self.combo(side, self.adapter, self.adapters, self.settings_changed).pack(fill="x", pady=(5, 12))
        self.folder_control(side, "Model folder", self.model_dir)
        self.label(side, "Device", background=PANEL, color=MUTED, bold=True).pack(anchor="w")
        self.combo(side, self.device, DEVICES, self.settings_changed).pack(fill="x", pady=(5, 20))
        self.folder_control(side, "Media folder", self.media_dir)
        self.button(side, "Scan or refresh folder", self.scan, accent=True).pack(fill="x", pady=(5, 8))
        self.cancel_button = ttk.Button(side, text="Cancel scan", command=self.cancel.set, state="disabled")
        self.cancel_button.pack(fill="x")
        self.error_button = ttk.Button(side, text="View scan errors", command=self.show_errors, state="disabled")
        self.error_button.pack(fill="x", pady=(6, 0))
        self.label(side, "Clipstral runs Python code from the selected model folder. Use a copy you trust.",
                   background=PANEL, color=MUTED, size=9, wraplength=215, justify="left").pack(side="bottom", anchor="w")

        main = tk.Frame(window, bg=BACKGROUND)
        main.pack(side="left", fill="both", expand=True, padx=26, pady=23)
        header = tk.Frame(main, bg=BACKGROUND)
        header.pack(fill="x")
        self.label(header, "Search your media", size=25, bold=True).pack(side="left")
        self.button(header, "Update Media Scout", self.update_app).pack(side="right")
        self.label(main, "Describe what you want to find, or search with a reference image.", color=MUTED).pack(
            anchor="w", pady=(3, 15))
        search = tk.Frame(main, bg=BACKGROUND)
        search.pack(fill="x")
        self.entry = ttk.Entry(search, textvariable=self.query, font=(FONT, 12))
        self.entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.controls.append(self.entry)
        self.entry.bind("<Return>", lambda event: self.search_text())
        self.button(search, "Search", self.search_text, accent=True).pack(side="left", padx=(0, 8))
        self.button(search, "Search by image…", self.pick_image).pack(side="left")

        bar = tk.Frame(main, bg=BACKGROUND)
        bar.pack(fill="x", pady=(19, 9))
        self.label(bar, variable=self.results_title, size=15, bold=True).pack(side="left")
        self.combo(bar, self.filter, FILTERS, self.filter_changed, width=12).pack(side="right")

        scroll = tk.Frame(main, bg=BACKGROUND)
        scroll.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(scroll, bg=BACKGROUND, highlightthickness=0, yscrollincrement=32)
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(scroll, orient="vertical", command=self.canvas.yview)
        scrollbar.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.cards = tk.Frame(self.canvas, bg=BACKGROUND)
        self.cards_id = self.canvas.create_window((0, 0), window=self.cards, anchor="nw")
        self.cards.bind("<Configure>", lambda event: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", self.resize_cards)
        window.bind("<MouseWheel>", self.scroll_results, add=True)
        self.render()

        self.progress = ttk.Progressbar(main, maximum=100)
        self.progress.pack(fill="x", pady=(10, 4))
        self.label(main, variable=self.status, color=MUTED, anchor="w", justify="left", wraplength=560).pack(fill="x")
        self.entry.focus_set()

    def folder_control(self, parent, name, variable):
        self.label(parent, name, background=PANEL, color=MUTED, bold=True).pack(anchor="w")
        shown = tk.StringVar()

        def update(*_):
            shown.set(variable.get() or "No folder selected")

        variable.trace_add("write", update)
        update()
        self.label(parent, variable=shown, background=PANEL, size=9, justify="left", wraplength=216).pack(
            anchor="w", pady=(3, 4))
        self.button(parent, "Choose folder…", lambda: self.pick_folder(name, variable)).pack(fill="x", pady=(0, 14))

    def pick_folder(self, label, variable):
        options = {"title": f"Choose {label.lower()}", "mustexist": True, "parent": self.window}
        if variable.get() and Path(variable.get()).is_dir():
            options["initialdir"] = variable.get()
        selected = filedialog.askdirectory(**options)
        if selected:
            variable.set(selected)
            self.settings_changed()

    def settings_changed(self, event=None):
        self.last_query = None
        self.matches = []
        self.errors = []
        self.results_title.set("Results")
        if self.model_dir.get() and self.media_dir.get():
            self.status.set("Search an existing index, or scan the folder to add media.")
        else:
            self.status.set("Choose your model and media folders to get started.")
        if hasattr(self, "cards"):
            self.error_button.state(["disabled"])
            self.progress["value"] = 0
            self.render()
            try:
                self.save_settings()
            except OSError as error:
                self.status.set(f"Could not save settings. {error}")

    def start(self, action: str, value=None):
        if self.busy:
            return
        config = (self.model_dir.get(), self.media_dir.get())
        for path, label in zip(config, ("model", "media")):
            if not path or not Path(path).is_dir():
                self.status.set(f"Choose an existing {label} folder first.")
                return
        model_dir, media_dir = (Path(path).resolve() for path in config)
        adapter_id = self.adapters[self.adapter.get()]
        device = DEVICES[self.device.get()]
        media_filter = FILTERS[self.filter.get()]
        self.cancel.clear()
        self.busy = True
        for control in self.controls:
            control.state(["disabled"])
        if action == "scan":
            self.cancel_button.state(["!disabled"])
        self.progress["value"] = 0
        self.status.set("Checking the local model and index…")

        def work():
            try:
                index, fingerprint = self.engine.index(adapter_id, model_dir, media_dir)
                if action != "scan" and index.count() == 0:
                    raise ValueError("This folder has no indexed media. Select Scan or refresh folder first.")
                self.events.put(("status", "Preparing the local model…"))
                model = self.engine.load(adapter_id, model_dir, device, fingerprint)
                if action == "scan":
                    last_update = 0.0

                    def report(position, total, detail):
                        nonlocal last_update
                        now = time.monotonic()
                        if position in (0, total) or now - last_update >= 0.15:
                            self.events.put(("progress", (position, total, detail, model.device)))
                            last_update = now

                    result = index.refresh(model, report, self.cancel.is_set)
                    self.events.put(("scan", (result, index.count(), model.device)))
                else:
                    self.events.put(("status", f"Searching on {model.device.upper()}…"))
                    query = model.embed_image(read_image(value)) if action == "image" else model.embed_text(value)
                    self.events.put(("results", (index.search(query, media_filter), action, value, model.device)))
            except Exception as error:
                self.events.put(("error", f"{type(error).__name__}: {error}"))

        threading.Thread(target=work, daemon=True).start()

    def scan(self):
        self.start("scan")

    def search_text(self):
        text = self.query.get().strip()
        if text:
            self.start("text", text)
        elif not self.busy:
            self.status.set("Enter a description to search for.")

    def pick_image(self):
        if "image" not in ADAPTERS[self.adapters[self.adapter.get()]].kinds:
            self.status.set("The selected model does not support image queries.")
            return
        selected = filedialog.askopenfilename(parent=self.window, title="Choose a reference image", filetypes=[
            ("Images", " ".join(f"*{suffix}" for suffix in sorted(IMAGE_SUFFIXES))), ("All files", "*"),
        ])
        if selected:
            self.start("image", Path(selected))

    def filter_changed(self, event=None):
        if self.last_query:
            self.start(*self.last_query)

    def update_app(self):
        if self.busy:
            return
        self.busy = True
        for control in self.controls:
            control.state(["disabled"])
        self.status.set("Checking for updates and preparing the new version…")
        self.progress.start()

        def update():
            try:
                source = Path(__file__).resolve().parents[1]
                result = subprocess.run(
                    ["cmd.exe", "/d", "/c", "Update.cmd", "--from-app"],
                    cwd=source, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                    errors="replace", creationflags=subprocess.CREATE_NO_WINDOW,
                )
                lines = result.stdout.strip().splitlines()
                if result.returncode == 0 and "MEDIA_SCOUT_UPDATED" in lines:
                    self.events.put(("updated", None))
                elif result.returncode == 0 and "MEDIA_SCOUT_CURRENT" in lines:
                    self.events.put(("update-current", None))
                else:
                    self.events.put(("update-error", "\n".join(lines[-14:])[-1600:]))
            except OSError as error:
                self.events.put(("update-error", str(error)))

        threading.Thread(target=update, daemon=True).start()

    def poll(self):
        for _ in range(30):
            try:
                event, value = self.events.get_nowait()
            except queue.Empty:
                break
            if event == "status":
                self.status.set(value)
            elif event == "progress":
                position, total, detail, device = value
                self.progress["value"] = 100 * position / total if total else 0
                self.status.set(f"{position:,} / {total:,} · {device.upper()} · {detail}" if total else detail)
            else:
                self.busy = False
                self.cancel_button.state(["disabled"])
                for control in self.controls:
                    control.state(["!disabled"])
                self.progress.stop()
                self.progress["value"] = 0
                if event == "scan":
                    self.scan_finished(*value)
                elif event == "results":
                    self.show_results(*value)
                elif event == "updated":
                    self.close()
                    return
                elif event == "update-current":
                    self.status.set("Media Scout is up to date.")
                elif event == "update-error":
                    self.status.set("Update failed. You can keep using this version.")
                    messagebox.showerror("Media Scout update failed", value or self.status.get(), parent=self.window)
                else:
                    message = value.splitlines()[0]
                    self.status.set(message[:240])
                    messagebox.showerror("Media Scout", value, parent=self.window)
        self.window.after(60, self.poll)

    def scan_finished(self, result: ScanResult, count: int, device: str):
        self.errors = result.errors
        self.last_query = None
        self.error_button.state(["!disabled" if self.errors else "disabled"])
        prefix = "Scan stopped" if result.cancelled else "Scan complete"
        self.matches = []
        self.results_title.set("Results")
        self.render()
        self.status.set(f"{prefix} · {count:,} files in index · {result.indexed:,} updated · "
                        f"{result.removed:,} removed · {len(self.errors):,} errors · {device.upper()}")

    def show_errors(self):
        dialog = tk.Toplevel(self.window, bg=PANEL)
        dialog.title("Scan errors")
        dialog.geometry("680x360")
        content = tk.Text(dialog, bg=CARD, fg=TEXT, wrap="word", padx=12, pady=12, font=(FONT, 10))
        content.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(dialog, orient="vertical", command=content.yview)
        scrollbar.pack(side="right", fill="y")
        content.configure(yscrollcommand=scrollbar.set)
        content.insert("1.0", "\n\n".join(self.errors))
        content.configure(state="disabled")

    def show_results(self, matches, action, value, device):
        self.matches = matches
        self.last_query = (action, value)
        self.results_title.set(f"Results · {len(matches)} shown")
        summary = f"Similar to {value.name}" if action == "image" else f"Search for “{value}”"
        self.status.set(f"{summary[:160]} · {device.upper()}")
        self.render()
        self.canvas.yview_moveto(0)

    def resize_cards(self, event):
        self.canvas.itemconfigure(self.cards_id, width=event.width)
        columns = min(4, max(2, event.width // 225))
        if self.columns != columns:
            self.columns = columns
            self.render()

    def scroll_results(self, event):
        if self.canvas.winfo_rootx() <= event.x_root <= self.canvas.winfo_rootx() + self.canvas.winfo_width():
            if self.canvas.winfo_rooty() <= event.y_root <= self.canvas.winfo_rooty() + self.canvas.winfo_height():
                self.canvas.yview_scroll(-int(event.delta / 120) * 2, "units")

    def render(self):
        for child in self.cards.winfo_children():
            child.destroy()
        self.photos.clear()
        if not self.matches:
            empty = "No matching media for this filter." if self.results_title.get().endswith("0 shown") else "Search results will appear here."
            panel = tk.Frame(self.cards, bg=PANEL)
            panel.pack(fill="x")
            self.label(panel, empty, background=PANEL, color=MUTED).pack(pady=36)
            return
        columns = self.columns or 3
        for column in range(4):
            self.cards.columnconfigure(column, weight=int(column < columns), uniform="tiles")
        for position, match in enumerate(self.matches):
            card = self.build_card(match)
            row, column = divmod(position, columns)
            card.grid(row=row, column=column, sticky="nsew", padx=(0, 9), pady=(0, 9))

    def build_card(self, match: Match):
        card = tk.Frame(self.cards, bg=CARD, width=210)
        preview = tk.Frame(card, bg=PREVIEW, height=137)
        preview.pack(fill="x")
        preview.pack_propagate(False)
        with Image.open(io.BytesIO(match.preview)) as bitmap:
            bitmap.thumbnail((174, 126), Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(bitmap, master=self.window)
        self.photos.append(photo)
        artwork = tk.Label(preview, image=photo, bg=PREVIEW, bd=0, cursor="hand2")
        artwork.pack(expand=True)
        artwork.bind("<Button-1>", lambda event: self.open_path(match.path))
        name = match.path.name
        if len(name) > 24:
            name = f"{name[:15]}…{name[-8:]}"
        self.label(card, name, background=CARD, bold=True).pack(anchor="w", padx=8, pady=(6, 0))
        meta = "Image" if match.kind == "image" else f"Video  {timestamp(match.start)}–{timestamp(match.end)}"
        self.label(card, f"{meta}  ·  {match.score:.2f}", background=CARD, color=MUTED, size=9).pack(anchor="w", padx=8)
        actions = tk.Frame(card, bg=CARD)
        actions.pack(fill="x", padx=4, pady=(4, 5))
        ttk.Button(actions, text="Open", command=lambda: self.open_path(match.path)).pack(side="left")
        ttk.Button(actions, text="Show in folder", command=lambda: self.open_path(match.path, reveal=True)).pack(side="left")
        return card

    def open_path(self, path: Path, reveal=False):
        if not path.is_file():
            self.status.set("This file is unavailable. Refresh the folder to update the index.")
            return
        if reveal:
            def select_in_explorer():
                try:
                    reveal_file(path)
                except OSError as error:
                    self.events.put(("status", f"Could not show {path.name} in Explorer. {error}"))

            threading.Thread(target=select_in_explorer, daemon=True).start()
            return
        try:
            os.startfile(path)
        except OSError as error:
            self.status.set(f"Could not open {path.name}. {error}")

    def close(self):
        self.cancel.set()
        self.window.destroy()


def main():
    data = data_directory()
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["HF_MODULES_CACHE"] = str(data / "model-code")
    window = tk.Tk()
    App(window, data)
    ready = os.environ.get("MEDIA_SCOUT_READY_FILE")
    if ready:
        window.update_idletasks()
        Path(ready).touch()
    window.mainloop()
