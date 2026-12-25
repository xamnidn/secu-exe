"""Advanced Options overlay for the main view."""

import tkinter as tk

from secu.ui.components import Tooltip
from secu.ui.theme import FONT_FAMILY, WARNING_COLOR


class AdvancedPanel:
    SHADOW_OFFSET = 2
    ANIMATION_STEPS = 12
    ANIMATION_MS = 12

    def __init__(
        self,
        view,
        app,
        *,
        upper_var,
        lower_var,
        number_var,
        symbol_var,
        device_var,
        length_var,
        on_device_toggle,
    ):
        self.view = view
        self.app = app
        self.var_upper = upper_var
        self.var_lower = lower_var
        self.var_number = number_var
        self.var_symbol = symbol_var
        self.var_device_bind = device_var
        self._pw_length = length_var
        self._on_device_toggle = on_device_toggle

        self._open = False
        self._animating = False
        self._container = None
        self._frame = None
        self._toggle_button = None
        self._chip_traces = []
        self.spin_length = None

        self.chk_device = None
        self._adv_top = None
        self._adv_title = None
        self._adv_close_btn = None
        self._adv_sep = None
        self._adv_char_lbl = None
        self._param_frame = None
        self._length_frame = None
        self._length_lbl = None
        self._length_hint = None

    @property
    def is_open(self):
        return self._open

    @property
    def is_animating(self):
        return self._animating

    def attach_button(self, button):
        self._toggle_button = button

    def _set_button_text(self, text):
        if self._toggle_button is not None:
            self._toggle_button.config(text=text)

    @staticmethod
    def _exists(widget):
        if widget is None:
            return False
        try:
            return bool(widget.winfo_exists())
        except tk.TclError:
            return False

    def toggle(self):
        if self._animating:
            return
        if self._open:
            self.close()
        else:
            self.open()

    def open(self):
        if self._open or self._animating:
            return
        self._open = True
        self._animating = True
        self._set_button_text("\u25b2  Advanced Options")

        self.view.update_idletasks()
        self_h = self.view.winfo_height()
        self_w = self.view.winfo_width()
        overlay_h = self_h // 2
        target_y = self_h - overlay_h
        shadow_offset = self.SHADOW_OFFSET

        # Shadow container -- slightly larger, offset bottom-right
        self._container = tk.Frame(
            self.view,
            bg=self.app.theme.get_shadow_color(),
        )
        self._container.place(
            x=shadow_offset,
            y=self_h + shadow_offset,
            width=self_w - shadow_offset,
            height=overlay_h,
        )

        # Inner panel sits on top, offset top-left leaving shadow visible bottom-right
        self._frame = tk.Frame(
            self._container,
            bg=self.app.theme.get_bg_card(),
            highlightthickness=1,
            highlightbackground=self.app.theme.get_border_color(),
        )
        self._frame.place(
            x=0,
            y=0,
            width=self_w - shadow_offset - shadow_offset,
            height=overlay_h - shadow_offset,
        )

        self._build_content(self._frame)
        self._animate_open(target_y, self_h, overlay_h, self_w, shadow_offset)

    def _animate_open(self, target_y, self_h, overlay_h, self_w, shadow_offset):
        start_y = self_h
        steps = self.ANIMATION_STEPS
        delta = (target_y - start_y) / steps
        container = self._container

        def step(current_y, count):
            if container is None or not self._exists(container):
                self._animating = False
                return
            if count >= steps:
                container.place(
                    x=shadow_offset,
                    y=target_y + shadow_offset,
                    width=self_w - shadow_offset,
                    height=overlay_h,
                )
                self._animating = False
                return
            new_y = int(current_y + delta)
            container.place(
                x=shadow_offset,
                y=new_y + shadow_offset,
                width=self_w - shadow_offset,
                height=overlay_h,
            )
            self.app.root.after(
                self.ANIMATION_MS, lambda: step(new_y, count + 1)
            )

        step(start_y, 0)

    def _clear_chip_traces(self):
        for variable, trace_id in self._chip_traces:
            try:
                variable.trace_remove("write", trace_id)
            except tk.TclError:
                pass
        self._chip_traces = []

    def close(self):
        if self._animating:
            return
        self._open = False
        self._animating = True
        self._clear_chip_traces()
        self._set_button_text("\u25bc  Advanced Options")

        if self.spin_length is not None:
            try:
                self._pw_length.set(self.spin_length.get())
            except Exception:
                pass

        self.view.update_idletasks()
        self_h = self.view.winfo_height()
        self_w = self.view.winfo_width()
        overlay_h = self_h // 2
        current_y = self_h - overlay_h
        shadow_offset = self.SHADOW_OFFSET

        container = self._container
        self._container = None
        self._frame = None
        self.spin_length = None

        self._animate_close(
            container, current_y, self_h, overlay_h, self_w, shadow_offset
        )

    def _animate_close(
        self, container, start_y, self_h, overlay_h, self_w, shadow_offset
    ):
        steps = self.ANIMATION_STEPS
        delta = (self_h - start_y) / steps

        def step(current_y, count):
            if container is None or not self._exists(container):
                self._animating = False
                return
            if count >= steps:
                container.destroy()
                self._animating = False
                return
            new_y = int(current_y + delta)
            container.place(
                x=shadow_offset,
                y=new_y + shadow_offset,
                width=self_w - shadow_offset,
                height=overlay_h,
            )
            self.app.root.after(
                self.ANIMATION_MS, lambda: step(new_y, count + 1)
            )

        step(start_y, 0)

    def _build_content(self, parent):
        theme = self.app.theme

        # Top bar
        top = tk.Frame(parent, bg=theme.get_bg_card())
        top.pack(fill="x", padx=18, pady=(14, 8))
        self._adv_top = top

        self._adv_title = tk.Label(
            top,
            text="ADVANCED OPTIONS",
            font=(FONT_FAMILY, 10, "bold"),
            bg=theme.get_bg_card(),
            fg=theme.get_text_main(),
        )
        self._adv_title.pack(side="left")

        self._adv_close_btn = tk.Button(
            top,
            text="\u2715",
            bg=theme.get_bg_card(),
            fg=theme.get_text_muted(),
            font=(FONT_FAMILY, 11),
            relief="flat", bd=0,
            cursor="hand2",
            padx=4, pady=0,
            takefocus=0,
            command=self.close,
            activebackground=theme.get_bg_card(),
            activeforeground=WARNING_COLOR,
        )
        self._adv_close_btn.pack(side="right")
        self._adv_close_btn.bind(
            "<Enter>", lambda e: self._adv_close_btn.config(fg=WARNING_COLOR)
        )
        self._adv_close_btn.bind(
            "<Leave>",
            lambda e: self._adv_close_btn.config(fg=theme.get_text_muted()),
        )

        # Separator
        self._adv_sep = tk.Frame(parent, height=1, bg=theme.get_separator_color())
        self._adv_sep.pack(fill="x", padx=18, pady=(0, 12))

        # Character Parameters
        self._adv_char_lbl = tk.Label(
            parent,
            text="CHARACTER PARAMETERS",
            bg=theme.get_bg_card(),
            fg=theme.get_text_muted(),
            anchor="w",
            font=(FONT_FAMILY, 8, "bold"),
        )
        self._adv_char_lbl.pack(anchor="w", padx=18)

        param_frame = tk.Frame(parent, bg=theme.get_bg_card())
        param_frame.pack(fill="x", padx=18, pady=(6, 12))
        param_frame.columnconfigure((0, 1), weight=1)
        self._param_frame = param_frame

        self._chip_upper = self._create_chip(
            param_frame, "A-Z  Uppercase", self.var_upper, 0, 0
        )
        self._chip_lower = self._create_chip(
            param_frame, "a-z  Lowercase", self.var_lower, 0, 1
        )
        self._chip_number = self._create_chip(
            param_frame, "0-9  Numbers", self.var_number, 1, 0
        )
        self._chip_symbol = self._create_chip(
            param_frame, "!@#  Symbols", self.var_symbol, 1, 1
        )

        # Password Length + Device Bind
        length_frame = tk.Frame(parent, bg=theme.get_bg_card())
        length_frame.pack(fill="x", padx=18, pady=(0, 8))
        self._length_frame = length_frame

        self._length_lbl = tk.Label(
            length_frame,
            text="Password Length:",
            font=(FONT_FAMILY, 9),
            bg=theme.get_bg_card(),
            fg=theme.get_text_main(),
        )
        self._length_lbl.pack(side="left")

        self.spin_length = tk.Spinbox(
            length_frame,
            from_=8, to=128, width=5,
            font=(FONT_FAMILY, 9),
            bg=theme.get_spin_bg(),
            fg=theme.get_text_main(),
            buttonbackground=theme.get_spin_bg(),
            bd=0,
            highlightthickness=1,
            highlightbackground=theme.get_border_color(),
            textvariable=self._pw_length,
        )
        self.spin_length.pack(side="left", padx=(8, 0), ipady=2)

        self._length_hint = tk.Label(
            length_frame,
            text="(8\u2013128)",
            font=(FONT_FAMILY, 8),
            bg=theme.get_bg_card(),
            fg=theme.get_text_muted(),
        )
        self._length_hint.pack(side="left", padx=(6, 0))

        self.chk_device = tk.Checkbutton(
            length_frame,
            text="Bind to device",
            variable=self.var_device_bind,
            font=(FONT_FAMILY, 8),
            bg=theme.get_bg_card(),
            fg=theme.get_text_muted(),
            activebackground=theme.get_bg_card(),
            selectcolor=theme.get_bg_card(),
            cursor="hand2",
            takefocus=0,
            command=self._on_device_toggle,
        )
        self.chk_device.pack(side="right")
        Tooltip(
            self.chk_device,
            "Bind to device: password can only be regenerated on this machine.\n"
            "Leave unchecked for portability across devices.",
            theme,
        )

    def _create_chip(self, parent, text, variable, row, col):
        theme = self.app.theme
        btn = tk.Checkbutton(
            parent,
            text=text,
            variable=variable,
            indicatoron=False,
            relief="flat", bd=1,
            highlightthickness=1,
            highlightbackground=theme.get_border_color(),
            bg=theme.get_chip_off(),
            fg=theme.get_text_main(),
            selectcolor=theme.get_chip_on(),
            activebackground=theme.get_chip_off(),
            font=(FONT_FAMILY, 9),
            cursor="hand2",
            padx=12, pady=6,
        )
        btn.grid(row=row, column=col, sticky="ew", padx=3, pady=3)

        def on_enter(e):
            btn.config(
                bg=theme.get_chip_hov_on()
                if variable.get()
                else theme.get_chip_hov_off()
            )

        def on_leave(e):
            btn.config(
                bg=theme.get_chip_on()
                if variable.get()
                else theme.get_chip_off()
            )

        btn.bind("<Enter>", on_enter)
        btn.bind("<Leave>", on_leave)
        trace_id = variable.trace_add(
            "write",
            lambda *a: btn.config(
                bg=theme.get_chip_on()
                if variable.get()
                else theme.get_chip_off()
            ),
        )
        self._chip_traces.append((variable, trace_id))
        return btn

    def sync_device_bind_color(self):
        if self.chk_device is None or not self._exists(self.chk_device):
            return
        theme = self.app.theme
        self.chk_device.config(
            fg=WARNING_COLOR
            if self.var_device_bind.get()
            else theme.get_text_muted()
        )

    def apply_theme(self):
        if self._frame is None or not self._exists(self._frame):
            return
        theme = self.app.theme
        bg = theme.get_bg_card()
        txt = theme.get_text_main()
        muted = theme.get_text_muted()
        border = theme.get_border_color()
        shadow = theme.get_shadow_color()
        chip_off = theme.get_chip_off()
        chip_on = theme.get_chip_on()
        sep = theme.get_separator_color()
        spin_bg = theme.get_spin_bg()

        if self._container is not None and self._exists(self._container):
            self._container.config(bg=shadow)
        self._frame.config(bg=bg, highlightbackground=border)
        self._adv_top.configure(bg=bg)
        self._adv_title.config(bg=bg, fg=txt)
        self._adv_close_btn.config(bg=bg, activebackground=bg)
        self._adv_sep.config(bg=sep)
        self._adv_char_lbl.config(bg=bg, fg=muted)
        self._param_frame.configure(bg=bg)
        for widget in self._param_frame.winfo_children():
            if isinstance(widget, tk.Checkbutton):
                widget.config(
                    bg=chip_off,
                    fg=txt,
                    selectcolor=chip_on,
                    highlightbackground=border,
                    activebackground=chip_off,
                )
        self._length_frame.configure(bg=bg)
        self._length_lbl.config(bg=bg, fg=txt)
        if self.spin_length is not None and self._exists(self.spin_length):
            self.spin_length.config(
                bg=spin_bg,
                fg=txt,
                highlightbackground=border,
                buttonbackground=spin_bg,
            )
        if self._length_hint is not None and self._exists(self._length_hint):
            self._length_hint.config(bg=bg, fg=muted)
        if self.chk_device is not None and self._exists(self.chk_device):
            self.chk_device.config(
                bg=bg,
                activebackground=bg,
                selectcolor=bg,
                fg=WARNING_COLOR
                if self.var_device_bind.get()
                else muted,
            )
