#!/usr/bin/env python3
"""
PyService - Gerenciador de serviços do Linux
Interface estilo macOS construída com customtkinter + ttk.Treeview virtualizado.

Suporta systemd, OpenRC, runit, SysVinit, s6 e dinit (detecção automática
do init ativo via backends.py).
"""

import customtkinter as ctk
from tkinter import ttk, Menu, messagebox
import threading
import os
from typing import Optional, List, Dict

from backends import (
    Service,
    detect_backend,
    BACKEND_LABELS,
)

try:
    import darkdetect
except ImportError:
    darkdetect = None

# ---------------------------------------------------------------------------
# Constantes de tema (paleta macOS)
# ---------------------------------------------------------------------------

THEMES = {
    "Light": {
        "bg": "#ffffff",
        "bg_alt": "#f5f5f7",
        "header_bg": "#f5f5f7",
        "header_fg": "#6e6e73",
        "fg": "#1d1d1f",
        "muted": "#86868b",
        "accent": "#007aff",
        "select_fg": "#ffffff",
        "border": "#d2d2d7",
        "ok": "#28a745",
        "err": "#ff3b30",
        "warn": "#ff9500",
        "off": "#8e8e93",
    },
    "Dark": {
        "bg": "#1e1e1e",
        "bg_alt": "#262628",
        "header_bg": "#2c2c2e",
        "header_fg": "#98989d",
        "fg": "#f5f5f7",
        "muted": "#98989d",
        "accent": "#0a84ff",
        "select_fg": "#ffffff",
        "border": "#38383a",
        "ok": "#30d158",
        "err": "#ff453a",
        "warn": "#ffd60a",
        "off": "#98989d",
    },
}

STATE_PT = {
    "active": "ativo",
    "inactive": "inativo",
    "failed": "falhou",
    "activating": "ativando",
    "deactivating": "desativando",
    "exited": "finalizado",
    "dead": "parado",
    "running": "executando",
    "waiting": "aguardando",
    "listening": "escutando",
    "mounted": "montado",
    "plugged": "conectado",
}

ENABLED_PT = {
    "enabled": "habilitado",
    "disabled": "desabilitado",
    "static": "estático",
    "masked": "mascarado",
    "indirect": "indireto",
    "generated": "gerado",
    "transient": "transitório",
    "alias": "alias",
    "enabled-runtime": "habilitado (runtime)",
}


# ---------------------------------------------------------------------------
# Camada de dados — o backend (systemd, OpenRC, runit, SysVinit, s6, dinit)
# é selecionado automaticamente em `backends.py`.
# ---------------------------------------------------------------------------


SERVICE_TYPES = ["simple", "exec", "forking", "oneshot", "dbus", "notify", "notify-reload", "idle"]
RESTART_OPTIONS = ["no", "on-success", "on-failure", "on-abnormal", "on-watchdog", "on-abort", "always"]
EXIT_TYPES = ["main", "cgroup"]
STANDARD_OUTPUT_OPTIONS = ["journal", "console", "tty", "syslog", "kmsg", "journal+console", "socket", "null"]
TIMEOUT_FAILURE_MODES = ["terminate", "abort", "kill"]
WANTED_BY_TARGETS = ["multi-user.target", "graphical.target", "default.target", "network-online.target", "basic.target", "shutdown.target"]

def sanitize_service_name(name: str) -> str:
    """Converte nome para formato válido de serviço systemd."""
    import re
    name = name.strip().lower()
    name = re.sub(r'[^a-z0-9@._-]', '-', name)
    name = re.sub(r'-+', '-', name).strip('-')
    if not name.endswith('.service'):
        name += '.service'
    return name


