import tkinter as tk
from tkinter import messagebox

from secu.core.crypto_engine import CryptoEngine, HAS_ARGON
from secu.ui.clipboard_controller import ClipboardController
from secu.ui.components import Tooltip
from secu.ui.generation_controller import (
    GenerationController,
    InputError,
    prepare_request,
)
from secu.ui.theme import (
    ACCENT_BLUE,
    ACCENT_HOVER,
    FONT_FAMILY,
    WARNING_COLOR,
)
from secu.utils.platform import ClipboardManager
from secu.utils.normalizer import ServiceNormalizer

from .advanced_panel import AdvancedPanel
from .base_view import BaseView


class MainView(BaseView):
    PLACEHOLDER_MASTER = "Type master password..."
    PLACEHOLDER_SERVICE = "e.g., google.com"

    def __init__(self, parent, app):
        super().__init__(parent, app)

        # Results come back from the worker thread through a queue; Tk is
        # only touched on the main thread. A generation id discards stale
        # results when a request is superseded.
        self._generation = GenerationController()
        self._poll_id = None

        # Generation variables -- always available regardless of accordion state
        self.var_upper = tk.BooleanVar(value=True)
        self.var_lower = tk.BooleanVar(value=True)
        self.var_number = tk.BooleanVar(value=True)
        self.var_symbol = tk.BooleanVar(value=True)
        self.var_device_bind = tk.BooleanVar(value=False)
        self._pw_length = tk.StringVar(value="16")
        self._service_var = tk.StringVar(value=self.PLACEHOLDER_SERVICE)

        self.advanced = AdvancedPanel(
            self,
            self.app,
            upper_var=self.var_upper,
            lower_var=self.var_lower,
            number_var=self.var_number,
            symbol_var=self.var_symbol,
            device_var=self.var_device_bind,
            length_var=self._pw_length,
            on_device_toggle=self._on_device_bind_toggle,
        )

        self.build()
        self.apply_theme()
        self._setup_tab_order()
        self._setup_return_bindings()

        self.clipboard = ClipboardController(
            self.app.root,
            ClipboardManager,
            on_clear_display=self._clear_output_widgets,
            on_countdown=self._set_countdown_text,
            on_status=self._set_success_status,
            on_restore_tip=self._restore_tip_after,
            on_copied=self._show_copied_button,
            on_copy_reset=self._reset_copy_button,
        )

        # Live preview trace
        self._service_var.trace_add("write", self._update_preview)

    def build(self):
        self._build_header()
        self._build_master_field()
        self._build_service_field()
        self._build_generate_button()
        self._build_output_area()
        self._build_bottom_bar()

    # -- Header ---------------------------------------------------------------

    def _build_header(self):
        top_row = tk.Frame(self, bg=self.app.theme.get_bg_card())
        top_row.pack(fill="x", pady=(0, 2))
        self._top_row = top_row

        left_group = tk.Frame(top_row, bg=self.app.theme.get_bg_card())
        left_group.pack(side="left")
        self._left_group = left_group

        if self.app.favicon_header:
            self._lbl_icon = tk.Label(
                left_group, image=self.app.favicon_header,
                bg=self.app.theme.get_bg_card()
            )
            self._lbl_icon.pack(side="left", padx=(0, 10))
        else:
            self._lbl_icon = None

        self._header_title_lbl = tk.Label(
            left_group,
            text="SECU PASSWORD GENERATOR",
            font=(FONT_FAMILY, 14, "bold"),
            bg=self.app.theme.get_bg_card(),
            fg=self.app.theme.get_text_main(),
        )
        self._header_title_lbl.pack(side="left")

        self._hamburger_btn = tk.Button(
            top_row,
            text="\u2630",
            bg=self.app.theme.get_bg_card(),
            fg=self.app.theme.get_text_muted(),
            font=(FONT_FAMILY, 13),
            relief="flat", bd=0, cursor="hand2",
            padx=4, pady=0,
            command=self._on_hamburger,
        )
        self._hamburger_btn.pack(side="right")
        self._hamburger_btn.bind("<Enter>", lambda e: self._hamburger_btn.config(fg=self.app.theme.get_accent_blue()))
        self._hamburger_btn.bind("<Leave>", self._on_hamburger_leave)

        self._header_sub_lbl = tk.Label(
            self,
            text="Secure argon2id\u2011based deterministic password generator",
            font=(FONT_FAMILY, 9),
            bg=self.app.theme.get_bg_card(),
            fg=self.app.theme.get_text_muted(),
        )
        self._header_sub_lbl.pack(anchor="w", pady=(0, 20))

    def _on_hamburger(self):
        self.app.show_hamburger_menu()
        self.app.position_hamburger_menu(self._hamburger_btn)

    def _on_hamburger_leave(self, event=None):
        self._hamburger_btn.config(
            fg=self.app.theme.get_text_main()
            if self.app.theme.dark_mode
            else self.app.theme.get_text_muted()
        )

    # -- Master Password ------------------------------------------------------

    def _build_master_field(self):
        self._master_lbl = tk.Label(
            self,
            text="MASTER PASSWORD",
            bg=self.app.theme.get_bg_card(),
            fg=self.app.theme.get_text_main(),
            anchor="w",
            font=(FONT_FAMILY, 10, "bold"),
        )
        self._master_lbl.pack(anchor="w")

        self._master_frame = tk.Frame(
            self,
            bg=self.app.theme.get_bg_card(),
            highlightthickness=1,
            highlightbackground=self.app.theme.get_border_color(),
        )
        self._master_frame.pack(fill="x", pady=(6, 16))

        self.entry_master = tk.Entry(
            self._master_frame,
            bg=self.app.theme.get_bg_card(),
            fg=self.app.theme.get_text_main(),
            bd=0, font=(FONT_FAMILY, 11),
            insertbackground=self.app.theme.get_text_main(),
        )
        self.entry_master.pack(side="left", fill="x", expand=True, ipady=9, padx=10)
        self.entry_master.insert(0, self.PLACEHOLDER_MASTER)
        self.entry_master.config(fg=self.app.theme.get_text_muted(), show="")

        self.entry_master.bind("<FocusIn>",  self._on_master_focus_in)
        self.entry_master.bind("<FocusOut>", self._on_master_focus_out)
        self.entry_master.bind("<FocusIn>",  lambda e: self._master_frame.config(
            highlightbackground=self.app.theme.get_input_border_focus()), add="+")
        self.entry_master.bind("<FocusOut>", lambda e: self._master_frame.config(
            highlightbackground=self.app.theme.get_border_color()), add="+")

        self.btn_toggle = tk.Button(
            self._master_frame,
            text="SHOW",
            bg=self.app.theme.get_bg_card(),
            fg=self.app.theme.get_text_muted(),
            font=(FONT_FAMILY, 9, "bold"),
            relief="flat", bd=0, cursor="hand2",
            padx=8, takefocus=0,
            command=self._toggle_password,
            activebackground=self.app.theme.get_bg_card(),
            activeforeground=ACCENT_HOVER,
        )
        self.btn_toggle.pack(side="right", padx=(0, 8), pady=5, fill="y")
        self.btn_toggle.bind("<Enter>", self._on_toggle_hover_in)
        self.btn_toggle.bind("<Leave>", self._on_toggle_hover_out)

    def _on_master_focus_in(self, event=None):
        if self.entry_master.get() == self.PLACEHOLDER_MASTER:
            self.entry_master.delete(0, tk.END)
            self.entry_master.config(fg=self.app.theme.get_text_main(), show="*")

    def _on_master_focus_out(self, event=None):
        if self.entry_master.get() == "":
            self.entry_master.insert(0, self.PLACEHOLDER_MASTER)
            self.entry_master.config(fg=self.app.theme.get_text_muted(), show="")

    def _toggle_password(self):
        if self.entry_master.cget("show") == "*":
            self.entry_master.config(show="")
            self.btn_toggle.config(text="HIDE", fg=ACCENT_BLUE)
        else:
            self.entry_master.config(show="*")
            self.btn_toggle.config(text="SHOW", fg=self.app.theme.get_text_muted())

    def _on_toggle_hover_in(self, event=None):
        if self.btn_toggle.cget("text") == "SHOW":
            self.btn_toggle.config(fg=ACCENT_HOVER)

    def _on_toggle_hover_out(self, event=None):
        if self.btn_toggle.cget("text") == "HIDE":
            self.btn_toggle.config(fg=ACCENT_BLUE)
        else:
            self.btn_toggle.config(fg=self.app.theme.get_text_muted())

    # -- Service Field --------------------------------------------------------

    def _build_service_field(self):
        lbl_row = tk.Frame(self, bg=self.app.theme.get_bg_card())
        lbl_row.pack(fill="x")
        self._lbl_row = lbl_row

        self._service_lbl = tk.Label(
            lbl_row,
            text="SERVICE / WEBSITE",
            bg=self.app.theme.get_bg_card(),
            fg=self.app.theme.get_text_main(),
            anchor="w",
            font=(FONT_FAMILY, 10, "bold"),
        )
        self._service_lbl.pack(side="left")

        ver_group = tk.Frame(lbl_row, bg=self.app.theme.get_bg_card())
        ver_group.pack(side="right")
        self._ver_group = ver_group

        ver_lbl = tk.Label(
            ver_group,
            text="VER",
            bg=self.app.theme.get_bg_card(),
            fg=self.app.theme.get_text_muted(),
            font=(FONT_FAMILY, 9, "bold"),
            cursor="question_arrow",
        )
        ver_lbl.pack(side="left")
        Tooltip(ver_lbl, "Rotation Version: increment when a site requires a new password", self.app.theme)

        self.spin_version = tk.Spinbox(
            ver_group,
            from_=1, to=999, width=4,
            font=(FONT_FAMILY, 9),
            bg=self.app.theme.get_spin_bg(),
            fg=self.app.theme.get_text_main(),
            buttonbackground=self.app.theme.get_spin_bg(),
            bd=0,
            highlightthickness=1,
            highlightbackground=self.app.theme.get_border_color(),
        )
        self.spin_version.pack(side="left", padx=(4, 0))
        self.spin_version.delete(0, tk.END)
        self.spin_version.insert(0, "1")

        self._svc_frame = tk.Frame(
            self,
            bg=self.app.theme.get_bg_card(),
            highlightthickness=1,
            highlightbackground=self.app.theme.get_border_color(),
        )
        self._svc_frame.pack(fill="x", pady=(6, 0))

        self.entry_service = tk.Entry(
            self._svc_frame,
            bg=self.app.theme.get_bg_card(),
            fg=self.app.theme.get_text_muted(),
            bd=0, font=(FONT_FAMILY, 11),
            insertbackground=self.app.theme.get_text_main(),
            textvariable=self._service_var,
        )
        self.entry_service.pack(fill="x", expand=True, ipady=9, padx=10)
        # Hapus insert, karena StringVar sudah berisi placeholder

        self.entry_service.bind("<FocusIn>",  self._on_svc_focus_in)
        self.entry_service.bind("<FocusOut>", self._on_svc_focus_out)
        self.entry_service.bind("<FocusIn>",  lambda e: self._svc_frame.config(
            highlightbackground=self.app.theme.get_input_border_focus()), add="+")
        self.entry_service.bind("<FocusOut>", lambda e: self._svc_frame.config(
            highlightbackground=self.app.theme.get_border_color()), add="+")

        # Live preview of normalized service name
        self._preview_label = tk.Label(
            self,
            text="",
            font=(FONT_FAMILY, 9),
            fg=self.app.theme.get_text_muted(),
            bg=self.app.theme.get_bg_card(),
        )
        self._preview_label.pack(anchor="w", padx=10, pady=(2, 4))

    def _on_svc_focus_in(self, event=None):
        if self._service_var.get() == self.PLACEHOLDER_SERVICE:
            self._service_var.set("")
            self.entry_service.config(fg=self.app.theme.get_text_main())

    def _on_svc_focus_out(self, event=None):
        if self._service_var.get() == "":
            self._service_var.set(self.PLACEHOLDER_SERVICE)
            self.entry_service.config(fg=self.app.theme.get_text_muted())

    def _update_preview(self, *args):
        """Live preview of normalized service name."""
        raw = self._service_var.get()
        if raw == self.PLACEHOLDER_SERVICE:
            self._preview_label.config(text="")
            return
        preview = ServiceNormalizer.preview(raw)
        if preview and preview != raw.strip().lower():
            self._preview_label.config(text=f"Preview: {preview}")
        else:
            self._preview_label.config(text="")

    # -- Generate Button ------------------------------------------------------

    def _build_generate_button(self):
        # Shadow wrapper -- 2px offset bottom-right
        self._gen_shadow = tk.Frame(
            self,
            bg=self.app.theme.get_shadow_color(),
        )
        self._gen_shadow.pack(fill="x", pady=(0, 16))

        self._gen_inner = tk.Frame(self._gen_shadow, bg=self.app.theme.get_bg_card())
        self._gen_inner.pack(fill="x", padx=(0, 2), pady=(0, 2))

        self.btn_generate = tk.Button(
            self._gen_inner,
            text="GENERATE PASSWORD",
            bg=ACCENT_BLUE,
            fg="white",
            font=(FONT_FAMILY, 11, "bold"),
            relief="flat", bd=0,
            cursor="hand2",
            pady=11,
            command=self.generate_logic,
            activebackground=ACCENT_HOVER,
            activeforeground="white",
        )
        self.btn_generate.pack(fill="x")
        self.btn_generate.bind("<Enter>", lambda e: (
            self.btn_generate.config(bg=ACCENT_HOVER),
            self._gen_shadow.config(bg=self.app.theme.get_shadow_color()),
        ))
        self.btn_generate.bind("<Leave>", lambda e: (
            self.btn_generate.config(bg=ACCENT_BLUE),
        ))

    # -- Output Area ----------------------------------------------------------

    def _build_output_area(self):
        self._output_lbl = tk.Label(
            self,
            text="YOUR PASSWORD",
            font=(FONT_FAMILY, 10, "bold"),
            bg=self.app.theme.get_bg_card(),
            fg=self.app.theme.get_text_main(),
        )
        self._output_lbl.pack(anchor="w")

        self._output_frame = tk.Frame(
            self,
            bg=self.app.theme.get_bg_card(),
            highlightthickness=1,
            highlightbackground=self.app.theme.get_accent_blue(),
        )
        self._output_frame.pack(fill="x", pady=(6, 4))

        self.entry_output = tk.Entry(
            self._output_frame,
            font=("Consolas", 14, "bold"),
            bg=self.app.theme.get_bg_card(),
            fg=ACCENT_BLUE,
            bd=0,
            justify="center",
            takefocus=0,
        )
        self.entry_output.pack(side="left", fill="x", expand=True, ipady=13, padx=12)
        self.entry_output.config(state="readonly")

        self.btn_copy = tk.Button(
            self._output_frame,
            text="COPY",
            bg=self.app.theme.get_bg_card(),
            fg=ACCENT_BLUE,
            font=(FONT_FAMILY, 9, "bold"),
            relief="flat", bd=0,
            cursor="hand2",
            padx=8, takefocus=0,
            command=self.copy_to_clipboard,
            activebackground=self.app.theme.get_bg_card(),
            activeforeground=ACCENT_HOVER,
        )
        self.btn_copy.pack(side="right", padx=(6, 10), pady=6, fill="y")
        self.btn_copy.bind("<Enter>", self._on_copy_hover_in)
        self.btn_copy.bind("<Leave>", self._on_copy_hover_out)

        info_row = tk.Frame(self, bg=self.app.theme.get_bg_card())
        info_row.pack(fill="x", pady=(2, 4))
        self._info_row = info_row

        self.strength_label = tk.Label(
            info_row,
            text="Estimated Entropy: \u2014",
            font=(FONT_FAMILY, 8, "italic"),
            bg=self.app.theme.get_bg_card(),
            fg=self.app.theme.get_text_muted(),
            cursor="question_arrow",
        )
        self.strength_label.pack(side="left")
        Tooltip(
            self.strength_label,
            "Reflects output space only. Master password quality is not measured.",
            self.app.theme,
        )

        self.countdown_label = tk.Label(
            info_row,
            text="",
            font=(FONT_FAMILY, 8, "bold"),
            bg=self.app.theme.get_bg_card(),
            fg=WARNING_COLOR,
        )
        self.countdown_label.pack(side="right")

    def _on_copy_hover_in(self, event=None):
        if self.btn_copy.cget("text") != "\u2713 COPIED":
            self.btn_copy.config(fg=ACCENT_HOVER)

    def _on_copy_hover_out(self, event=None):
        if self.btn_copy.cget("text") != "\u2713 COPIED":
            self.btn_copy.config(fg=ACCENT_BLUE)

    # -- Bottom Bar -----------------------------------------------------------

    def _build_bottom_bar(self):
        self._spacer = tk.Frame(self, bg=self.app.theme.get_bg_card())
        self._spacer.pack(fill="both", expand=True)

        self._bottom = tk.Frame(self, bg=self.app.theme.get_bg_card())
        self._bottom.pack(fill="x", pady=(4, 0))

        self._tip_text = "Portable mode \u2014 password reproducible on any device"
        self._tip_fg = None

        self.bottom_label = tk.Label(
            self._bottom,
            text=self._tip_text,
            font=(FONT_FAMILY, 8),
            bg=self.app.theme.get_bg_card(),
            fg=self.app.theme.get_text_muted(),
        )
        self.bottom_label.pack(side="left", anchor="w")
        self.tip_label = self.bottom_label
        self.status_bar = self.bottom_label

        self.btn_advanced = tk.Button(
            self._bottom,
            text="\u25bc  Advanced Options",
            bg=self.app.theme.get_bg_card(),
            fg=self.app.theme.get_accent_blue(),
            font=(FONT_FAMILY, 8, "bold"),
            relief="flat", bd=0,
            cursor="hand2",
            padx=0, pady=0,
            takefocus=0,
            command=self.advanced.toggle,
            activebackground=self.app.theme.get_bg_card(),
            activeforeground=ACCENT_HOVER,
        )
        self.btn_advanced.pack(side="right", anchor="e")
        self.btn_advanced.bind("<Enter>", lambda e: self.btn_advanced.config(fg=ACCENT_HOVER))
        self.btn_advanced.bind("<Leave>", lambda e: self.btn_advanced.config(
            fg=self.app.theme.get_accent_blue()))
        self.advanced.attach_button(self.btn_advanced)

    # -- Tab / Return bindings ------------------------------------------------

    def _setup_tab_order(self):
        def goto(w):
            w.focus_set()
            return "break"
        self.entry_master.bind("<Tab>",        lambda e: goto(self.entry_service))
        self.entry_service.bind("<Tab>",       lambda e: goto(self.spin_version))
        self.spin_version.bind("<Tab>",        lambda e: goto(self.btn_generate))
        self.btn_generate.bind("<Shift-Tab>",  lambda e: goto(self.spin_version))
        self.spin_version.bind("<Shift-Tab>",  lambda e: goto(self.entry_service))
        self.entry_service.bind("<Shift-Tab>", lambda e: goto(self.entry_master))

    def _setup_return_bindings(self):
        self.entry_master.bind("<Return>",  lambda e: self.generate_logic())
        self.entry_service.bind("<Return>", lambda e: self.generate_logic())
        self.spin_version.bind("<Return>",  lambda e: self.generate_logic())

    # -- Theme ----------------------------------------------------------------

    def apply_theme(self):
        bg       = self.app.theme.get_bg_card()
        txt      = self.app.theme.get_text_main()
        muted    = self.app.theme.get_text_muted()
        border   = self.app.theme.get_border_color()
        accent   = self.app.theme.get_accent_blue()
        success  = self.app.theme.get_success_fg()
        warning  = self.app.theme.get_warning_color()
        spin_bg  = self.app.theme.get_spin_bg()
        shadow   = self.app.theme.get_shadow_color()

        self.configure(bg=bg)
        self._spacer.configure(bg=bg)

        # Header
        self._top_row.configure(bg=bg)
        self._left_group.configure(bg=bg)
        if self._lbl_icon:
            self._lbl_icon.config(bg=bg)
        self._header_title_lbl.config(bg=bg, fg=txt)
        self._hamburger_btn.config(bg=bg)
        self._on_hamburger_leave()
        self._header_sub_lbl.config(bg=bg, fg=muted)

        # Master
        self._master_lbl.config(bg=bg, fg=txt)
        self._master_frame.config(bg=bg, highlightbackground=border)
        self.entry_master.config(bg=bg, insertbackground=txt)
        self.entry_master.config(fg=muted if self.entry_master.get() == self.PLACEHOLDER_MASTER else txt)
        self.btn_toggle.config(bg=bg, activebackground=bg,
                               fg=accent if self.btn_toggle.cget("text") == "HIDE" else muted)

        # Service
        self._lbl_row.configure(bg=bg)
        self._service_lbl.config(bg=bg, fg=txt)
        self._ver_group.configure(bg=bg)
        for w in self._ver_group.winfo_children():
            if isinstance(w, tk.Label):
                w.config(bg=bg, fg=muted)
            elif isinstance(w, tk.Spinbox):
                w.config(bg=spin_bg, fg=txt, highlightbackground=border,
                         buttonbackground=spin_bg)
        self._svc_frame.config(bg=bg, highlightbackground=border)
        self.entry_service.config(bg=bg, insertbackground=txt)
        self.entry_service.config(fg=muted if self._service_var.get() == self.PLACEHOLDER_SERVICE else txt)
        self._preview_label.config(bg=bg, fg=muted)

        # Generate button + shadow
        self._gen_shadow.config(bg=shadow)
        self._gen_inner.config(bg=bg)
        self.btn_generate.config(bg=accent, activebackground=ACCENT_HOVER)

        # Output
        self._output_lbl.config(bg=bg, fg=txt)
        self._output_frame.config(bg=bg, highlightbackground=accent)
        self.entry_output.config(bg=bg, fg=accent)
        self.btn_copy.config(bg=bg, activebackground=bg,
                             fg=success if self.btn_copy.cget("text") == "\u2713 COPIED" else accent)
        self._info_row.configure(bg=bg)
        self.strength_label.config(bg=bg)
        self.countdown_label.config(bg=bg, fg=warning)

        # Bottom
        self._bottom.configure(bg=bg)
        self.bottom_label.config(bg=bg,
                                 fg=self._tip_fg if self._tip_fg else muted)
        self.btn_advanced.config(bg=bg, fg=accent, activebackground=bg)

        # Advanced overlay (if open)
        self.advanced.apply_theme()

    # -- Status helpers -------------------------------------------------------

    def _set_status(self, text, fg=None):
        self.bottom_label.config(text=text or self._tip_text,
                                 fg=fg or WARNING_COLOR)

    def _restore_tip(self):
        self.bottom_label.config(
            text=self._tip_text,
            fg=self._tip_fg if self._tip_fg else self.app.theme.get_text_muted()
        )

    # -- Clipboard --------------------------------------------------------------

    def _set_countdown_text(self, text):
        self.countdown_label.config(text=text)

    def _set_success_status(self, text):
        self._set_status(text, self.app.theme.get_success_fg())

    def _restore_tip_after(self, expected_text):
        if self.bottom_label.cget("text") == expected_text:
            self._restore_tip()

    def _show_copied_button(self):
        self.btn_copy.config(text="\u2713 COPIED", fg=self.app.theme.get_success_fg())

    def _reset_copy_button(self):
        self.btn_copy.config(text="COPY", fg=ACCENT_BLUE)

    def _clear_output_widgets(self):
        self.entry_output.config(state="normal")
        self.entry_output.delete(0, tk.END)
        self.entry_output.config(state="readonly")
        self.strength_label.config(text="Estimated Entropy: \u2014",
                                   fg=self.app.theme.get_text_muted())
        self.countdown_label.config(text="")

    def copy_to_clipboard(self):
        self.clipboard.copy(self.entry_output.get())

    def force_clear(self):
        self.clipboard.force_clear()

    # -- Generate logic -------------------------------------------------------

    def generate_logic(self):
        # Close advanced panel if open
        if self.advanced.is_open and not self.advanced.is_animating:
            self.advanced.close()

        if not HAS_ARGON:
            messagebox.showerror(
                "Missing Library", "Please install argon2-cffi first:\n\npip install argon2-cffi"
            )
            return

        if self._generation.busy:
            return

        flags = (
            self.var_upper.get(), self.var_lower.get(),
            self.var_number.get(), self.var_symbol.get(),
        )
        # Widget values are read here, on the main thread.
        try:
            request = prepare_request(
                self.entry_master.get(),
                self.entry_service.get(),
                flags,
                self.get_version(),
                self.get_length(),
                self.app.device_id,
                self.var_device_bind.get(),
                master_placeholder=self.PLACEHOLDER_MASTER,
                service_placeholder=self.PLACEHOLDER_SERVICE,
            )
        except InputError as exc:
            dialog = messagebox.showerror if exc.error else messagebox.showwarning
            dialog(exc.title, exc.message)
            return

        self.entry_master.delete(0, tk.END)
        self.entry_master.config(fg=self.app.theme.get_text_main(), show="*")
        self.clipboard.cancel_auto_clear()
        self._clear_output_widgets()
        self._generation.start(request)
        self.btn_generate.config(state="disabled", text="GENERATING...")
        self._set_status("Deriving key...", ACCENT_BLUE)
        self._start_poll()

    def _start_poll(self):
        if self._poll_id is None:
            self._poll_id = self.app.root.after(60, self._drain_results)

    def _drain_results(self):
        self._poll_id = None
        try:
            if not self.winfo_exists():
                return
            outcome = self._generation.poll()
            if outcome is not None:
                if outcome.ok:
                    self._on_hash_complete(
                        outcome.password,
                        outcome.service_name,
                        outcome.rotation_version,
                        outcome.charset_size,
                        outcome.warning,
                    )
                else:
                    self._on_hash_error(outcome.error)
        except tk.TclError:
            return  # window destroyed mid-poll
        if self._generation.busy:
            self._poll_id = self.app.root.after(60, self._drain_results)

    def _on_hash_complete(self, password, service_name, version_num, charset_size,
                          warning=None):
        self.entry_output.config(state="normal")
        self.entry_output.delete(0, tk.END)
        self.entry_output.insert(0, password)
        self.entry_output.config(state="readonly", fg=ACCENT_BLUE)
        strength_text, color = self.evaluate_strength(password, charset_size)
        self.strength_label.config(text=strength_text, fg=color)
        self.clipboard.begin_countdown(service_name, version_num)
        if warning:
            self._set_status(warning, WARNING_COLOR)
        self.btn_generate.config(state="normal", text="GENERATE PASSWORD")

    def _on_hash_error(self, error_msg):
        self.btn_generate.config(state="normal", text="GENERATE PASSWORD")
        self._set_status("Error!", WARNING_COLOR)
        messagebox.showerror("Hash Error", f"Argon2 failed:\n{error_msg}")

    def _on_device_bind_toggle(self):
        if self.var_device_bind.get():
            self._tip_text = "Device key stored locally \u2014 locked to this machine"
            self._tip_fg = WARNING_COLOR
        else:
            self._tip_text = "Portable mode \u2014 password reproducible on any device"
            self._tip_fg = None
        self.advanced.sync_device_bind_color()
        self._restore_tip()

    # -- Helpers --------------------------------------------------------------

    def get_length(self):
        try:
            return max(8, min(128, int(self._pw_length.get())))
        except (ValueError, tk.TclError):
            return 16

    def get_version(self):
        try:
            return max(1, min(999, int(self.spin_version.get())))
        except (ValueError, tk.TclError):
            return 1

    def get_charset_size(self):
        return CryptoEngine.charset_size(
            self.var_upper.get(), self.var_lower.get(),
            self.var_number.get(), self.var_symbol.get(),
        )

    def evaluate_strength(self, password, charset_size=None):
        if charset_size is None:
            charset_size = self.get_charset_size()
        entropy = CryptoEngine.entropy(len(password), charset_size)
        if entropy >= 128:
            return (
                f"Est. Entropy: {entropy:.0f} bits (Very Strong)",
                self.app.theme.get_very_strong_color(),
            )
        elif entropy >= 80:
            return (
                f"Est. Entropy: {entropy:.0f} bits (Strong)",
                self.app.theme.get_success_fg(),
            )
        elif entropy >= 50:
            return f"Est. Entropy: {entropy:.0f} bits (Medium)", ACCENT_BLUE
        else:
            return f"Est. Entropy: {entropy:.0f} bits (Weak)", WARNING_COLOR