#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
backends.py — Camada de abstração de gerenciadores de serviços do Linux.

Suporta: systemd, OpenRC, runit, SysVinit, s6 e dinit.

A detecção do init ativo é feita em tempo de execução (PID 1 + binários
disponíveis) e os estados de cada backend são normalizados para o
vocabulário usado pela interface ("active", "inactive", "failed", ...),
para que a UI não dependa do backend.
"""

import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Modelo
# ---------------------------------------------------------------------------

@dataclass
class Service:
    name: str
    description: str
    state: str        # active | inactive | failed | activating | ...
    sub: str          # running | dead | exited | ...
    enabled: str      # enabled | disabled | static | ...


# Normalização de estados ("started" -> "active", etc.)
_STATE_NORM = {
    "active":    "active",
    "inactive":  "inactive",
    "failed":    "failed",
    "activating": "activating",
    "deactivating": "deactivating",
    "started":   "active",
    "running":   "active",
    "up":        "active",
    "run":       "active",
    "stopped":   "inactive",
    "down":      "inactive",
    "crashed":   "failed",
    "unused":    "inactive",
    "pause":     "inactive",
    "starting":  "activating",
    "stopping":  "deactivating",
}


def _norm_state(state: str) -> str:
    s = (state or "").strip().lower()
    if not s:
        return "inactive"
    return _STATE_NORM.get(s, s)


# ---------------------------------------------------------------------------
# Execução de comandos (com elevação de privilégios via pkexec/sudo)
# ---------------------------------------------------------------------------

class CmdError(Exception):
    """Erro de execução de comando (não encontrado, timeout, OSError)."""


_ELEVATOR_CACHE: Optional[List[str]] = None


def elevator_prefix() -> List[str]:
    """Retorna o prefixo de elevação para comandos privilegiados.

    - root: nada;
    - usuário comum: 'pkexec' se disponível, senão 'sudo'.
    """
    global _ELEVATOR_CACHE
    if _ELEVATOR_CACHE is not None:
        return _ELEVATOR_CACHE
    if os.geteuid() == 0:
        _ELEVATOR_CACHE = []
    elif shutil.which("pkexec"):
        _ELEVATOR_CACHE = ["pkexec"]
    elif shutil.which("sudo"):
        _ELEVATOR_CACHE = ["sudo"]
    else:
        _ELEVATOR_CACHE = []
    return _ELEVATOR_CACHE


def run_cmd(args: List[str], privileged: bool = False,
            timeout: int = 30) -> subprocess.CompletedProcess:
    """Executa um comando. Se `privileged` e não-root, eleva com pkexec/sudo."""
    if privileged:
        args = elevator_prefix() + args
    try:
        return subprocess.run(args, capture_output=True, text=True,
                              timeout=timeout)
    except FileNotFoundError:
        raise CmdError(f"Comando não encontrado: {args[0]}")
    except subprocess.TimeoutExpired:
        raise CmdError("Tempo limite excedido ao executar o comando.")
    except OSError as e:
        raise CmdError(str(e))


def parse_result(r: subprocess.CompletedProcess,
                 ok_msg: str = "") -> Tuple[bool, str]:
    """Converte o resultado em (ok, mensagem), tratando cancelamento de auth."""
    if r.returncode == 0:
        return True, ok_msg
    msg = (r.stderr or r.stdout or "Erro desconhecido.").strip()
    low = msg.lower()
    if r.returncode == 126 or "dismissed" in low or "not authorized" in low:
        return False, "Autenticação cancelada."
    return False, msg


# ---------------------------------------------------------------------------
# Base
# ---------------------------------------------------------------------------

class BaseManager:
    """Interface comum a todos os gerenciadores de serviços."""

    name: str = "generic"
    label: str = "Desconhecido"
    creator: bool = False

    # -- listagem ----------------------------------------------------------
    def list_services(self) -> List[Service]:
        return []

    def enabled_map(self) -> Dict[str, str]:
        return {}

    # -- ações -------------------------------------------------------------
    def action(self, name: str, action: str, timeout: int = 60) \
            -> Tuple[bool, str]:
        return (False,
                f"Ação '{action}' não é suportada pelo init '{self.label}'.")

    # -- detalhes ----------------------------------------------------------
    def status(self, name: str, timeout: int = 10) -> str:
        return f"(Detalhes não disponíveis para o init '{self.label}'.)"

    # -- capacidades -------------------------------------------------------
    def supports_enable_disable(self) -> bool:
        """Se o backend consegue habilitar/desabilitar serviços no boot."""
        return True

    # -- criação de serviços (apenas systemd por enquanto) -----------------
    def supports_creator(self) -> bool:
        return self.creator

    def write_unit(self, service_name: str, content: str) -> Tuple[bool, str]:
        return (False,
                "A criação de serviços está disponível apenas com o systemd.")

    def daemon_reload(self) -> Tuple[bool, str]:
        return True, ""

    def enable_and_start(self, service_name: str) -> Tuple[bool, str]:
        return (False,
                "A criação de serviços está disponível apenas com o systemd.")


# ---------------------------------------------------------------------------
# systemd
# ---------------------------------------------------------------------------

class SystemdManager(BaseManager):
    name = "systemd"
    label = "systemd"
    creator = True

    @staticmethod
    def _run_json(args: List[str]) -> list:
        try:
            out = subprocess.run(
                args, capture_output=True, text=True, timeout=10
            ).stdout.strip()
            return json.loads(out) if out else []
        except (json.JSONDecodeError, subprocess.TimeoutExpired, OSError):
            return []

    def list_services(self) -> List[Service]:
        units = self._run_json([
            "systemctl", "list-units", "--type=service", "--all",
            "--output=json", "--no-pager", "--no-legend",
        ])
        services = [
            Service(
                name=u.get("unit", ""),
                description=u.get("description", "") or "",
                state=u.get("active", "unknown"),
                sub=u.get("sub", ""),
                enabled="",
            )
            for u in units if u.get("unit", "").endswith(".service")
        ]
        services.sort(key=lambda s: s.name.lower())
        return services

    def enabled_map(self) -> Dict[str, str]:
        files = self._run_json([
            "systemctl", "list-unit-files", "--type=service",
            "--output=json", "--no-pager", "--no-legend",
        ])
        return {f.get("unit_file", ""): f.get("state", "") for f in files}

    def action(self, name: str, action: str, timeout: int = 60) \
            -> Tuple[bool, str]:
        if action not in ("start", "stop", "restart", "enable", "disable"):
            return False, f"Ação '{action}' não é suportada pelo systemd."
        try:
            return parse_result(
                run_cmd(["systemctl", action, name], privileged=True,
                        timeout=timeout))
        except CmdError as e:
            return False, str(e)

    def status(self, name: str, timeout: int = 10) -> str:
        try:
            r = run_cmd(["systemctl", "status", name, "--no-pager", "-l"],
                        timeout=timeout)
            return (r.stdout or r.stderr or "Sem saída.").strip()
        except CmdError as e:
            return str(e)

    # -- criação (exclusivo systemd) ---------------------------------------
    def write_unit(self, service_name: str, content: str) -> Tuple[bool, str]:
        import tempfile
        try:
            with tempfile.NamedTemporaryFile(mode="w", suffix=".service",
                                             delete=False) as tmp:
                tmp.write(content)
                tmp_path = tmp.name

            r = run_cmd(
                ["install", "-m", "644", tmp_path,
                 f"/etc/systemd/system/{service_name}"],
                privileged=True, timeout=30)
            os.unlink(tmp_path)
            return parse_result(r)
        except CmdError as e:
            return False, str(e)
        except OSError as e:
            return False, str(e)

    def daemon_reload(self) -> Tuple[bool, str]:
        try:
            return parse_result(
                run_cmd(["systemctl", "daemon-reload"], privileged=True,
                        timeout=30))
        except CmdError as e:
            return False, str(e)

    def enable_and_start(self, service_name: str) -> Tuple[bool, str]:
        try:
            return parse_result(
                run_cmd(["systemctl", "enable", "--now", service_name],
                        privileged=True, timeout=60))
        except CmdError as e:
            return False, str(e)


# ---------------------------------------------------------------------------
# OpenRC
# ---------------------------------------------------------------------------

class OpenRCManager(BaseManager):
    name = "openrc"
    label = "OpenRC"

    INIT_DIR = "/etc/init.d"

    def _rc_status_map(self) -> Dict[str, str]:
        mapping = {}
        try:
            r = run_cmd(["rc-status", "--all"], timeout=15)
        except CmdError:
            return mapping
        for line in (r.stdout or "").splitlines():
            m = re.search(r"^\s*\*?\s*?([A-Za-z0-9_.@+-]+)\s+\[\s*(\w+)\s*\]",
                          line)
            if m:
                mapping[m.group(1)] = m.group(2)
        return mapping

    def list_services(self) -> List[Service]:
        names: List[str] = []
        try:
            for f in sorted(os.listdir(self.INIT_DIR)):
                path = os.path.join(self.INIT_DIR, f)
                if os.path.isfile(path) and os.access(path, os.X_OK):
                    if f in ("functions", "rc", "rcS", "rc.shutdown",
                             "README", "skeleton", "net.lo", "localmount",
                             "root", "runscript"):
                        continue
                    if f.startswith((".", "S", "K")):
                        continue
                    names.append(f)
        except OSError:
            pass

        states = self._rc_status_map()
        return [
            Service(
                name=n,
                description="",
                state=_norm_state(states.get(n, "")),
                sub="running" if states.get(n) == "started" else
                    ("dead" if states.get(n) == "stopped" else ""),
                enabled="",
            )
            for n in names
        ]

    def enabled_map(self) -> Dict[str, str]:
        result: Dict[str, str] = {}
        try:
            r = run_cmd(["rc-update", "show", "-v"], timeout=15)
        except CmdError:
            return result
        for line in (r.stdout or "").splitlines():
            if "|" not in line:
                continue
            left, _, right = line.partition("|")
            name = left.strip()
            if name and right.strip():
                result[name] = "enabled" if (
                    "default" in right or right.strip()) else "disabled"
        return result

    def action(self, name: str, action: str, timeout: int = 60) \
            -> Tuple[bool, str]:
        try:
            if action in ("start", "stop", "restart"):
                r = run_cmd(["rc-service", name, action], privileged=True,
                            timeout=timeout)
            elif action == "enable":
                r = run_cmd(["rc-update", "add", name, "default"],
                            privileged=True, timeout=timeout)
            elif action == "disable":
                r = run_cmd(["rc-update", "del", name], privileged=True,
                            timeout=timeout)
            else:
                return False, f"Ação '{action}' não é suportada pelo OpenRC."
            return parse_result(r)
        except CmdError as e:
            return False, str(e)

    def status(self, name: str, timeout: int = 10) -> str:
        try:
            r = run_cmd(["rc-service", name, "status"], timeout=timeout)
            return (r.stdout or r.stderr or "Sem saída.").strip()
        except CmdError as e:
            return str(e)


# ---------------------------------------------------------------------------
# runit
# ---------------------------------------------------------------------------

class RunitManager(BaseManager):
    name = "runit"
    label = "runit"

    SV_DIRS = ("/etc/sv", "/var/service")
    RUNSVDIR_CANDIDATES = (
        "/etc/runit/runsvdir/default", "/etc/runit/runsvdir/current",
        "/var/service", "/etc/service",
    )

    def _sv_dir(self) -> Optional[str]:
        for d in self.SV_DIRS:
            if os.path.isdir(d):
                return d
        return None

    def _runsvdir(self) -> Optional[str]:
        for d in self.RUNSVDIR_CANDIDATES:
            if os.path.isdir(d):
                return d
        return None

    def list_services(self) -> List[Service]:
        sdir = self._sv_dir()
        if not sdir:
            return []
        try:
            names = [n for n in sorted(os.listdir(sdir))
                     if os.path.isdir(os.path.join(sdir, n))]
        except OSError:
            return []

        status_map = self._sv_status_map(names)
        runsvdir = self._runsvdir()

        services = []
        for n in names:
            st = status_map.get(n, "down")
            state = _norm_state(st)
            sub = "running" if st == "run" else ("dead" if st == "down" else "")
            enabled = ""
            if runsvdir:
                enabled = ("enabled" if
                           os.path.islink(os.path.join(runsvdir, n))
                           else "disabled")
            services.append(Service(name=n, description="", state=state,
                                    sub=sub, enabled=enabled))
        return services

    def _sv_status_map(self, names: List[str]) -> Dict[str, str]:
        sdir = self._sv_dir()
        if not sdir:
            return {}
        result: Dict[str, str] = {}
        try:
            r = run_cmd(["sv", "status"]
                        + [os.path.join(sdir, n) for n in names])
        except CmdError:
            return result
        for line in (r.stdout or "").splitlines():
            parts = line.split(":")
            if len(parts) >= 2 and parts[0].strip().lower() in ("run", "down"):
                name = parts[1].strip()
                result[name] = parts[0].strip().lower()
        return result

    def enabled_map(self) -> Dict[str, str]:
        sdir, runsvdir = self._sv_dir(), self._runsvdir()
        result: Dict[str, str] = {}
        if not sdir or not runsvdir:
            return result
        try:
            for n in os.listdir(sdir):
                if not os.path.isdir(os.path.join(sdir, n)):
                    continue
                result[n] = ("enabled" if
                             os.path.islink(os.path.join(runsvdir, n))
                             else "disabled")
        except OSError:
            pass
        return result

    def action(self, name: str, action: str, timeout: int = 60) \
            -> Tuple[bool, str]:
        sdir = self._sv_dir()
        if not sdir:
            return False, "Diretório de serviços do runit (/etc/sv) não encontrado."
        svmap = {"start": "up", "stop": "down", "restart": "restart"}
        try:
            if action in svmap:
                r = run_cmd(["sv", svmap[action],
                             os.path.join(sdir, name)],
                            privileged=True, timeout=timeout)
                return parse_result(r)
            if action in ("enable", "disable"):
                runsvdir = self._runsvdir()
                if not runsvdir:
                    return False, "Diretório runsvdir não encontrado."
                link = os.path.join(runsvdir, name)
                if action == "enable":
                    r = run_cmd(["ln", "-s", os.path.join(sdir, name), link],
                                privileged=True, timeout=30)
                else:
                    r = run_cmd(["rm", "-f", link], privileged=True,
                                timeout=30)
                return parse_result(r)
            return False, f"Ação '{action}' não é suportada pelo runit."
        except CmdError as e:
            return False, str(e)

    def status(self, name: str, timeout: int = 10) -> str:
        sdir = self._sv_dir()
        if not sdir:
            return "Diretório de serviços do runit não encontrado."
        try:
            r = run_cmd(["sv", "status", os.path.join(sdir, name)],
                        timeout=timeout)
            return (r.stdout or r.stderr or "Sem saída.").strip()
        except CmdError as e:
            return str(e)


# ---------------------------------------------------------------------------
# SysVinit
# ---------------------------------------------------------------------------

class SysVManager(BaseManager):
    name = "sysvinit"
    label = "SysVinit"

    INIT_DIR = "/etc/init.d"
    RC_DIRS = ("/etc/rc2.d", "/etc/rc3.d", "/etc/rc5.d", "/etc/rc.d")

    def list_services(self) -> List[Service]:
        names = self._script_names()
        enabled = self.enabled_map()
        services = []
        for n in names:
            state, sub = self._script_status(n)
            services.append(Service(name=n, description="", state=state,
                                    sub=sub, enabled=enabled.get(n, "")))
        return services

    def _script_names(self) -> List[str]:
        names: List[str] = []
        skip = {"functions", "rc", "rcS", "rc.local", "README", "skeleton"}
        try:
            for f in sorted(os.listdir(self.INIT_DIR)):
                path = os.path.join(self.INIT_DIR, f)
                if os.path.isfile(path) and os.access(path, os.X_OK):
                    base = os.path.basename(f)
                    if base in skip or base.startswith((".", "S", "K")):
                        continue
                    names.append(base)
        except OSError:
            pass
        return names

    def _script_status(self, name: str) -> Tuple[str, str]:
        script = os.path.join(self.INIT_DIR, name)
        try:
            r = run_cmd([script, "status"], timeout=5)
        except CmdError:
            return "inactive", ""
        out = (r.stdout or "").lower()
        if r.returncode == 0:
            sub = "exited" if "not running" in out else "running"
            return "active", sub
        if r.returncode == 3:
            return "inactive", "dead"
        return "inactive", ""

    def enabled_map(self) -> Dict[str, str]:
        result: Dict[str, str] = {}
        try:
            names = os.listdir(self.INIT_DIR)
        except OSError:
            return result
        for n in names:
            if os.path.splitext(n)[1] or n.startswith("."):
                continue
            result[n] = "disabled"
            for d in self.RC_DIRS:
                if not os.path.isdir(d):
                    continue
                try:
                    entries = os.listdir(d)
                except OSError:
                    continue
                if any(e.startswith("S") and n in e for e in entries):
                    result[n] = "enabled"
                    break
        return result

    def action(self, name: str, action: str, timeout: int = 60) \
            -> Tuple[bool, str]:
        script = os.path.join(self.INIT_DIR, name)
        try:
            if action in ("start", "stop", "restart"):
                r = run_cmd([script, action], privileged=True, timeout=timeout)
                return parse_result(r)
            if action == "enable":
                if shutil.which("update-rc.d"):
                    r = run_cmd(["update-rc.d", name, "defaults"],
                                privileged=True, timeout=timeout)
                elif shutil.which("insserv"):
                    r = run_cmd(["insserv", name], privileged=True,
                                timeout=timeout)
                else:
                    return False, "Nem update-rc.d nem insserv foram encontrados."
                return parse_result(r)
            if action == "disable":
                if shutil.which("update-rc.d"):
                    r = run_cmd(["update-rc.d", "-f", name, "remove"],
                                privileged=True, timeout=timeout)
                elif shutil.which("insserv"):
                    r = run_cmd(["insserv", "-r", name], privileged=True,
                                timeout=timeout)
                else:
                    return False, "Nem update-rc.d nem insserv foram encontrados."
                return parse_result(r)
            return False, f"Ação '{action}' não é suportada pelo SysVinit."
        except CmdError as e:
            return False, str(e)

    def status(self, name: str, timeout: int = 10) -> str:
        script = os.path.join(self.INIT_DIR, name)
        try:
            r = run_cmd([script, "status"], timeout=timeout)
            return (r.stdout or r.stderr or "Sem saída.").strip()
        except CmdError as e:
            return str(e)


# ---------------------------------------------------------------------------
# s6
# ---------------------------------------------------------------------------

class S6Manager(BaseManager):
    name = "s6"
    label = "s6"

    BUNDLE_DIRS = ("/run/service", "/run/s6/service", "/etc/s6/sv")

    def supports_enable_disable(self) -> bool:
        # Ativação persistente no s6 é feita via bundles/links específicos
        # de cada distribuição; não implementamos de forma genérica.
        return False

    def _service_names(self) -> List[str]:
        names: set = set()
        for d in ("/etc/s6/sv", "/run/service", "/run/s6/service"):
            if os.path.isdir(d):
                try:
                    for e in os.listdir(d):
                        if os.path.isdir(os.path.join(d, e)):
                            names.add(e)
                except OSError:
                    pass
        try:
            r = run_cmd(["s6-rc", "-l", "list"], timeout=10)
            if r.returncode == 0:
                for line in (r.stdout or "").splitlines():
                    line = line.strip()
                    if line:
                        names.add(line)
        except CmdError:
            pass
        return sorted(names)

    def _svstat(self, name: str) -> str:
        for base in self.BUNDLE_DIRS:
            path = os.path.join(base, name)
            if os.path.exists(path):
                try:
                    r = run_cmd(["s6-svstat", path], timeout=5)
                except CmdError:
                    continue
                if r.returncode == 0:
                    return (r.stdout or "").strip()
        return ""

    def list_services(self) -> List[Service]:
        services = []
        for n in self._service_names():
            out = self._svstat(n).lower()
            state = "active" if out.startswith("up") else (
                "inactive" if out.startswith("down") else "unknown")
            sub = "running" if out.startswith("up") else ""
            services.append(Service(name=n, description="", state=state,
                                    sub=sub, enabled=""))
        return services

    def action(self, name: str, action: str, timeout: int = 60) \
            -> Tuple[bool, str]:
        try:
            if action == "start":
                r = run_cmd(["s6-rc", "-u", "change", name],
                            privileged=True, timeout=timeout)
                return parse_result(r)
            if action == "stop":
                r = run_cmd(["s6-rc", "-d", "change", name],
                            privileged=True, timeout=timeout)
                return parse_result(r)
            if action == "restart":
                run_cmd(["s6-rc", "-d", "change", name], privileged=True,
                        timeout=timeout)
                r = run_cmd(["s6-rc", "-u", "change", name], privileged=True,
                            timeout=timeout)
                return parse_result(r)
            return False, f"Ação '{action}' não é suportada pelo s6."
        except CmdError as e:
            return False, str(e)

    def status(self, name: str, timeout: int = 10) -> str:
        out = self._svstat(name)
        return out or f"Sem detalhes para '{name}' no s6."


# ---------------------------------------------------------------------------
# dinit
# ---------------------------------------------------------------------------

class DinitManager(BaseManager):
    name = "dinit"
    label = "dinit"

    SYSTEM_DIR = "/etc/dinit.d"
    USER_DIR = "~/.config/dinit.d"

    def _service_names(self) -> List[str]:
        names: set = set()
        for d in (self.SYSTEM_DIR, os.path.expanduser(self.USER_DIR)):
            if os.path.isdir(d):
                try:
                    for f in os.listdir(d):
                        if f.endswith(".d") and \
                                os.path.isfile(os.path.join(d, f)):
                            names.add(f[:-2])
                except OSError:
                    pass
        return sorted(names)

    def _state(self, name: str) -> Tuple[str, str]:
        try:
            r = run_cmd(["dinitctl", "status", name], timeout=5)
        except CmdError:
            return "unknown", ""
        low = (r.stdout or "").lower()
        if "started" in low or "running" in low:
            return "active", "running"
        if "stopped" in low or "down" in low or "inactive" in low:
            return "inactive", "dead"
        return "unknown", ""

    def list_services(self) -> List[Service]:
        return [
            Service(name=n, description="",
                    state=_norm_state(self._state(n)[0]),
                    sub=self._state(n)[1], enabled="")
            for n in self._service_names()
        ]

    def action(self, name: str, action: str, timeout: int = 60) \
            -> Tuple[bool, str]:
        cmds = {
            "start": ["dinitctl", "start", name],
            "stop": ["dinitctl", "stop", name],
            "restart": ["dinitctl", "restart", name],
            "enable": ["dinitctl", "enable", name],
            "disable": ["dinitctl", "disable", name],
        }
        if action not in cmds:
            return False, f"Ação '{action}' não é suportada pelo dinit."
        try:
            return parse_result(run_cmd(cmds[action], privileged=True,
                                       timeout=timeout))
        except CmdError as e:
            return False, str(e)

    def status(self, name: str, timeout: int = 10) -> str:
        try:
            r = run_cmd(["dinitctl", "status", name], timeout=timeout)
            return (r.stdout or r.stderr or "Sem saída.").strip()
        except CmdError as e:
            return str(e)


# ---------------------------------------------------------------------------
# Detecção
# ---------------------------------------------------------------------------

def detect_backend() -> BaseManager:
    """Detecta o init system ativo e retorna o gerenciador correspondente."""
    try:
        with open("/proc/1/comm", "r") as fh:
            pid1 = fh.read().strip().lower()
    except OSError:
        pid1 = ""

    if pid1 == "systemd":
        return SystemdManager()

    if shutil.which("rc-service") or shutil.which("rc-update") or \
            shutil.which("openrc"):
        if os.path.isdir("/etc/init.d"):
            return OpenRCManager()

    if shutil.which("sv"):
        return RunitManager()

    if shutil.which("s6-rc") or shutil.which("s6-svscan"):
        return S6Manager()

    if shutil.which("dinitctl"):
        return DinitManager()

    if os.path.isdir("/etc/init.d"):
        return SysVManager()

    # Padrão seguro: assume systemd
    return SystemdManager()


BACKEND_LABELS = {
    "systemd": "systemd",
    "openrc": "OpenRC",
    "runit": "runit",
    "sysvinit": "SysVinit",
    "s6": "s6",
    "dinit": "dinit",
}
