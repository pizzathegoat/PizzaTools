from collections import OrderedDict
import math
import tkinter as tk
from tkinter import font as tkfont

import customtkinter as ctk
from PIL import Image, ImageOps, ImageTk


class GameGrid(ctk.CTkFrame):
    def __init__(self, master, open_folder, remove_game, request_metadata):
        super().__init__(master, fg_color="transparent")
        self.open_folder = open_folder
        self.remove_game = remove_game
        self.request_metadata = request_metadata
        self.games = []
        self.metadata = {}
        self.photos = OrderedDict()
        self.icons = {}
        self.colors = {}
        self.text_color = "#FFFFFF"
        self.columns = 2
        self.row_height = 220
        self.scale = 1
        self.selected = 0
        self.render_job = None
        self.wheel_delta = 0
        self.empty_text = "No games in this folder yet"
        self.empty_help = "Drop Lua files into Home to add games."
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, takefocus=True,
                                yscrollincrement=1)
        self.scrollbar = ctk.CTkScrollbar(self, command=self._scroll)
        self.scrollbar.pack(side="right", fill="y", padx=(4, 0))
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.configure(yscrollcommand=self._view_changed)
        self.canvas.bind("<Configure>", self._resize)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Button-4>", lambda event: self._scroll("scroll", -64, "units"))
        self.canvas.bind("<Button-5>", lambda event: self._scroll("scroll", 64, "units"))
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<Motion>", self._motion)
        for key in ("Up", "Down", "Left", "Right", "Home", "End", "Prior", "Next"):
            self.canvas.bind(f"<{key}>", self._key)
        self.canvas.bind("<Return>", self._open_selected)
        self.canvas.bind("<Delete>", self._remove_selected)
        self.canvas.bind("<FocusIn>", lambda event: self._schedule())
        self.canvas.bind("<FocusOut>", lambda event: self._schedule())
        self.bind("<Map>", lambda event: self._schedule())
        self.canvas.bind("<Expose>", lambda event: self._schedule())
        self.fonts = {}
        self.card_items = {}
        self._drawing_items = []
        self._drawing_index = 0

    def set_theme(self, colors, text_color):
        signature = (tuple(sorted(colors.items())), text_color)
        if getattr(self, "_theme_signature", None) == signature:
            return
        self._theme_signature = signature
        self.colors = dict(colors)
        self.text_color = text_color
        self.canvas.configure(background=colors["card"])
        self.scrollbar.configure(fg_color=colors["card"], button_color=colors["accent"])
        self._schedule()

    def set_games(self, games, query=""):
        signature = tuple((game["appid"], game["file_path"], game["file_state"]) for game in games)
        unchanged = signature == getattr(self, "_game_signature", None)
        self._game_signature = signature
        self.games = list(games)
        self.empty_text = "No matching games" if query else "No games in this folder yet"
        self.empty_help = "Try a different title or App ID." if query else "Drop Lua files into Home to add games."
        if unchanged:
            if not games:
                self._schedule()
            return
        self.selected = 0
        self._resize()
        self.canvas.yview_moveto(0)
        if self.render_job is not None:
            self.after_cancel(self.render_job)
        self._render()

    def update_metadata(self, appid, title, thumbnail_path, image=None):
        previous = self.metadata.get(appid)
        self.metadata[appid] = (title, thumbnail_path, image)
        if previous and previous[1] != thumbnail_path:
            for key in list(self.photos):
                if key[0] == appid:
                    del self.photos[key]
        start, end = self._visible_range()
        if any(game["appid"] == appid for game in self.games[start:end]):
            self._schedule()

    def _resize(self, event=None):
        self.scale = self._get_widget_scaling()
        width = max(1, self.canvas.winfo_width())
        self.columns = max(1, min(4, int(width / (170 * self.scale))))
        self.row_height = round(220 * self.scale)
        height = math.ceil(len(self.games) / self.columns) * self.row_height
        self.canvas.configure(scrollregion=(0, 0, width, max(height, self.canvas.winfo_height())))
        sizes = {"title": (12, "bold"), "id": (10, "normal"), "button": (10, "bold"), "empty": (13, "bold")}
        if getattr(self, "_font_scale", None) != self.scale:
            self._font_scale = self.scale
            for name, (size, weight) in sizes.items():
                if name not in self.fonts:
                    self.fonts[name] = tkfont.Font(self, family="Arial", weight=weight)
                self.fonts[name].configure(size=-round(size * self.scale))
        self._schedule()

    def _visible_range(self):
        first_row = max(0, int(self.canvas.canvasy(0) // self.row_height) - 1)
        last_row = int(self.canvas.canvasy(self.canvas.winfo_height()) // self.row_height) + 2
        return first_row * self.columns, min(len(self.games), last_row * self.columns)

    def _view_changed(self, first, last):
        self.scrollbar.set(first, last)
        self._schedule()

    def _scroll(self, *args):
        self.canvas.yview(*args)

    def _wheel(self, event):
        self.wheel_delta += event.delta / 120 * 64 * self.scale
        pixels = int(self.wheel_delta)
        self.wheel_delta -= pixels
        if pixels:
            self._scroll("scroll", -pixels, "units")
        return "break"

    def _schedule(self):
        if self.render_job is None:
            self.render_job = self.after(16, self._render)

    def _render(self):
        self.render_job = None
        if not self.winfo_ismapped() or not self.colors:
            return
        active = set()
        if not self.games:
            active.add("empty")
            self._drawing_items = self.card_items.setdefault("empty", [])
            self._drawing_index = 0
            x = self.canvas.winfo_width() // 2
            y = self.canvas.canvasy(40 * self.scale)
            self._draw_item("text", x, y, text=self.empty_text, fill=self.text_color,
                            font=self.fonts["empty"], width=self.canvas.winfo_width() - 24)
            self._draw_item("text", x, y + 30 * self.scale, text=self.empty_help, fill="#AEBBD0",
                            font=self.fonts["id"], width=self.canvas.winfo_width() - 24)
        else:
            start, end = self._visible_range()
            for index in range(start, end):
                game = self.games[index]
                active.add(game["appid"])
                self._drawing_items = self.card_items.setdefault(game["appid"], [])
                self._drawing_index = 0
                self._draw_card(index, game)
        for appid in list(self.card_items):
            if appid not in active:
                for item, _, _, _ in self.card_items.pop(appid):
                    self.canvas.delete(item)

    def _draw_item(self, kind, *coordinates, **options):
        coordinates = tuple(coordinates)
        if self._drawing_index < len(self._drawing_items):
            item, previous_kind, previous_coordinates, previous_options = self._drawing_items[self._drawing_index]
            if previous_kind != kind:
                self.canvas.delete(item)
                item = getattr(self.canvas, "create_" + kind)(*coordinates, **options)
            else:
                if coordinates != previous_coordinates:
                    self.canvas.coords(item, *coordinates)
                if options != previous_options:
                    self.canvas.itemconfigure(item, **options)
            self._drawing_items[self._drawing_index] = item, kind, coordinates, options
        else:
            item = getattr(self.canvas, "create_" + kind)(*coordinates, **options)
            self._drawing_items.append((item, kind, coordinates, options))
        self._drawing_index += 1
        return item

    def _bounds(self, index):
        gap = round(6 * self.scale)
        cell_width = self.canvas.winfo_width() / self.columns
        left = round(index % self.columns * cell_width) + gap
        right = round((index % self.columns + 1) * cell_width) - gap
        top = index // self.columns * self.row_height + gap
        return left, top, right, top + self.row_height - gap * 2

    def _round_rect(self, left, top, right, bottom, fill, outline="", radius=8):
        radius = min(round(radius * self.scale), (right - left) // 2, (bottom - top) // 2)
        points = (left + radius, top, right - radius, top, right, top, right, top + radius,
                  right, bottom - radius, right, bottom, right - radius, bottom,
                  left + radius, bottom, left, bottom, left, bottom - radius, left, top + radius, left, top)
        return self._draw_item("polygon", *points, smooth=True, splinesteps=16, fill=fill, outline=outline)

    def _photo(self, appid, path, image, width, height):
        key = appid, path, width, height
        if key in self.photos:
            self.photos.move_to_end(key)
            return self.photos[key]
        try:
            fitted = ImageOps.fit(image, (width, height), method=Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(fitted, master=self.canvas)
        except (OSError, ValueError):
            return None
        self.photos[key] = photo
        while len(self.photos) > 96:
            self.photos.popitem(last=False)
        return photo

    def _draw_card(self, index, game):
        s = self.scale
        left, top, right, bottom = self._bounds(index)
        focused = self.canvas.focus_get() == self.canvas and self.selected == index
        self._round_rect(left, top, right, bottom, self.colors["bg"],
                         "#91B9FF" if focused else "", radius=12)
        x, y = left + round(10 * s), top + round(10 * s)
        width = max(1, right - x - round(10 * s))
        height = round(82 * s)
        title, path, image = self.metadata.get(game["appid"], (f"App {game['appid']}", None, None))
        photo = self._photo(game["appid"], path, image, width, height) if image is not None else None
        if photo:
            self._draw_item("image", x, y, image=photo, anchor="nw")
        else:
            self._draw_item("text", (left + right) // 2, y + height // 2,
                                    text="Artwork unavailable" if game["appid"] in self.metadata else "Loading artwork…",
                                    fill="#AEBBD0", font=self.fonts["id"], width=width)
        lines = []
        line = ""
        for word in title.split():
            candidate = (line + " " + word).strip()
            if line and self.fonts["title"].measure(candidate) > width:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
        if len(lines) > 2 or self.fonts["title"].measure(lines[-1]) > width:
            lines = lines[:2]
            while lines[-1] and self.fonts["title"].measure(lines[-1] + "…") > width:
                lines[-1] = lines[-1][:-1]
            lines[-1] += "…"
        self._draw_item("text", x, top + round(101 * s), text="\n".join(lines), fill=self.text_color,
                                font=self.fonts["title"], anchor="nw")
        self._draw_item("text", x, bottom - round(55 * s), text=f"APP ID  {game['appid']}",
                                fill="#C6D4E5", font=self.fonts["id"], anchor="nw")
        button_top = bottom - round(39 * s)
        middle = (left + right) // 2
        self._round_rect(x - 2, button_top, middle - 3, bottom - round(10 * s), self.colors["btn"])
        self._round_rect(middle + 3, button_top, right - round(8 * s), bottom - round(10 * s),
                         self.colors["bg"], "#713543")
        folder_x = (x - 2 + middle - 3) // 2
        remove_x = (middle + 3 + right - round(8 * s)) // 2
        button_y = button_top + round(14 * s)
        for center, text, icon, color in (
            (folder_x, "Folder", "folder-open", "#FFFFFF"),
            (remove_x, "Remove", "trash-2", "#FF9999"),
        ):
            image = self._icon(icon, color)
            text_width = self.fonts["button"].measure(text)
            icon_width = round(12 * s)
            label_left = round(center - (text_width + icon_width + 4 * s) / 2)
            self._draw_item("image", label_left, button_y, image=image, anchor="w")
            self._draw_item("text", label_left + icon_width + round(4 * s), button_y,
                                    text=text, font=self.fonts["button"], fill=color, anchor="w")
        self.request_metadata(game["appid"])

    def _icon(self, name, color):
        size = round(12 * self.scale)
        key = name, color, size
        if key not in self.icons:
            source = self.winfo_toplevel()._get_ui_icon(name, color, 12).cget("dark_image")
            image = source.resize((size, size), Image.Resampling.LANCZOS)
            self.icons[key] = ImageTk.PhotoImage(image, master=self.canvas)
        return self.icons[key]

    def _hit(self, event):
        column = min(self.columns - 1, int(event.x / max(1, self.canvas.winfo_width() / self.columns)))
        row = int(self.canvas.canvasy(event.y) // self.row_height)
        index = row * self.columns + column
        if not 0 <= index < len(self.games):
            return None, None
        left, top, right, bottom = self._bounds(index)
        y = self.canvas.canvasy(event.y)
        if not left <= event.x <= right or not top <= y <= bottom:
            return None, None
        action = None
        if bottom - 39 * self.scale <= y <= bottom - 10 * self.scale:
            action = "folder" if event.x < (left + right) / 2 else "remove"
        return index, action

    def _motion(self, event):
        _, action = self._hit(event)
        self.canvas.configure(cursor="hand2" if action else "")

    def _click(self, event):
        self.canvas.focus_set()
        index, action = self._hit(event)
        if index is None:
            return
        self.selected = index
        self._schedule()
        if action == "folder":
            self._open_selected()
        elif action == "remove":
            self._remove_selected()

    def _open_selected(self, event=None):
        if self.games:
            self.open_folder(self.games[self.selected]["file_path"])
        return "break"

    def _remove_selected(self, event=None):
        if self.games:
            self.remove_game(self.games[self.selected])
        return "break"

    def _key(self, event):
        if not self.games:
            return "break"
        page = max(1, self.canvas.winfo_height() // self.row_height) * self.columns
        changes = {"Left": -1, "Right": 1, "Up": -self.columns, "Down": self.columns,
                   "Prior": -page, "Next": page}
        if event.keysym == "Home":
            self.selected = 0
        elif event.keysym == "End":
            self.selected = len(self.games) - 1
        else:
            self.selected = max(0, min(len(self.games) - 1, self.selected + changes[event.keysym]))
        _, top, _, bottom = self._bounds(self.selected)
        view_top = self.canvas.canvasy(0)
        height = self.canvas.winfo_height()
        total = max(height, math.ceil(len(self.games) / self.columns) * self.row_height)
        if top < view_top:
            self.canvas.yview_moveto(top / total)
        elif bottom > view_top + height:
            self.canvas.yview_moveto((bottom - height) / total)
        self._schedule()
        return "break"

    def destroy(self):
        if self.render_job is not None:
            self.after_cancel(self.render_job)
        super().destroy()