def generate_service_content(data: Dict) -> str:
    """Gera conteúdo do arquivo .service a partir dos dados do formulário."""
    lines = []
    
    # [Unit]
    lines.append("[Unit]")
    if data.get("description"):
        lines.append(f"Description={data['description']}")
    if data.get("documentation"):
        lines.append(f"Documentation={data['documentation']}")
    if data.get("after"):
        lines.append(f"After={data['after']}")
    if data.get("before"):
        lines.append(f"Before={data['before']}")
    if data.get("wants"):
        lines.append(f"Wants={data['wants']}")
    if data.get("requires"):
        lines.append(f"Requires={data['requires']}")
    if data.get("condition_path_exists"):
        lines.append(f"ConditionPathExists={data['condition_path_exists']}")
    if data.get("condition_path_is_directory"):
        lines.append(f"ConditionPathIsDirectory={data['condition_path_is_directory']}")
    if data.get("condition_file_not_empty"):
        lines.append(f"ConditionFileNotEmpty={data['condition_file_not_empty']}")
    if data.get("assert_path_exists"):
        lines.append(f"AssertPathExists={data['assert_path_exists']}")
    if data.get("default_dependencies") is not None:
        lines.append(f"DefaultDependencies={'yes' if data['default_dependencies'] else 'no'}")
    lines.append("")
    
    # [Service]
    lines.append("[Service]")
    if data.get("type"):
        lines.append(f"Type={data['type']}")
    if data.get("exit_type"):
        lines.append(f"ExitType={data['exit_type']}")
    if data.get("remain_after_exit"):
        lines.append("RemainAfterExit=yes")
    if data.get("guess_main_pid") is not None:
        lines.append(f"GuessMainPID={'yes' if data['guess_main_pid'] else 'no'}")
    if data.get("pid_file"):
        lines.append(f"PIDFile={data['pid_file']}")
    if data.get("bus_name"):
        lines.append(f"BusName={data['bus_name']}")
    if data.get("exec_start"):
        lines.append(f"ExecStart={data['exec_start']}")
    if data.get("exec_start_pre"):
        for cmd in data['exec_start_pre']:
            if cmd.strip():
                lines.append(f"ExecStartPre={cmd.strip()}")
    if data.get("exec_start_post"):
        for cmd in data['exec_start_post']:
            if cmd.strip():
                lines.append(f"ExecStartPost={cmd.strip()}")
    if data.get("exec_condition"):
        for cmd in data['exec_condition']:
            if cmd.strip():
                lines.append(f"ExecCondition={cmd.strip()}")
    if data.get("exec_reload"):
        for cmd in data['exec_reload']:
            if cmd.strip():
                lines.append(f"ExecReload={cmd.strip()}")
    if data.get("exec_reload_post"):
        for cmd in data['exec_reload_post']:
            if cmd.strip():
                lines.append(f"ExecReloadPost={cmd.strip()}")
    if data.get("exec_stop"):
        for cmd in data['exec_stop']:
            if cmd.strip():
                lines.append(f"ExecStop={cmd.strip()}")
    if data.get("exec_stop_post"):
        for cmd in data['exec_stop_post']:
            if cmd.strip():
                lines.append(f"ExecStopPost={cmd.strip()}")
    if data.get("restart"):
        lines.append(f"Restart={data['restart']}")
    if data.get("restart_sec"):
        lines.append(f"RestartSec={data['restart_sec']}")
    if data.get("restart_steps"):
        lines.append(f"RestartSteps={data['restart_steps']}")
    if data.get("restart_max_delay_sec"):
        lines.append(f"RestartMaxDelaySec={data['restart_max_delay_sec']}")
    if data.get("restart_randomized_delay_sec"):
        lines.append(f"RestartRandomizedDelaySec={data['restart_randomized_delay_sec']}")
    if data.get("timeout_start_sec"):
        lines.append(f"TimeoutStartSec={data['timeout_start_sec']}")
    if data.get("timeout_stop_sec"):
        lines.append(f"TimeoutStopSec={data['timeout_stop_sec']}")
    if data.get("timeout_abort_sec"):
        lines.append(f"TimeoutAbortSec={data['timeout_abort_sec']}")
    if data.get("timeout_start_failure_mode"):
        lines.append(f"TimeoutStartFailureMode={data['timeout_start_failure_mode']}")
    if data.get("timeout_stop_failure_mode"):
        lines.append(f"TimeoutStopFailureMode={data['timeout_stop_failure_mode']}")
    if data.get("runtime_max_sec"):
        lines.append(f"RuntimeMaxSec={data['runtime_max_sec']}")
    if data.get("runtime_randomized_extra_sec"):
        lines.append(f"RuntimeRandomizedExtraSec={data['runtime_randomized_extra_sec']}")
    if data.get("watchdog_sec"):
        lines.append(f"WatchdogSec={data['watchdog_sec']}")
    if data.get("user"):
        lines.append(f"User={data['user']}")
    if data.get("group"):
        lines.append(f"Group={data['group']}")
    if data.get("working_directory"):
        lines.append(f"WorkingDirectory={data['working_directory']}")
    if data.get("environment"):
        for env in data['environment']:
            if env.strip():
                lines.append(f"Environment={env.strip()}")
    if data.get("environment_file"):
        lines.append(f"EnvironmentFile={data['environment_file']}")
    if data.get("nice"):
        lines.append(f"Nice={data['nice']}")
    if data.get("standard_output"):
        lines.append(f"StandardOutput={data['standard_output']}")
    if data.get("standard_error"):
        lines.append(f"StandardError={data['standard_error']}")
    if data.get("oom_score_adjust"):
        lines.append(f"OOMScoreAdjust={data['oom_score_adjust']}")
    lines.append("")
    
    # [Install]
    lines.append("[Install]")
    if data.get("wanted_by"):
        lines.append(f"WantedBy={data['wanted_by']}")
    if data.get("required_by"):
        lines.append(f"RequiredBy={data['required_by']}")
    if data.get("also"):
        lines.append(f"Also={data['also']}")
    if data.get("alias"):
        lines.append(f"Alias={data['alias']}")
    
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# As operações de sistema (listar, iniciar, parar, habilitar, detalhes,
# criar serviço) são delegadas ao backend ativo:
#   self.backend.list_services() / enabled_map() / action() / status()
#   self.backend.write_unit() / daemon_reload() / enable_and_start()
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Estilo macOS para o Treeview
# ---------------------------------------------------------------------------

def apply_tree_style(theme: dict) -> None:
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass

    style.configure(
        "Treeview",
        background=theme["bg"],
        fieldbackground=theme["bg"],
        foreground=theme["fg"],
        rowheight=26,
        borderwidth=0,
        font=("sans-serif", 10),
    )
    style.configure(
        "Treeview.Heading",
        background=theme["header_bg"],
        foreground=theme["header_fg"],
        relief="flat",
        borderwidth=0,
        font=("sans-serif", 10, "bold"),
        padding=(8, 6),
    )
    style.map(
        "Treeview",
        background=[("selected", theme["accent"])],
        foreground=[("selected", theme["select_fg"])],
    )
    style.map("Treeview.Heading", background=[("active", theme["header_bg"])])
    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])


# ---------------------------------------------------------------------------
# Aplicação
# ---------------------------------------------------------------------------

class PyServiceApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PyService")
        self.geometry("940x620")
        self.minsize(760, 480)

        # Ícone sempre visível na janela (inclusive em binário Nuitka)
        try:
            from icon import load_window_icon
            img = load_window_icon()
            if img is not None:
                self.iconphoto(True, img)
                self._app_icon = img  # mantém referência p/ não ser coletado
        except Exception:
            pass

        ctk.set_appearance_mode("system")

        # Backend de gerenciamento de serviços (systemd, OpenRC, runit,
        # SysVinit, s6, dinit) — detectado automaticamente.
        self.backend = detect_backend()

        self.services: list = []
        self.visible: list = []
        self.selected_name: Optional[str] = None
        self.loading = False
        self.enabled_ready = False
        self._poll_id = None
        self._current_mode = self._system_mode()

        self._build_ui()
        self._apply_theme()
        self._watch_theme()
        self.after(50, self.reload)

    # ----- construção da UI -----

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_toolbar()
        self._build_table()
        self._build_actionbar()
        self._build_statusbar()
        self._build_context_menu()

    def _build_toolbar(self):
        bar = ctk.CTkFrame(self, height=48, corner_radius=0,
                           fg_color=("gray97", "gray14"))
        bar.grid(row=0, column=0, sticky="ew")
        bar.grid_columnconfigure(0, weight=1)
        bar.grid_propagate(False)

        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.apply_filters())
        search = ctk.CTkEntry(
            bar,
            textvariable=self.search_var,
            placeholder_text="Buscar serviço…",
            height=30,
            width=260,
            corner_radius=8,
            border_width=1,
        )
        search.grid(row=0, column=0, padx=(12, 8), pady=9, sticky="w")

        self.filter_seg = ctk.CTkSegmentedButton(
            bar,
            values=["Todos", "Ativos", "Inativos", "Falhas"],
            command=lambda *_: self.apply_filters(),
            height=30,
        )
        self.filter_seg.set("Todos")
        self.filter_seg.grid(row=0, column=1, padx=8, pady=9)

        self.refresh_btn = ctk.CTkButton(
            bar, text="↻  Atualizar", width=110, height=30, corner_radius=8,
            command=self.reload,
        )
        self.refresh_btn.grid(row=0, column=2, padx=8, pady=9)

        # Botão Criar Serviço (apenas systemd)
        self.create_btn = ctk.CTkButton(
            bar, text="+  Criar Serviço", width=140, height=30, corner_radius=8,
            fg_color=("#3a7ebf", "#1f538d"), hover_color=("#30699d", "#1a4d7a"),
            command=self.open_service_creator,
        )
        self.create_btn.grid(row=0, column=3, padx=(8, 12), pady=9)
        if not self.backend.supports_creator():
            self.create_btn.configure(state="disabled")

        # Rótulo do init system ativo
        self.init_label = ctk.CTkLabel(
            bar,
            text=f"⚙  {BACKEND_LABELS.get(self.backend.name, self.backend.label)}",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("#3a7ebf", "#0a84ff"),
        )
        self.init_label.grid(row=0, column=4, padx=(0, 12), pady=9)

    def _build_table(self):
        container = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        container.grid(row=1, column=0, sticky="nsew")
        container.grid_columnconfigure(0, weight=1)
        container.grid_rowconfigure(0, weight=1)

        cols = ("status", "enabled", "name", "description")
        self.tree = ttk.Treeview(
            container, columns=cols, show="headings", selectmode="browse",
        )
        self.tree.heading("status", text="Estado",
                          command=lambda: self.sort_by("status"))
        self.tree.heading("enabled", text="Inicialização",
                          command=lambda: self.sort_by("enabled"))
        self.tree.heading("name", text="Serviço",
                          command=lambda: self.sort_by("name"))
        self.tree.heading("description", text="Descrição",
                          command=lambda: self.sort_by("description"))

        self.tree.column("status", width=130, minwidth=100, stretch=False)
        self.tree.column("enabled", width=130, minwidth=100, stretch=False)
        self.tree.column("name", width=280, minwidth=160, stretch=False)
        self.tree.column("description", width=380, minwidth=200, stretch=True)

        vsb = ttk.Scrollbar(container, orient="vertical",
                            command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<Button-3>", self._on_right_click)
        self.tree.bind("<Return>", lambda e: self.show_details())
        self.tree.bind("<space>", lambda e: self.toggle_start_stop())

        self.sort_key = "name"
        self.sort_reverse = False

    def _build_actionbar(self):
        self.actionbar = ctk.CTkFrame(self, height=46, corner_radius=0,
                                      fg_color=("gray97", "gray14"))
        self.actionbar.grid(row=2, column=0, sticky="ew")
        self.actionbar.grid_columnconfigure(0, weight=1)
        self.actionbar.grid_propagate(False)

        self.sel_label = ctk.CTkLabel(
            self.actionbar, text="Nenhum serviço selecionado",
            font=ctk.CTkFont(size=12), text_color=("gray45", "gray60"),
        )
        self.sel_label.grid(row=0, column=0, padx=14, pady=8, sticky="w")

        self.btn_start = self._action_btn("Iniciar", "#28a745",
                                          lambda: self._act("start"))
        self.btn_stop = self._action_btn("Parar", "#ff3b30",
                                         lambda: self._act("stop"))
        self.btn_restart = self._action_btn("Reiniciar", "#0a84ff",
                                            lambda: self._act("restart"))
        self.btn_enable = self._action_btn("Habilitar", None,
                                           lambda: self._act("enable"))
        self.btn_disable = self._action_btn("Desabilitar", None,
                                            lambda: self._act("disable"))
        self.btn_details = self._action_btn("Detalhes", None,
                                            self.show_details)

        col = 1
        for b in (self.btn_details, self.btn_disable, self.btn_enable,
                  self.btn_restart, self.btn_stop, self.btn_start):
            b.grid(row=0, column=col, padx=4, pady=7)
            col += 1

        self._update_action_state()

    def _action_btn(self, text, color, cmd):
        kwargs = {}
        if color:
            kwargs.update(fg_color=("gray80", "gray28"),
                          hover_color=("gray80", "gray28"),
                          text_color=("gray60", "gray50"))
        return ctk.CTkButton(
            self.actionbar, text=text, width=92, height=30,
            corner_radius=8, command=cmd, **kwargs,
        )

    def _build_statusbar(self):
        bar = ctk.CTkFrame(self, height=24, corner_radius=0,
                           fg_color=("gray94", "gray17"))
        bar.grid(row=3, column=0, sticky="ew")
        bar.grid_propagate(False)
        bar.grid_columnconfigure(0, weight=1)

        self.status_var = ctk.StringVar(value="Pronto")
        self.count_var = ctk.StringVar(value="")

        ctk.CTkLabel(bar, textvariable=self.status_var,
                     font=ctk.CTkFont(size=11),
                     text_color=("gray45", "gray60")).grid(
            row=0, column=0, padx=12, sticky="w")
        ctk.CTkLabel(bar, textvariable=self.count_var,
                     font=ctk.CTkFont(size=11),
                     text_color=("gray45", "gray60")).grid(
            row=0, column=1, padx=12, sticky="e")

    def _build_context_menu(self):
        self.menu = Menu(self, tearoff=0)
        self.menu.add_command(label="Iniciar",
                              command=lambda: self._act("start"))
        self.menu.add_command(label="Parar",
                              command=lambda: self._act("stop"))
        self.menu.add_command(label="Reiniciar",
                              command=lambda: self._act("restart"))
        self.menu.add_separator()
        self.menu.add_command(label="Habilitar no boot",
                              command=lambda: self._act("enable"))
        self.menu.add_command(label="Desabilitar do boot",
                              command=lambda: self._act("disable"))
        self.menu.add_separator()
        self.menu.add_command(label="Detalhes…", command=self.show_details)

    # ----- tema -----

    def _system_mode(self) -> str:
        if darkdetect:
            try:
                return darkdetect.theme() or "Light"
            except Exception:
                pass
        return ctk.get_appearance_mode()

    def _watch_theme(self):
        mode = self._system_mode()
        if mode != self._current_mode:
            self._current_mode = mode
            self._apply_theme()
        self._poll_id = self.after(1200, self._watch_theme)

    def _apply_theme(self):
        theme = THEMES.get(self._current_mode, THEMES["Light"])
        apply_tree_style(theme)

        self.tree.tag_configure("odd", background=theme["bg_alt"])
        self.tree.tag_configure("even", background=theme["bg"])
        self.tree.tag_configure("st_active", foreground=theme["ok"])
        self.tree.tag_configure("st_failed", foreground=theme["err"])
        self.tree.tag_configure("st_inactive", foreground=theme["off"])
        self.tree.tag_configure("st_transition", foreground=theme["warn"])

    # ----- dados -----

    def open_service_creator(self):
        if not self.backend.supports_creator():
            self._error_dialog(
                "Recurso indisponível",
                "A criação de serviços está disponível apenas quando o "
                f"init ativo é o systemd (atual: {self.backend.label}).")
            return
        ServiceCreatorWindow(self, on_created=self._on_service_created)

    def _on_service_created(self, service_name: str):
        self.status_var.set(f"Serviço {service_name} criado com sucesso")
        self.reload()

    def reload(self):
        if self.loading:
            return
        self.loading = True
        self.enabled_ready = False
        self.refresh_btn.configure(state="disabled")
        self.status_var.set("Carregando serviços…")

        def worker():
            # Fase 1: lista instantânea (~15ms no systemd)
            services = self.backend.list_services()
            self.after(0, lambda: self._on_loaded(services))
            # Fase 2: estados de inicialização em segundo plano (~2s)
            enabled = self.backend.enabled_map()
            self.after(0, lambda: self._on_enabled_loaded(enabled))

        threading.Thread(target=worker, daemon=True).start()

    def _on_loaded(self, services: list):
        self.services = services
        self.loading = False
        self.refresh_btn.configure(state="normal")
        self.status_var.set("Pronto")
        self.apply_filters(keep_selection=True)

    def _on_enabled_loaded(self, enabled: dict):
        self.enabled_ready = True
        for s in self.services:
            s.enabled = enabled.get(s.name, "")
        self.apply_filters(keep_selection=True)
        self._update_action_state(self._selected_service())

    def sort_by(self, key: str):
        if self.sort_key == key:
            self.sort_reverse = not self.sort_reverse
        else:
            self.sort_key, self.sort_reverse = key, False
        self.apply_filters(keep_selection=True)

    def apply_filters(self, keep_selection: bool = False):
        query = self.search_var.get().strip().lower()
        seg = self.filter_seg.get()

        state_rank = {"failed": 0, "active": 1, "activating": 2,
                      "deactivating": 2, "inactive": 3}

        def match(s: Service) -> bool:
            if query and query not in s.name.lower() \
                    and query not in s.description.lower():
                return False
            if seg == "Ativos":
                return s.state == "active"
            if seg == "Inativos":
                return s.state == "inactive"
            if seg == "Falhas":
                return s.state == "failed"
            return True

        self.visible = [s for s in self.services if match(s)]

        keys = {
            "name": lambda s: s.name.lower(),
            "status": lambda s: (state_rank.get(s.state, 4), s.name.lower()),
            "enabled": lambda s: (s.enabled or "zzz", s.name.lower()),
            "description": lambda s: (s.description.lower(), s.name.lower()),
        }
        self.visible.sort(key=keys[self.sort_key], reverse=self.sort_reverse)

        self._render(keep_selection)
        self._update_counts()

    def _render(self, keep_selection: bool):
        prev = self.selected_name if keep_selection else None
        self.tree.delete(*self.tree.get_children())

        for i, s in enumerate(self.visible):
            row_tag = "even" if i % 2 == 0 else "odd"
            st_tag = self._state_tag(s.state)
            dot = {"st_active": "●", "st_failed": "●",
                   "st_transition": "●"}.get(st_tag, "○")
            state_txt = f"{dot} {STATE_PT.get(s.state, s.state)}"
            sub = STATE_PT.get(s.sub, s.sub)
            if s.state == "active" and s.sub not in ("running", "exited"):
                state_txt += f" ({sub})"

            if s.enabled:
                enabled_txt = ENABLED_PT.get(s.enabled, s.enabled)
            else:
                enabled_txt = "…" if not self.enabled_ready else "—"

            self.tree.insert(
                "", "end", iid=s.name,
                values=(state_txt, enabled_txt, s.name, s.description),
                tags=(row_tag, st_tag) if row_tag != "even" else (st_tag,),
            )

        if prev and self.tree.exists(prev):
            self.tree.selection_set(prev)
            self.tree.see(prev)

    @staticmethod
    def _state_tag(state: str) -> str:
        if state == "active":
            return "st_active"
        if state == "failed":
            return "st_failed"
        if state in ("activating", "deactivating"):
            return "st_transition"
        return "st_inactive"

    def _update_counts(self):
        total = len(self.services)
        shown = len(self.visible)
        act = sum(1 for s in self.services if s.state == "active")
        fail = sum(1 for s in self.services if s.state == "failed")
        if shown == total:
            self.count_var.set(f"{total} serviços · {act} ativos · "
                               f"{fail} falhas")
        else:
            self.count_var.set(f"{shown} de {total} · {act} ativos · "
                               f"{fail} falhas")

    # ----- seleção -----

    def _selected_service(self) -> Optional[Service]:
        sel = self.tree.selection()
        if not sel:
            return None
        name = sel[0]
        for s in self.services:
            if s.name == name:
                return s
        return None

    def _on_select(self, _event=None):
        sel = self.tree.selection()
        self.selected_name = sel[0] if sel else None
        svc = self._selected_service()
        if svc:
            state = STATE_PT.get(svc.state, svc.state)
            self.sel_label.configure(text=f"{svc.name} — {state}")
        else:
            self.sel_label.configure(text="Nenhum serviço selecionado")
        self._update_action_state(svc)

    def _update_action_state(self, svc: Optional[Service] = None):
        colored = {
            self.btn_start: (svc is not None and svc.state != "active",
                             "#28a745"),
            self.btn_stop: (svc is not None and svc.state == "active",
                            "#ff3b30"),
            self.btn_restart: (svc is not None and svc.state == "active",
                               "#0a84ff"),
        }
        for btn, (enabled, color) in colored.items():
            if enabled:
                btn.configure(state="normal", fg_color=color,
                              hover_color=color, text_color="white")
            else:
                btn.configure(state="disabled",
                              fg_color=("gray80", "gray28"),
                              hover_color=("gray80", "gray28"),
                              text_color=("gray60", "gray50"))

        neutral = {
            self.btn_enable: (svc is not None and self.enabled_ready
                              and self.backend.supports_enable_disable()
                              and svc.enabled in ("disabled", "")),
            self.btn_disable: (svc is not None and self.enabled_ready
                               and self.backend.supports_enable_disable()
                               and svc.enabled == "enabled"),
            self.btn_details: svc is not None,
        }
        for btn, enabled in neutral.items():
            if enabled:
                btn.configure(state="normal",
                              fg_color=("#3a7ebf", "#1f538d"),
                              text_color=("gray98", "#DCE4EE"))
            else:
                btn.configure(state="disabled",
                              fg_color=("gray80", "gray28"),
                              text_color=("gray60", "gray50"))

    def _on_double_click(self, _event):
        self.show_details()

    def _on_right_click(self, event):
        iid = self.tree.identify_row(event.y)
        if iid:
            self.tree.selection_set(iid)
            self.menu.tk_popup(event.x_root, event.y_root)

    # ----- ações -----

    def _act(self, action: str):
        svc = self._selected_service()
        if not svc:
            return
        labels = {"start": "Iniciando", "stop": "Parando",
                  "restart": "Reiniciando", "enable": "Habilitando",
                  "disable": "Desabilitando"}
        self.status_var.set(f"{labels[action]} {svc.name}…")
        self.refresh_btn.configure(state="disabled")

        def worker():
            ok, msg = self.backend.action(svc.name, action)
            self.after(0, lambda: self._after_action(action, svc.name, ok, msg))

        threading.Thread(target=worker, daemon=True).start()

    def _after_action(self, action: str, name: str, ok: bool, msg: str):
        self.refresh_btn.configure(state="normal")
        if ok:
            self.status_var.set(f"Concluído: {action} {name}")
            self.reload()
        else:
            self.status_var.set(f"Falha ao executar {action}")
            self._error_dialog(f"Falha em '{action}'", msg)

    def toggle_start_stop(self):
        svc = self._selected_service()
        if not svc:
            return
        self._act("stop" if svc.state == "active" else "start")

    # ----- diálogos -----

    def show_details(self):
        svc = self._selected_service()
        if not svc:
            return

        dlg = ctk.CTkToplevel(self)
        dlg.title(svc.name)
        dlg.geometry("680x480")
        dlg.minsize(520, 360)
        dlg.transient(self)
        dlg.grid_columnconfigure(0, weight=1)
        dlg.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            dlg, text=svc.name,
            font=ctk.CTkFont(size=15, weight="bold"),
        ).grid(row=0, column=0, padx=16, pady=(14, 6), sticky="w")

        box = ctk.CTkTextbox(dlg, font=ctk.CTkFont(family="monospace",
                                                   size=11),
                             corner_radius=8, wrap="none")
        box.grid(row=1, column=0, padx=12, pady=(0, 8), sticky="nsew")
        box.insert("1.0", "Carregando…")
        box.configure(state="disabled")

        btns = ctk.CTkFrame(dlg, fg_color="transparent")
        btns.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="e")

        def copy():
            self.clipboard_clear()
            self.clipboard_append(box.get("1.0", "end-1c"))

        ctk.CTkButton(btns, text="Copiar", width=90, height=30,
                      corner_radius=8, command=copy).pack(side="left", padx=4)
        ctk.CTkButton(btns, text="Fechar", width=90, height=30,
                      corner_radius=8, command=dlg.destroy).pack(
            side="left", padx=4)

        def worker():
            txt = self.backend.status(svc.name)
            def fill():
                box.configure(state="normal")
                box.delete("1.0", "end")
                box.insert("1.0", txt)
                box.configure(state="disabled")
            dlg.after(0, fill)

        threading.Thread(target=worker, daemon=True).start()
        dlg.after(100, dlg.focus)

    def _error_dialog(self, title: str, message: str):
        dlg = ctk.CTkToplevel(self)
        dlg.title(title)
        dlg.geometry("440x190")
        dlg.resizable(False, False)
        dlg.transient(self)
        dlg.grab_set()
        dlg.grid_columnconfigure(0, weight=1)
        dlg.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(dlg, text=title,
                     font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, padx=20, pady=(18, 4), sticky="w")
        ctk.CTkLabel(dlg, text=message or "Erro desconhecido.",
                     wraplength=400, justify="left",
                     text_color=("gray35", "gray65")).grid(
            row=1, column=0, padx=20, pady=4, sticky="nsew")
        ctk.CTkButton(dlg, text="OK", width=90, height=30, corner_radius=8,
                      command=dlg.destroy).grid(
            row=2, column=0, padx=20, pady=16, sticky="e")
        dlg.after(100, dlg.focus)


# ---------------------------------------------------------------------------
# Janela do Criador de Serviços
# ---------------------------------------------------------------------------

class ServiceCreatorWindow(ctk.CTkToplevel):
    """Formulário completo para criação de arquivos .service do systemd."""

    TABS = {
        "geral": "📋  Geral",
        "execucao": "▶  Execução",
        "reinicio": "⟳  Reinício",
        "ambiente": "⛁  Ambiente & IO",
        "dependencias": "⛓  Dependências",
        "instalacao": "★  Instalação",
    }

    def __init__(self, master, on_created=None):
        super().__init__(master)
        self.title("Criar Novo Serviço")
        self.geometry("780x720")
        self.minsize(640, 560)
        self.transient(master)
        self.on_created = on_created
        self._entries: Dict[str, ctk.CTkEntry] = {}
        self._checkboxes: Dict[str, ctk.CTkCheckBox] = {}
        self._optionmenus: Dict[str, ctk.CTkOptionMenu] = {}
        self._textboxes: Dict[str, ctk.CTkTextbox] = {}
        self._creating = False

        self._build_ui()
        self.after(100, self.focus)

    # ---------- construção ----------

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.tabview = ctk.CTkTabview(
            self, corner_radius=10,
            segmented_button_fg_color=("gray92", "gray18"),
            segmented_button_selected_color=("#3a7ebf", "#1f538d"),
            segmented_button_selected_hover_color=("#30699d", "#1a4d7a"),
            segmented_button_unselected_color=("gray86", "gray24"),
            segmented_button_unselected_hover_color=("gray80", "gray30"),
        )
        self.tabview.grid(row=1, column=0, padx=14, pady=(0, 8), sticky="nsew")

        for key, label in self.TABS.items():
            self.tabview.add(label)

        self._build_tab_geral()
        self._build_tab_execucao()
        self._build_tab_reinicio()
        self._build_tab_ambiente()
        self._build_tab_dependencias()
        self._build_tab_instalacao()

        # Botões inferiores
        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.grid(row=2, column=0, padx=14, pady=(0, 12), sticky="e")

        ctk.CTkButton(btns, text="Cancelar", width=100, height=32,
                      corner_radius=8, fg_color=("gray80", "gray28"),
                      hover_color=("gray70", "gray38"),
                      text_color=("gray20", "gray85"),
                      command=self.destroy).pack(side="left", padx=4)

        ctk.CTkButton(btns, text="Pré-visualizar", width=120, height=32,
                      corner_radius=8, fg_color=("gray80", "gray28"),
                      hover_color=("gray70", "gray38"),
                      text_color=("gray20", "gray85"),
                      command=self.show_preview).pack(side="left", padx=4)

        self.create_btn = ctk.CTkButton(
            btns, text="✓  Criar Serviço", width=140, height=32,
            corner_radius=8, fg_color=("#28a745", "#1f7a34"),
            hover_color=("#1e7e34", "#155a26"),
            command=self.do_create)
        self.create_btn.pack(side="left", padx=4)

    def _tab(self, key: str) -> ctk.CTkScrollableFrame:
        frame = ctk.CTkScrollableFrame(
            self.tabview.tab(self.TABS[key]), fg_color="transparent",
            scrollbar_button_color=("gray70", "gray40"),
            scrollbar_button_hover_color=("gray60", "gray50"),
        )
        frame.pack(fill="both", expand=True, padx=4, pady=4)
        frame.grid_columnconfigure(0, weight=1)
        return frame

    def _field(self, parent, row, label, key, placeholder="", hint=""):
        lf = ctk.CTkFrame(parent, fg_color="transparent")
        lf.grid(row=row, column=0, sticky="ew", pady=3)
        lf.grid_columnconfigure(1, weight=1)

        lbl = ctk.CTkLabel(lf, text=label, width=200, anchor="w",
                           font=ctk.CTkFont(size=12))
        lbl.grid(row=0, column=0, padx=(0, 10), sticky="w")

        ent = ctk.CTkEntry(lf, placeholder_text=placeholder, height=30,
                           corner_radius=8, border_width=1)
        ent.grid(row=0, column=1, sticky="ew")
        self._entries[key] = ent

        if hint:
            ctk.CTkLabel(lf, text=hint, text_color=("gray50", "gray60"),
                         font=ctk.CTkFont(size=10)).grid(
                row=1, column=1, sticky="w", pady=(2, 0))
        return ent

    def _check(self, parent, row, label, key, default=False):
        cb = ctk.CTkCheckBox(parent, text=label, checkbox_height=18,
                             checkbox_width=18, corner_radius=4,
                             font=ctk.CTkFont(size=12))
        cb.grid(row=row, column=0, sticky="w", pady=3)
        if default:
            cb.select()
        self._checkboxes[key] = cb
        return cb

    def _opt(self, parent, row, label, key, values, width=200):
        lf = ctk.CTkFrame(parent, fg_color="transparent")
        lf.grid(row=row, column=0, sticky="ew", pady=3)
        lf.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(lf, text=label, width=200, anchor="w",
                     font=ctk.CTkFont(size=12)).grid(
            row=0, column=0, padx=(0, 10), sticky="w")

        om = ctk.CTkOptionMenu(lf, values=values, width=width, height=30,
                               corner_radius=8)
        om.set(values[0])
        om.grid(row=0, column=1, sticky="w")
        self._optionmenus[key] = om
        return om

    def _text(self, parent, row, label, key, placeholder=""):
        lf = ctk.CTkFrame(parent, fg_color="transparent")
        lf.grid(row=row, column=0, sticky="ew", pady=3)
        lf.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(lf, text=label, anchor="w",
                     font=ctk.CTkFont(size=12)).grid(
            row=0, column=0, sticky="w", pady=(0, 2))

        tb = ctk.CTkTextbox(lf, height=60, corner_radius=8, wrap="none",
                            font=ctk.CTkFont(family="monospace", size=11))
        tb.grid(row=1, column=0, sticky="ew")
        tb.insert("1.0", placeholder)
        self._textboxes[key] = tb
        return tb

    def _section(self, parent, row, title):
        ctk.CTkLabel(parent, text=title,
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=("#3a7ebf", "#0a84ff")).grid(
            row=row, column=0, sticky="w", pady=(14, 4))

    # ---------- abas ----------

    def _build_tab_geral(self):
        t = self._tab("geral")
        r = 0
        self._field(t, r, "Nome do serviço", "name",
                    "meu-app ou meu-app.service", "Obrigatório. Ex: meu-app")
        r += 1
        self._field(t, r, "Descrição", "description",
                    "Descrição legível do que o serviço faz")
        r += 1
        self._field(t, r, "Documentação (URI)", "documentation",
                    "https://example.com/docs")
        r += 1
        self._opt(t, r, "Tipo (Type=)", "type", SERVICE_TYPES)
        r += 1
        self._check(t, r, "RemainAfterExit (permanece ativo após sair)",
                    "remain_after_exit")
        r += 1
        self._field(t, r, "Usuário (User=)", "user", "root")
        r += 1
        self._field(t, r, "Grupo (Group=)", "group", "root")
        r += 1
        self._field(t, r, "Diretório de trabalho", "working_directory",
                    "/opt/meu-app")
        r += 1
        self._field(t, r, "Nice (-20..19)", "nice", "0",
                    "Prioridade do processo (negativo = mais prioridade)")
        r += 1
        self._field(t, r, "OOMScoreAdjust", "oom_score_adjust", "",
                    "-1000 a 1000 (evitar kill em falta de memória)")

    def _build_tab_execucao(self):
        t = self._tab("execucao")
        r = 0
        self._section(t, r, "Comando principal")
        r += 1
        self._field(t, r, "ExecStart *", "exec_start",
                    "/usr/bin/python3 /opt/meu-app/main.py",
                    "Comando que inicia o serviço (obrigatório)")
        r += 1
        self._text(t, r, "ExecStartPre (um por linha)", "exec_start_pre",
                   "/sbin/modprobe meu-modulo\n/bin/mkdir -p /run/meu-app")
        r += 1
        self._text(t, r, "ExecStartPost (um por linha)", "exec_start_post",
                   "/bin/echo 'iniciado' > /var/log/meu-app.log")
        r += 1
        self._text(t, r, "ExecCondition (um por linha)", "exec_condition",
                   "/usr/bin/test -f /etc/meu-app.conf")
        r += 1
        self._section(t, r, "Reload / Stop")
        r += 1
        self._text(t, r, "ExecReload (um por linha)", "exec_reload",
                   "/bin/kill -HUP $MAINPID")
        r += 1
        self._text(t, r, "ExecReloadPost (um por linha)", "exec_reload_post",
                   "")
        r += 1
        self._text(t, r, "ExecStop (um por linha)", "exec_stop",
                   "/bin/kill -TERM $MAINPID")
        r += 1
        self._text(t, r, "ExecStopPost (um por linha)", "exec_stop_post",
                   "/bin/rm -f /run/meu-app.pid")
        r += 1
        self._section(t, r, "Identificação do processo")
        r += 1
        self._field(t, r, "PIDFile", "pid_file", "/run/meu-app.pid",
                    "Necessário para Type=forking")
        r += 1
        self._field(t, r, "BusName (D-Bus)", "bus_name",
                    "org.freedesktop.MeuApp")
        r += 1
        self._check(t, r, "GuessMainPID (tentar adivinhar PID principal)",
                    "guess_main_pid", default=True)

    def _build_tab_reinicio(self):
        t = self._tab("reinicio")
        r = 0
        self._section(t, r, "Política de reinício")
        r += 1
        self._opt(t, r, "Restart=", "restart", RESTART_OPTIONS)
        r += 1
        self._field(t, r, "RestartSec", "restart_sec", "",
                    "Tempo entre tentativas (ex: 5s, 1min)")
        r += 1
        self._field(t, r, "RestartSteps", "restart_steps", "",
                    "Passos de backoff exponencial (ex: 4)")
        r += 1
        self._field(t, r, "RestartMaxDelaySec", "restart_max_delay_sec", "",
                    "Delay máximo no backoff")
        r += 1
        self._field(t, r, "RestartRandomizedDelaySec",
                    "restart_randomized_delay_sec", "",
                    "Delay aleatório adicional")
        r += 1
        self._section(t, r, "Timeouts")
        r += 1
        self._field(t, r, "TimeoutStartSec", "timeout_start_sec", "",
                    "Tempo máximo para iniciar (padrão: 90s)")
        r += 1
        self._field(t, r, "TimeoutStopSec", "timeout_stop_sec", "",
                    "Tempo máximo para parar (padrão: 90s)")
        r += 1
        self._field(t, r, "TimeoutAbortSec", "timeout_abort_sec", "",
                    "Tempo de espera no abort (watchdog)")
        r += 1
        self._opt(t, r, "TimeoutStartFailureMode", "timeout_start_failure_mode",
                  TIMEOUT_FAILURE_MODES)
        r += 1
        self._opt(t, r, "TimeoutStopFailureMode", "timeout_stop_failure_mode",
                  TIMEOUT_FAILURE_MODES)
        r += 1
        self._section(t, r, "Runtime")
        r += 1
        self._field(t, r, "RuntimeMaxSec", "runtime_max_sec", "",
                    "Tempo máximo de vida (ex: 1h, infinity)")
        r += 1
        self._field(t, r, "RuntimeRandomizedExtraSec",
                    "runtime_randomized_extra_sec", "",
                    "Tempo extra aleatório")
        r += 1
        self._field(t, r, "WatchdogSec", "watchdog_sec", "",
                    "Intervalo de keep-alive (0 desativa)")

    def _build_tab_ambiente(self):
        t = self._tab("ambiente")
        r = 0
        self._text(t, r, "Environment (CHAVE=valor, uma por linha)",
                   "environment", "LANG=pt_BR.UTF-8\nVARIAVEL=valor")
        r += 1
        self._field(t, r, "EnvironmentFile", "environment_file",
                    "/etc/default/meu-app",
                    "Arquivo com variáveis (uma por linha)")
        r += 1
        self._section(t, r, "Saída padrão / Erro")
        r += 1
        self._opt(t, r, "StandardOutput", "standard_output",
                  STANDARD_OUTPUT_OPTIONS)
        r += 1
        self._opt(t, r, "StandardError", "standard_error",
                  STANDARD_OUTPUT_OPTIONS)
        r += 1
        self._section(t, r, "ExitType")
        r += 1
        self._opt(t, r, "ExitType", "exit_type", EXIT_TYPES)

    def _build_tab_dependencias(self):
        t = self._tab("dependencias")
        r = 0
        self._section(t, r, "Ordenação")
        r += 1
        self._field(t, r, "After", "after",
                    "network.target network-online.target",
                    "Inicia APÓS essas unidades")
        r += 1
        self._field(t, r, "Before", "before", "",
                    "Inicia ANTES dessas unidades")
        r += 1
        self._section(t, r, "Dependências")
        r += 1
        self._field(t, r, "Wants", "wants", "",
                    "Inicia junto se disponível (fraco)")
        r += 1
        self._field(t, r, "Requires", "requires", "",
                    "Requer obrigatoriamente (forte)")
        r += 1
        self._section(t, r, "Condições (pulam se falharem)")
        r += 1
        self._field(t, r, "ConditionPathExists", "condition_path_exists",
                    "/etc/meu-app.conf")
        r += 1
        self._field(t, r, "ConditionPathIsDirectory",
                    "condition_path_is_directory", "/opt/meu-app/data")
        r += 1
        self._field(t, r, "ConditionFileNotEmpty", "condition_file_not_empty",
                    "/var/lib/meu-app/data.db")
        r += 1
        self._section(t, r, "Asserções (falham se não atendidas)")
        r += 1
        self._field(t, r, "AssertPathExists", "assert_path_exists",
                    "/usr/bin/python3")
        r += 1
        self._check(t, r, "DefaultDependencies (dependências padrão do boot)",
                    "default_dependencies", default=True)

    def _build_tab_instalacao(self):
        t = self._tab("instalacao")
        r = 0
        self._section(t, r, "Instalação")
        r += 1
        self._opt(t, r, "WantedBy", "wanted_by", WANTED_BY_TARGETS)
        r += 1
        self._field(t, r, "RequiredBy", "required_by", "",
                    "Target que exige este serviço")
        r += 1
        self._field(t, r, "Also", "also", "",
                    "Unidades instaladas/removidas junto")
        r += 1
        self._field(t, r, "Alias", "alias", "",
                    "Nome alternativo do serviço")
        r += 1
        self._section(t, r, "Ações após criação")
        r += 1
        self._check(t, r, "Habilitar e iniciar agora (enable --now)",
                    "enable_now")

    # ---------- coleta de dados ----------

    def _collect(self) -> Dict:
        data: Dict[str, object] = {}

        # Entradas de texto simples
        if v := self._entries["name"].get().strip():
            data["name"] = sanitize_service_name(v)
        if v := self._entries["description"].get().strip():
            data["description"] = v
        if v := self._entries["documentation"].get().strip():
            data["documentation"] = v
        if v := self._entries["user"].get().strip():
            data["user"] = v
        if v := self._entries["group"].get().strip():
            data["group"] = v
        if v := self._entries["working_directory"].get().strip():
            data["working_directory"] = v
        if v := self._entries["nice"].get().strip():
            data["nice"] = v
        if v := self._entries["oom_score_adjust"].get().strip():
            data["oom_score_adjust"] = v
        if v := self._entries["pid_file"].get().strip():
            data["pid_file"] = v
        if v := self._entries["bus_name"].get().strip():
            data["bus_name"] = v
        if v := self._entries["exec_start"].get().strip():
            data["exec_start"] = v
        if v := self._entries["restart_sec"].get().strip():
            data["restart_sec"] = v
        if v := self._entries["restart_steps"].get().strip():
            data["restart_steps"] = v
        if v := self._entries["restart_max_delay_sec"].get().strip():
            data["restart_max_delay_sec"] = v
        if v := self._entries["restart_randomized_delay_sec"].get().strip():
            data["restart_randomized_delay_sec"] = v
        if v := self._entries["timeout_start_sec"].get().strip():
            data["timeout_start_sec"] = v
        if v := self._entries["timeout_stop_sec"].get().strip():
            data["timeout_stop_sec"] = v
        if v := self._entries["timeout_abort_sec"].get().strip():
            data["timeout_abort_sec"] = v
        if v := self._entries["runtime_max_sec"].get().strip():
            data["runtime_max_sec"] = v
        if v := self._entries["runtime_randomized_extra_sec"].get().strip():
            data["runtime_randomized_extra_sec"] = v
        if v := self._entries["watchdog_sec"].get().strip():
            data["watchdog_sec"] = v
        if v := self._entries["environment_file"].get().strip():
            data["environment_file"] = v
        if v := self._entries["after"].get().strip():
            data["after"] = v
        if v := self._entries["before"].get().strip():
            data["before"] = v
        if v := self._entries["wants"].get().strip():
            data["wants"] = v
        if v := self._entries["requires"].get().strip():
            data["requires"] = v
        if v := self._entries["condition_path_exists"].get().strip():
            data["condition_path_exists"] = v
        if v := self._entries["condition_path_is_directory"].get().strip():
            data["condition_path_is_directory"] = v
        if v := self._entries["condition_file_not_empty"].get().strip():
            data["condition_file_not_empty"] = v
        if v := self._entries["assert_path_exists"].get().strip():
            data["assert_path_exists"] = v
        if v := self._entries["required_by"].get().strip():
            data["required_by"] = v
        if v := self._entries["also"].get().strip():
            data["also"] = v
        if v := self._entries["alias"].get().strip():
            data["alias"] = v

        # OptionMenus (só inclui se diferente do primeiro/padrão)
        if self._optionmenus["type"].get() != SERVICE_TYPES[0]:
            data["type"] = self._optionmenus["type"].get()
        if self._optionmenus["restart"].get() != RESTART_OPTIONS[0]:
            data["restart"] = self._optionmenus["restart"].get()
        if self._optionmenus["exit_type"].get() != EXIT_TYPES[0]:
            data["exit_type"] = self._optionmenus["exit_type"].get()
        if self._optionmenus["timeout_start_failure_mode"].get() != \
                TIMEOUT_FAILURE_MODES[0]:
            data["timeout_start_failure_mode"] = \
                self._optionmenus["timeout_start_failure_mode"].get()
        if self._optionmenus["timeout_stop_failure_mode"].get() != \
                TIMEOUT_FAILURE_MODES[0]:
            data["timeout_stop_failure_mode"] = \
                self._optionmenus["timeout_stop_failure_mode"].get()
        if self._optionmenus["wanted_by"].get() != WANTED_BY_TARGETS[0]:
            data["wanted_by"] = self._optionmenus["wanted_by"].get()

        # Checkboxes
        if self._checkboxes["remain_after_exit"].get():
            data["remain_after_exit"] = True
        if self._checkboxes["guess_main_pid"].get():
            data["guess_main_pid"] = True
        if not self._checkboxes["default_dependencies"].get():
            data["default_dependencies"] = False

        # Textboxes (listas)
        def lines(tb: ctk.CTkTextbox) -> List[str]:
            txt = tb.get("1.0", "end-1c").strip()
            if not txt:
                return []
            return [l.strip() for l in txt.splitlines() if l.strip()]

        if ls := lines(self._textboxes["exec_start_pre"]):
            data["exec_start_pre"] = ls
        if ls := lines(self._textboxes["exec_start_post"]):
            data["exec_start_post"] = ls
        if ls := lines(self._textboxes["exec_condition"]):
            data["exec_condition"] = ls
        if ls := lines(self._textboxes["exec_reload"]):
            data["exec_reload"] = ls
        if ls := lines(self._textboxes["exec_reload_post"]):
            data["exec_reload_post"] = ls
        if ls := lines(self._textboxes["exec_stop"]):
            data["exec_stop"] = ls
        if ls := lines(self._textboxes["exec_stop_post"]):
            data["exec_stop_post"] = ls
        if ls := lines(self._textboxes["environment"]):
            data["environment"] = ls

        # StandardOutput / StandardError (só se não for o padrão "journal")
        if self._optionmenus["standard_output"].get() != "journal":
            data["standard_output"] = self._optionmenus["standard_output"].get()
        if self._optionmenus["standard_error"].get() != "journal":
            data["standard_error"] = self._optionmenus["standard_error"].get()

        return data

    # ---------- ações ----------

    def show_preview(self):
        data = self._collect()
        content = generate_service_content(data)

        dlg = ctk.CTkToplevel(self)
        dlg.title("Pré-visualização do .service")
        dlg.geometry("640x500")
        dlg.transient(self)
        dlg.grab_set()
        dlg.grid_columnconfigure(0, weight=1)
        dlg.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(dlg, text="Conteúdo do arquivo .service",
                     font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, padx=16, pady=(14, 6), sticky="w")

        box = ctk.CTkTextbox(dlg, font=ctk.CTkFont(family="monospace",
                                                   size=11),
                             corner_radius=8, wrap="none")
        box.grid(row=1, column=0, padx=14, pady=(0, 8), sticky="nsew")
        box.insert("1.0", content)
        box.configure(state="disabled")

        btns = ctk.CTkFrame(dlg, fg_color="transparent")
        btns.grid(row=2, column=0, padx=14, pady=(0, 12), sticky="e")

        def copy():
            self.clipboard_clear()
            self.clipboard_append(content)

        ctk.CTkButton(btns, text="Copiar", width=90, height=30,
                      corner_radius=8, command=copy).pack(side="left", padx=4)
        ctk.CTkButton(btns, text="Fechar", width=90, height=30,
                      corner_radius=8, command=dlg.destroy).pack(
            side="left", padx=4)
        dlg.after(100, dlg.focus)

    def do_create(self):
        data = self._collect()

        # Validações
        if "name" not in data:
            self._error("O campo 'Nome do serviço' é obrigatório.")
            return
        if "exec_start" not in data:
            self._error("O campo 'ExecStart' (comando principal) é obrigatório.")
            return

        name = data["name"]
        content = generate_service_content(data)

        self._set_busy(True, "Criando serviço…")

        backend = getattr(self.master, "backend", None)

        def worker():
            ok, msg = backend.write_unit(name, content) if backend \
                else (False, "Backend indisponível.")
            if not ok:
                self.after(0, lambda m=msg: self._fail("Falha ao criar", m))
                return

            ok, msg = backend.daemon_reload() if backend else (False, "")
            if not ok:
                self.after(0, lambda m=msg: self._fail(
                    "Serviço criado, mas falha no daemon-reload", m))
                return

            want_enable = self._checkboxes["enable_now"].get()
            if want_enable:
                ok, msg = backend.enable_and_start(name) if backend \
                    else (False, "")
                if not ok:
                    self.after(0, lambda m=msg: self._fail(
                        "Criado, mas falha ao habilitar/iniciar", m))
                    return

            self.after(0, lambda: self._success(name))

        threading.Thread(target=worker, daemon=True).start()

    def _set_busy(self, busy: bool, status: str = ""):
        self._creating = busy
        self.create_btn.configure(
            state="disabled" if busy else "normal",
            text=status if busy else "✓  Criar Serviço")

    def _error(self, message: str):
        self._set_busy(False)
        messagebox.showerror("Erro", message, parent=self)

    def _fail(self, title: str, message: str):
        self._set_busy(False)
        messagebox.showerror(title, message, parent=self)

    def _success(self, name: str):
        self._set_busy(False)
        if self.on_created:
            self.on_created(name)
        self.destroy()


def main():
    app = PyServiceApp()
    app.mainloop()
if __name__ == "__main__":
    main()
