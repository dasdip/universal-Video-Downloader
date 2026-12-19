import os
import sys
import subprocess
import threading
import warnings
import urllib.request
import json
import io
from datetime import datetime
from typing import Optional, Dict, Any

warnings.filterwarnings("ignore")

import customtkinter as ctk
from PIL import Image, ImageTk
import tkinter as tk
from tkinter import filedialog, messagebox

from downloader_core import (
    DownloaderCore,
    format_bytes,
    format_duration,
    clean_filename,
    get_ffmpeg_path,
    normalize_video_url
)

from dependency_manager import (
    are_dependencies_ready,
    install_dependencies,
    ensure_core_in_sys_path,
    get_ffmpeg_executable,
    get_core_dir
)

ensure_core_in_sys_path()

APP_VERSION = "1.2.0"
GITHUB_REPO = "dasdip/universal-Video-Downloader"
GITHUB_RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"


def center_window(win, width: int, height: int, parent=None):
    """Centers a Tk/CTk window on its parent or the screen."""
    try:
        win.update_idletasks()
        if parent is not None:
            px = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
            py = parent.winfo_rooty() + (parent.winfo_height() - height) // 2
            win.geometry(f"{width}x{height}+{max(0, px)}+{max(0, py)}")
            return
        sw = win.winfo_screenwidth()
        sh = win.winfo_screenheight()
        x = max(0, (sw - width) // 2)
        y = max(0, (sh - height) // 2)
        win.geometry(f"{width}x{height}+{x}+{y}")
    except Exception:
        pass


def check_github_app_update() -> Optional[Dict[str, Any]]:
    """Checks GitHub Releases API for a newer version of the desktop app."""
    req = urllib.request.Request(
        GITHUB_RELEASES_API,
        headers={
            "User-Agent": f"UniversalVideoDownloader/{APP_VERSION}",
            "Accept": "application/vnd.github+json",
        }
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        tag = str(data.get("tag_name", "")).strip().lstrip("vV")
        if not tag:
            return None
        if not is_newer_version(tag, APP_VERSION):
            return {"up_to_date": True, "version": tag}

        assets = data.get("assets", []) or []
        chosen = None
        for a in assets:
            name = str(a.get("name", "")).lower()
            if name.endswith(".exe") and "setup" in name:
                chosen = a
                break
        if not chosen:
            for a in assets:
                name = str(a.get("name", "")).lower()
                if name.endswith(".exe") or name.endswith(".zip"):
                    chosen = a
                    break

        return {
            "up_to_date": False,
            "version": tag,
            "notes": data.get("body") or "",
            "asset_name": chosen.get("name") if chosen else None,
            "asset_url": chosen.get("browser_download_url") if chosen else None,
            "asset_size": chosen.get("size", 0) if chosen else 0,
        }
    except Exception:
        return None


def get_config_path() -> str:
    """Returns path to the configuration file."""
    if getattr(sys, "frozen", False):
        app_dir = os.path.dirname(os.path.abspath(sys.executable))
    else:
        app_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(app_dir, "config.json")

def load_config() -> dict:
    """Loads configuration options from disk."""
    default_cfg = {
        "check_updates_startup": True
    }
    path = get_config_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                default_cfg.update(json.load(f))
        except Exception:
            pass
    return default_cfg

def save_config(cfg: dict):
    """Saves configuration options to disk."""
    path = get_config_path()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass

def check_pypi_latest(package_name: str) -> Optional[str]:
    """Fetches the latest published release version from PyPI JSON API."""
    url = f"https://pypi.org/pypi/{package_name}/json"
    req = urllib.request.Request(url, headers={"User-Agent": "UniversalDownloader/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("info", {}).get("version")
    except Exception:
        return None

def is_newer_version(latest: Optional[str], current: Optional[str]) -> bool:
    """Compares semver/release strings to check if an update is available."""
    if not latest or not current or "not" in current.lower():
        return False
    try:
        from packaging import version
        return version.parse(latest) > version.parse(current)
    except Exception:
        return latest != current and latest > current

def get_python_interpreter() -> str:
    """Returns the python interpreter executable path even if running frozen."""
    if getattr(sys, "frozen", False):
        import shutil
        py = shutil.which("python") or shutil.which("python3")
        if py:
            return py
    return sys.executable

def get_installed_versions() -> Dict[str, str]:
    """Retrieves versions of core dependencies."""
    ensure_core_in_sys_path()
    versions = {}
    try:
        import yt_dlp
        versions["yt-dlp"] = getattr(yt_dlp.version, "__version__", "Installed")
    except Exception:
        versions["yt-dlp"] = "Not found"
    
    ffmpeg_exe = get_ffmpeg_executable()
    if ffmpeg_exe and os.path.exists(ffmpeg_exe):
        versions["imageio-ffmpeg"] = "Installed (Ready)"
    else:
        versions["imageio-ffmpeg"] = "Not found"
        
    try:
        import customtkinter
        versions["customtkinter"] = getattr(customtkinter, "__version__", "Installed")
    except Exception:
        versions["customtkinter"] = "Not found"
        
    return versions

# Configuration and Theme (Neutral Dark-Grey Studio Palette)
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

FONT_FAMILY = "Segoe UI"

THEME = {
    "bg": ("#E5E7EB", "#121212"),
    "sidebar": ("#F8FAFC", "#181818"),
    "header": ("#FFFFFF", "#1A1A1A"),
    "surface": ("#FFFFFF", "#1E1E1E"),
    "surface_alt": ("#F1F5F9", "#161616"),
    "input_bg": ("#F8FAFC", "#242424"),
    "border": ("#CBD5E1", "#2C2C2C"),
    "border_strong": ("#94A3B8", "#3C3C3C"),
    "text": ("#111827", "#F3F4F6"),
    "text_muted": ("#4B5563", "#9CA3AF"),
    "primary": ("#3F3F46", "#3A3A3A"),
    "primary_hover": ("#27272A", "#4A4A4A"),
    "primary_text": ("#FFFFFF", "#FFFFFF"),
    "success": ("#10B981", "#10B981"),
    "success_hover": ("#059669", "#059669"),
    "danger": ("#EF4444", "#EF4444"),
    "danger_hover": ("#DC2626", "#DC2626"),
    "warning": ("#F59E0B", "#F59E0B"),
    "warning_bg": ("#FEF3C7", "#261E0A"),
    "warning_border": ("#F59E0B", "#5C430D"),
    "warning_text": ("#92400E", "#FBBF24"),
    "btn_secondary": ("#E2E8F0", "#2A2A2A"),
    "btn_secondary_hover": ("#CBD5E1", "#383838"),
    "pill_bg": ("#E2E8F0", "#2C2C2C"),
    "pill_text": ("#111827", "#F3F4F6"),
}


class ModernAlertDialog(ctk.CTkToplevel):
    """Custom dark-grey themed notification modal replacing OS messageboxes."""

    def __init__(self, parent, title: str, message: str, kind: str = "info"):
        super().__init__(parent)
        self.title(title)
        self.geometry("450x255")
        self.minsize(400, 220)
        self.resizable(False, False)
        self.configure(fg_color=THEME["bg"])
        self.transient(parent)
        self.grab_set()

        icon_map = {
            "success": ("✓", THEME["success"], "#FFFFFF"),
            "error": ("✕", THEME["danger"], "#FFFFFF"),
            "warning": ("!", THEME["warning"], "#121212"),
            "info": ("ℹ", THEME["btn_secondary"], THEME["text"]),
        }
        glyph, badge_bg, badge_fg = icon_map.get(kind, icon_map["info"])

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        card = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border_strong"]
        )
        card.grid(row=0, column=0, sticky="nsew", padx=16, pady=16)
        card.grid_columnconfigure(1, weight=1)
        card.grid_rowconfigure(1, weight=1)

        badge = ctk.CTkLabel(
            card,
            text=glyph,
            width=40,
            height=40,
            corner_radius=20,
            fg_color=badge_bg,
            text_color=badge_fg,
            font=ctk.CTkFont(family=FONT_FAMILY, size=18, weight="bold")
        )
        badge.grid(row=0, column=0, rowspan=2, sticky="n", padx=(18, 14), pady=(18, 0))

        title_lbl = ctk.CTkLabel(
            card,
            text=title,
            font=ctk.CTkFont(family=FONT_FAMILY, size=15, weight="bold"),
            text_color=THEME["text"],
            anchor="w"
        )
        title_lbl.grid(row=0, column=1, sticky="ew", padx=(0, 18), pady=(18, 4))

        msg_lbl = ctk.CTkLabel(
            card,
            text=message,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=THEME["text_muted"],
            anchor="nw",
            justify="left",
            wraplength=310
        )
        msg_lbl.grid(row=1, column=1, sticky="nsew", padx=(0, 18), pady=(0, 10))

        ok_btn = ctk.CTkButton(
            card,
            text="OK",
            width=96,
            height=34,
            corner_radius=10,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            fg_color=THEME["success"] if kind == "success" else THEME["primary"],
            hover_color=THEME["success_hover"] if kind == "success" else THEME["primary_hover"],
            text_color="#FFFFFF",
            command=self.destroy
        )
        ok_btn.grid(row=2, column=0, columnspan=2, sticky="e", padx=18, pady=(4, 16))

        self.bind("<Return>", lambda e: self.destroy())
        self.bind("<Escape>", lambda e: self.destroy())

        # Center on parent
        center_window(self, 450, 255, parent=parent)

        self.wait_window(self)


def show_modern_alert(parent, title: str, message: str, kind: str = "info"):
    ModernAlertDialog(parent, title, message, kind=kind)

def get_default_download_dir() -> str:
    """Finds or creates a suitable download directory with fallback."""
    candidate = os.path.join(os.path.expanduser("~"), "Downloads", "UniversalDownloader")
    try:
        os.makedirs(candidate, exist_ok=True)
        return candidate
    except Exception:
        local_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "downloads")
        os.makedirs(local_dir, exist_ok=True)
        return local_dir

class VideoDownloaderApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Universal Video Downloader")
        self.geometry("1080x700")
        self.minsize(920, 620)
        self.configure(fg_color=THEME["bg"])
        center_window(self, 1080, 700)

        # Load user settings
        self.config = load_config()

        # Set download directory from saved config or default
        saved_dir = self.config.get("download_dir")
        if saved_dir and isinstance(saved_dir, str):
            try:
                os.makedirs(saved_dir, exist_ok=True)
                self.download_dir = saved_dir
            except Exception:
                self.download_dir = get_default_download_dir()
        else:
            self.download_dir = get_default_download_dir()

        self.downloader = DownloaderCore()
        self.current_info: Optional[Dict[str, Any]] = None
        self.thumbnail_image: Optional[ctk.CTkImage] = None
        self.last_downloaded_file: Optional[str] = None
        self.history_items = []
        self._active_tab = "downloader"

        self._build_ui()
        self._check_ffmpeg_status()

        # Automatic update check at startup (non-blocking)
        self.after(900, self._start_app_update_check)
        if self.config.get("check_updates_startup", True):
            self.after(1400, self._start_background_update_check)

    def _build_ui(self):
        # Root layout: Sidebar (col 0) | 1px Divider (col 1) | Main Workspace (col 2)
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=0)
        self.grid_columnconfigure(2, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Configure app icon
        icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_icon.ico")
        if getattr(sys, "frozen", False):
            base_dir = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
            frozen_icon = os.path.join(base_dir, "app_icon.ico")
            if os.path.exists(frozen_icon):
                icon_path = frozen_icon
        if os.path.exists(icon_path):
            try:
                self.iconbitmap(icon_path)
            except Exception:
                pass

        # =========================================================
        # LEFT SIDEBAR
        # =========================================================
        sidebar = ctk.CTkFrame(self, width=232, corner_radius=0, fg_color=THEME["sidebar"])
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.grid_columnconfigure(0, weight=1)
        sidebar.grid_rowconfigure(2, weight=1)

        # Brand Header
        brand_box = ctk.CTkFrame(sidebar, fg_color="transparent")
        brand_box.grid(row=0, column=0, sticky="ew", padx=18, pady=(22, 18))

        logo_pill = ctk.CTkLabel(
            brand_box,
            text="⚡",
            font=ctk.CTkFont(family=FONT_FAMILY, size=18, weight="bold"),
            fg_color=THEME["primary"],
            text_color=THEME["primary_text"],
            corner_radius=10,
            width=38,
            height=38
        )
        logo_pill.pack(side="left", padx=(0, 10))

        title_stack = ctk.CTkFrame(brand_box, fg_color="transparent")
        title_stack.pack(side="left")

        ctk.CTkLabel(
            title_stack,
            text="UVD Studio",
            font=ctk.CTkFont(family=FONT_FAMILY, size=16, weight="bold"),
            text_color=THEME["text"]
        ).pack(anchor="w")

        ctk.CTkLabel(
            title_stack,
            text=f"yt-dlp • v{APP_VERSION}",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text_muted"]
        ).pack(anchor="w")

        # Navigation Buttons
        nav_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        nav_frame.grid(row=1, column=0, sticky="ew", padx=12, pady=(4, 12))
        nav_frame.grid_columnconfigure(0, weight=1)

        self.nav_downloader_btn = ctk.CTkButton(
            nav_frame,
            text="⬇   Downloader",
            anchor="w",
            height=40,
            corner_radius=10,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
            fg_color=THEME["pill_bg"],
            hover_color=THEME["pill_bg"],
            text_color=THEME["pill_text"],
            command=lambda: self._switch_tab("downloader")
        )
        self.nav_downloader_btn.grid(row=0, column=0, sticky="ew", pady=(0, 6))

        self.nav_history_btn = ctk.CTkButton(
            nav_frame,
            text="📜   History (0)",
            anchor="w",
            height=40,
            corner_radius=10,
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
            fg_color="transparent",
            hover_color=THEME["btn_secondary"],
            text_color=THEME["text_muted"],
            command=lambda: self._switch_tab("history")
        )
        self.nav_history_btn.grid(row=1, column=0, sticky="ew")

        # Sidebar Bottom Controls & Engine Status
        sidebar_bottom = ctk.CTkFrame(
            sidebar,
            corner_radius=12,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"]
        )
        sidebar_bottom.grid(row=3, column=0, sticky="ew", padx=14, pady=(8, 16))
        sidebar_bottom.grid_columnconfigure(0, weight=1)

        self.ffmpeg_badge = ctk.CTkLabel(
            sidebar_bottom,
            text="● Checking FFmpeg...",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
            fg_color=THEME["btn_secondary"],
            text_color=THEME["text_muted"],
            corner_radius=8,
            padx=10,
            pady=4
        )
        self.ffmpeg_badge.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 8))

        self.update_btn = ctk.CTkButton(
            sidebar_bottom,
            text="🔄 Update Core",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
            height=32,
            corner_radius=8,
            fg_color=THEME["btn_secondary"],
            hover_color=THEME["btn_secondary_hover"],
            text_color=THEME["text"],
            command=self._open_update_dialog
        )
        self.update_btn.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 6))

        self.about_btn = ctk.CTkButton(
            sidebar_bottom,
            text="ℹ  About & App Update",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
            height=32,
            corner_radius=8,
            fg_color=THEME["btn_secondary"],
            hover_color=THEME["btn_secondary_hover"],
            border_width=1,
            border_color=THEME["border_strong"],
            text_color=THEME["text"],
            command=self._open_about_dialog
        )
        self.about_btn.grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 6))

        bottom_mini_row = ctk.CTkFrame(sidebar_bottom, fg_color="transparent")
        bottom_mini_row.grid(row=3, column=0, sticky="ew", padx=10, pady=(2, 10))
        bottom_mini_row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            bottom_mini_row,
            text="Appearance",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text_muted"]
        ).grid(row=0, column=0, sticky="w")

        self.theme_switch = ctk.CTkSwitch(
            bottom_mini_row,
            text="Dark",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text_muted"],
            progress_color=THEME["success"],
            command=self._toggle_theme,
            onvalue="Dark",
            offvalue="Light",
            width=36
        )
        self.theme_switch.select()
        self.theme_switch.grid(row=0, column=1, sticky="e")

        # Vertical hairline divider
        ctk.CTkFrame(self, width=1, corner_radius=0, fg_color=THEME["border"]).grid(row=0, column=1, sticky="ns")

        # =========================================================
        # RIGHT MAIN WORKSPACE
        # =========================================================
        self.workspace_area = ctk.CTkFrame(self, corner_radius=0, fg_color="transparent")
        self.workspace_area.grid(row=0, column=2, sticky="nsew", padx=20, pady=18)
        self.workspace_area.grid_columnconfigure(0, weight=1)
        self.workspace_area.grid_rowconfigure(1, weight=1)

        # Update Notification Banner (Row 0, hidden by default)
        self.update_banner = ctk.CTkFrame(
            self.workspace_area,
            corner_radius=12,
            fg_color=THEME["warning_bg"],
            border_width=1,
            border_color=THEME["warning_border"]
        )
        self.update_banner.grid_columnconfigure(0, weight=1)

        self.update_banner_lbl = ctk.CTkLabel(
            self.update_banner,
            text="🔔 Update Available: A newer version of yt-dlp is available!",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            text_color=THEME["warning_text"]
        )
        self.update_banner_lbl.grid(row=0, column=0, sticky="w", padx=14, pady=8)

        banner_btns = ctk.CTkFrame(self.update_banner, fg_color="transparent")
        banner_btns.grid(row=0, column=1, padx=10, pady=6, sticky="e")

        self.banner_update_btn = ctk.CTkButton(
            banner_btns,
            text="⚡ Update",
            width=88,
            height=28,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
            fg_color=THEME["primary"],
            hover_color=THEME["primary_hover"],
            text_color=THEME["primary_text"],
            command=self._open_update_dialog
        )
        self.banner_update_btn.pack(side="left", padx=4)

        self.banner_dismiss_btn = ctk.CTkButton(
            banner_btns,
            text="✕",
            width=28,
            height=28,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            fg_color="transparent",
            hover_color=THEME["btn_secondary"],
            text_color=THEME["warning_text"],
            command=self._dismiss_update_banner
        )
        self.banner_dismiss_btn.pack(side="left")

        # ---------------------------------------------------------
        # VIEW 1: DOWNLOADER STUDIO (Zero-Scroll 2-Column Split)
        # ---------------------------------------------------------
        self.downloader_view = ctk.CTkFrame(self.workspace_area, fg_color="transparent")
        self.downloader_view.grid(row=1, column=0, sticky="nsew")
        self.downloader_view.grid_columnconfigure(0, weight=1)
        self.downloader_view.grid_rowconfigure(1, weight=1)

        # Top Command URL Bar
        url_bar = ctk.CTkFrame(
            self.downloader_view,
            corner_radius=14,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"]
        )
        url_bar.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        url_bar.grid_columnconfigure(0, weight=1)

        self.url_entry = ctk.CTkEntry(
            url_bar,
            placeholder_text="Paste YouTube, TikTok, Instagram, X, Reddit, or Vimeo link...",
            font=ctk.CTkFont(family=FONT_FAMILY, size=13),
            height=44,
            corner_radius=10,
            fg_color=THEME["input_bg"],
            border_color=THEME["border_strong"],
            border_width=1,
            text_color=THEME["text"]
        )
        self.url_entry.grid(row=0, column=0, sticky="ew", padx=(12, 8), pady=10)
        self.url_entry.bind("<Return>", lambda e: self._on_fetch_clicked())

        self.paste_btn = ctk.CTkButton(
            url_bar,
            text="📋 Paste",
            width=84,
            height=44,
            corner_radius=10,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            fg_color=THEME["btn_secondary"],
            hover_color=THEME["btn_secondary_hover"],
            text_color=THEME["text"],
            command=self._paste_clipboard
        )
        self.paste_btn.grid(row=0, column=1, padx=(0, 8), pady=10)

        self.fetch_btn = ctk.CTkButton(
            url_bar,
            text="🔍 Fetch",
            width=106,
            height=44,
            corner_radius=10,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            fg_color=THEME["primary"],
            hover_color=THEME["primary_hover"],
            text_color=THEME["primary_text"],
            command=self._on_fetch_clicked
        )
        self.fetch_btn.grid(row=0, column=2, padx=(0, 12), pady=10)

        # 2-Column Split Grid
        split_grid = ctk.CTkFrame(self.downloader_view, fg_color="transparent")
        split_grid.grid(row=1, column=0, sticky="nsew")
        split_grid.grid_columnconfigure(0, weight=14, uniform="split")
        split_grid.grid_columnconfigure(1, weight=9, uniform="split")
        split_grid.grid_rowconfigure(0, weight=1)

        # --- LEFT COLUMN: Media Preview Stage + Live Progress ---
        stage_card = ctk.CTkFrame(
            split_grid,
            corner_radius=14,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"]
        )
        stage_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        stage_card.grid_columnconfigure(0, weight=1)
        stage_card.grid_rowconfigure(4, weight=1)

        self.thumb_label = ctk.CTkLabel(
            stage_card,
            text="🎬\nPaste a media link to preview",
            width=320,
            height=172,
            corner_radius=12,
            fg_color=THEME["surface_alt"],
            text_color=THEME["text_muted"],
            font=ctk.CTkFont(family=FONT_FAMILY, size=13)
        )
        self.thumb_label.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 10))

        self.meta_title = ctk.CTkLabel(
            stage_card,
            text="Ready for Media",
            font=ctk.CTkFont(family=FONT_FAMILY, size=15, weight="bold"),
            text_color=THEME["text"],
            anchor="w",
            wraplength=420,
            justify="left"
        )
        self.meta_title.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 3))

        self.meta_channel = ctk.CTkLabel(
            stage_card,
            text="Channel / Creator: —",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            text_color=THEME["text_muted"],
            anchor="w"
        )
        self.meta_channel.grid(row=2, column=0, sticky="ew", padx=16, pady=1)

        self.meta_details = ctk.CTkLabel(
            stage_card,
            text="Duration: —  •  Site: —",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text_muted"],
            anchor="w"
        )
        self.meta_details.grid(row=3, column=0, sticky="ew", padx=16, pady=1)

        self.fetch_status_label = ctk.CTkLabel(
            stage_card,
            text="Enter a URL above and click Fetch to inspect available streams",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, slant="italic"),
            text_color=THEME["text_muted"],
            anchor="nw",
            wraplength=420,
            justify="left"
        )
        self.fetch_status_label.grid(row=4, column=0, sticky="nsew", padx=16, pady=(4, 6))

        # Integrated Progress Dock inside Left Stage
        prog_well = ctk.CTkFrame(
            stage_card,
            corner_radius=12,
            fg_color=THEME["surface_alt"],
            border_width=1,
            border_color=THEME["border"]
        )
        prog_well.grid(row=5, column=0, sticky="ew", padx=16, pady=(4, 14))
        prog_well.grid_columnconfigure(0, weight=1)

        # Row 0: Percentage + Status message
        stats_top = ctk.CTkFrame(prog_well, fg_color="transparent")
        stats_top.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 4))
        stats_top.grid_columnconfigure(1, weight=1)

        self.percent_label = ctk.CTkLabel(
            stats_top,
            text="0.0%",
            font=ctk.CTkFont(family=FONT_FAMILY, size=15, weight="bold"),
            text_color=THEME["success"]
        )
        self.percent_label.grid(row=0, column=0, sticky="w")

        self.status_msg_label = ctk.CTkLabel(
            stats_top,
            text="Idle • Ready to download",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
            text_color=THEME["text_muted"],
            anchor="e"
        )
        self.status_msg_label.grid(row=0, column=1, sticky="e", padx=(8, 0))

        # Row 1: Progress Bar
        self.progress_bar = ctk.CTkProgressBar(
            prog_well,
            height=9,
            corner_radius=5,
            fg_color=THEME["border_strong"],
            progress_color=THEME["success"]
        )
        self.progress_bar.set(0)
        self.progress_bar.grid(row=1, column=0, sticky="ew", padx=14, pady=(2, 6))

        # Row 2: Full-width Stats (Speed / Size / ETA / Playlist Item) + Quick Actions
        status_row = ctk.CTkFrame(prog_well, fg_color="transparent")
        status_row.grid(row=2, column=0, sticky="ew", padx=14, pady=(0, 10))
        status_row.grid_columnconfigure(0, weight=1)

        self.stats_label = ctk.CTkLabel(
            status_row,
            text="Speed: —  •  Size: —  •  ETA: —",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text_muted"],
            anchor="w",
            wraplength=400,
            justify="left"
        )
        self.stats_label.grid(row=0, column=0, sticky="w")

        self.open_file_btn = ctk.CTkButton(
            status_row,
            text="▶ Play",
            width=68,
            height=26,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
            fg_color=THEME["primary"],
            hover_color=THEME["primary_hover"],
            text_color=THEME["primary_text"],
            command=self._open_downloaded_file
        )
        self.open_file_btn.grid(row=0, column=1, padx=(6, 4))
        self.open_file_btn.grid_remove()

        self.open_folder_btn = ctk.CTkButton(
            status_row,
            text="📁 Folder",
            width=76,
            height=26,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
            fg_color=THEME["btn_secondary"],
            hover_color=THEME["btn_secondary_hover"],
            text_color=THEME["text"],
            command=self._open_download_folder
        )
        self.open_folder_btn.grid(row=0, column=2)
        self.open_folder_btn.grid_remove()

        # --- RIGHT COLUMN: Export Configuration & Actions ---
        control_card = ctk.CTkFrame(
            split_grid,
            corner_radius=14,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"]
        )
        control_card.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        control_card.grid_columnconfigure(0, weight=1)
        control_card.grid_rowconfigure(7, weight=1)

        ctk.CTkLabel(
            control_card,
            text="Export Settings",
            font=ctk.CTkFont(family=FONT_FAMILY, size=15, weight="bold"),
            text_color=THEME["text"]
        ).grid(row=0, column=0, sticky="w", padx=18, pady=(18, 14))

        # Format
        ctk.CTkLabel(
            control_card,
            text="FORMAT",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10, weight="bold"),
            text_color=THEME["text_muted"]
        ).grid(row=1, column=0, sticky="w", padx=18, pady=(0, 6))

        self.mode_segmented = ctk.CTkSegmentedButton(
            control_card,
            values=["🎬 Video (MP4)", "🎵 Audio Only (MP3)"],
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            height=38,
            corner_radius=10,
            fg_color=THEME["surface_alt"],
            selected_color=("#D1D5DB", "#3A3A3A"),
            selected_hover_color=("#CBD5E1", "#4A4A4A"),
            unselected_color=THEME["surface_alt"],
            unselected_hover_color=THEME["btn_secondary"],
            text_color=("#111827", "#FFFFFF"),
            command=self._on_mode_changed
        )
        self.mode_segmented.set("🎬 Video (MP4)")
        self.mode_segmented.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 16))

        # Quality
        ctk.CTkLabel(
            control_card,
            text="QUALITY",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10, weight="bold"),
            text_color=THEME["text_muted"]
        ).grid(row=3, column=0, sticky="w", padx=18, pady=(0, 6))

        self.quality_menu = ctk.CTkOptionMenu(
            control_card,
            values=["Best Available", "1080p (Full HD)", "720p (HD)", "480p (SD)", "360p"],
            font=ctk.CTkFont(family=FONT_FAMILY, size=12),
            height=38,
            corner_radius=10,
            fg_color=THEME["input_bg"],
            button_color=THEME["btn_secondary"],
            button_hover_color=THEME["btn_secondary_hover"],
            text_color=THEME["text"],
            dropdown_fg_color=THEME["surface"],
            dropdown_hover_color=THEME["btn_secondary"],
            dropdown_text_color=THEME["text"]
        )
        self.quality_menu.set("Best Available")
        self.quality_menu.grid(row=4, column=0, sticky="ew", padx=18, pady=(0, 16))

        # Save Location
        ctk.CTkLabel(
            control_card,
            text="DESTINATION FOLDER",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10, weight="bold"),
            text_color=THEME["text_muted"]
        ).grid(row=5, column=0, sticky="w", padx=18, pady=(0, 6))

        folder_row = ctk.CTkFrame(control_card, fg_color="transparent")
        folder_row.grid(row=6, column=0, sticky="ew", padx=18, pady=(0, 18))
        folder_row.grid_columnconfigure(0, weight=1)

        self.folder_entry = ctk.CTkEntry(
            folder_row,
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            height=36,
            corner_radius=10,
            fg_color=THEME["input_bg"],
            border_color=THEME["border_strong"],
            border_width=1,
            text_color=THEME["text"]
        )
        self.folder_entry.insert(0, self.download_dir)
        self.folder_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.browse_btn = ctk.CTkButton(
            folder_row,
            text="📂",
            width=42,
            height=36,
            corner_radius=10,
            font=ctk.CTkFont(family=FONT_FAMILY, size=14),
            fg_color=THEME["btn_secondary"],
            hover_color=THEME["btn_secondary_hover"],
            text_color=THEME["text"],
            command=self._browse_folder
        )
        self.browse_btn.grid(row=0, column=1)

        # Action Buttons (Anchored to bottom of right panel)
        action_stack = ctk.CTkFrame(control_card, fg_color="transparent")
        action_stack.grid(row=8, column=0, sticky="ew", padx=18, pady=(8, 12))
        action_stack.grid_columnconfigure(0, weight=1)

        self.download_btn = ctk.CTkButton(
            action_stack,
            text="⬇️ Start Download",
            font=ctk.CTkFont(family=FONT_FAMILY, size=14, weight="bold"),
            height=46,
            corner_radius=12,
            fg_color=THEME["success"],
            hover_color=THEME["success_hover"],
            text_color="#FFFFFF",
            command=self._start_download
        )
        self.download_btn.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        self.cancel_btn = ctk.CTkButton(
            action_stack,
            text="✖ Cancel Download",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            height=36,
            corner_radius=10,
            fg_color=THEME["btn_secondary"],
            hover_color=THEME["danger_hover"],
            text_color=THEME["text"],
            text_color_disabled=("#9CA3AF", "#6B7280"),
            state="disabled",
            command=self._cancel_download
        )
        self.cancel_btn.grid(row=1, column=0, sticky="ew")

        ctk.CTkLabel(
            control_card,
            text="Crafted by Mr. Dipendu Das",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=THEME["text_muted"]
        ).grid(row=9, column=0, pady=(0, 12))

        # ---------------------------------------------------------
        # VIEW 2: DEDICATED HISTORY LIBRARY
        # ---------------------------------------------------------
        self.history_view = ctk.CTkFrame(
            self.workspace_area,
            corner_radius=14,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"]
        )
        self.history_view.grid_columnconfigure(0, weight=1)
        self.history_view.grid_rowconfigure(1, weight=1)

        hist_top = ctk.CTkFrame(self.history_view, fg_color="transparent")
        hist_top.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 10))
        hist_top.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            hist_top,
            text="📜 Session Download History",
            font=ctk.CTkFont(family=FONT_FAMILY, size=17, weight="bold"),
            text_color=THEME["text"]
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            hist_top,
            text="Files downloaded during this session appear below for quick playback.",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text_muted"]
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.history_container = ctk.CTkScrollableFrame(
            self.history_view,
            fg_color="transparent"
        )
        self.history_container.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 14))
        self.history_container.grid_columnconfigure(0, weight=1)

        self.no_history_label = ctk.CTkLabel(
            self.history_container,
            text="No completed downloads yet in this session.\nSwitch to Downloader to fetch and save media.",
            text_color=THEME["text_muted"],
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, slant="italic"),
            justify="center"
        )
        self.no_history_label.pack(pady=60)

    def _switch_tab(self, tab: str):
        self._active_tab = tab
        if tab == "downloader":
            self.history_view.grid_forget()
            self.downloader_view.grid(row=1, column=0, sticky="nsew")
            self.nav_downloader_btn.configure(fg_color=THEME["pill_bg"], text_color=THEME["pill_text"])
            self.nav_history_btn.configure(fg_color="transparent", text_color=THEME["text_muted"])
        else:
            self.downloader_view.grid_forget()
            self.history_view.grid(row=1, column=0, sticky="nsew")
            self.nav_history_btn.configure(fg_color=THEME["pill_bg"], text_color=THEME["pill_text"])
            self.nav_downloader_btn.configure(fg_color="transparent", text_color=THEME["text_muted"])

    def _check_ffmpeg_status(self):
        ffmpeg_path = get_ffmpeg_path()
        if ffmpeg_path:
            self.ffmpeg_badge.configure(
                text="● FFmpeg Ready",
                fg_color=("#D1FAE5", "#064E3B"),
                text_color=("#065F46", "#6EE7B7")
            )
        else:
            self.ffmpeg_badge.configure(
                text="● FFmpeg Missing",
                fg_color=THEME["warning_bg"],
                text_color=THEME["warning_text"]
            )

    def _toggle_theme(self):
        mode = self.theme_switch.get()
        ctk.set_appearance_mode(mode)
        self.theme_switch.configure(text="Dark" if mode == "Dark" else "Light")

    def _paste_clipboard(self):
        try:
            clipboard_text = self.clipboard_get().strip()
            if clipboard_text:
                self.url_entry.delete(0, tk.END)
                self.url_entry.insert(0, clipboard_text)
                self._on_fetch_clicked()
        except Exception:
            pass

    def _browse_folder(self):
        folder = filedialog.askdirectory(initialdir=self.download_dir)
        if folder:
            self.download_dir = folder
            self.folder_entry.delete(0, tk.END)
            self.folder_entry.insert(0, folder)
            self.config["download_dir"] = folder
            save_config(self.config)

    def _on_mode_changed(self, choice: str):
        if "Audio" in choice:
            self.quality_menu.configure(
                values=["High Quality (320 kbps MP3)", "Standard Quality (192 kbps MP3)"]
            )
            self.quality_menu.set("High Quality (320 kbps MP3)")
        else:
            resolutions = ["Best Available", "1080p (Full HD)", "720p (HD)", "480p (SD)", "360p"]
            if self.current_info and self.current_info.get("available_resolutions"):
                detected = [f"{r}p" for r in self.current_info["available_resolutions"]]
                resolutions = ["Best Available"] + detected
            self.quality_menu.configure(values=resolutions)
            self.quality_menu.set("Best Available")

    def _on_fetch_clicked(self):
        raw_url = self.url_entry.get().strip()
        if not raw_url:
            show_modern_alert(self, "Missing URL", "Please enter or paste a valid video URL.", kind="warning")
            return

        # Auto-clean playlist params from single video links (e.g. youtu.be/ID?list=...)
        url = normalize_video_url(raw_url)
        if url != raw_url:
            self.url_entry.delete(0, tk.END)
            self.url_entry.insert(0, url)

        self.fetch_btn.configure(state="disabled", text="⏳ Analyzing...")
        self.fetch_status_label.configure(
            text="Extracting video details & streams from site...",
            text_color=THEME["primary"]
        )

        threading.Thread(target=self._fetch_info_worker, args=(url,), daemon=True).start()

    def _fetch_info_worker(self, url: str):
        try:
            info = self.downloader.fetch_info(url)
            self.after(0, lambda: self._apply_fetched_info(info))
        except Exception as e:
            err = str(e)
            self.after(0, lambda: self._apply_fetch_error(err))

    def _apply_fetched_info(self, info: Dict[str, Any]):
        self.current_info = info
        self.fetch_btn.configure(state="normal", text="🔍 Fetch")

        title = info.get("title", "Unknown Title")
        uploader = info.get("uploader", "Unknown Creator")
        duration_str = format_duration(info.get("duration", 0))
        site = info.get("extractor", "Web")

        if info.get("is_playlist"):
            count = info.get("count", 0)
            self.meta_title.configure(text=f"📂 Playlist: {title}")
            self.meta_channel.configure(text=f"Creator: {uploader}")
            self.meta_details.configure(text=f"Videos: {count} items  •  Total Duration: ~{duration_str}  •  Site: {site}")
            self.fetch_status_label.configure(
                text=f"✓ Playlist verified ({count} videos found)",
                text_color=THEME["success"]
            )
        else:
            views = f"{info.get('view_count', 0):,}" if info.get('view_count') else "N/A"
            self.meta_title.configure(text=title)
            self.meta_channel.configure(text=f"Channel / Creator: {uploader}")
            self.meta_details.configure(text=f"Duration: {duration_str}  •  Views: {views}  •  Site: {site}")
            self.fetch_status_label.configure(
                text="✓ Video stream verified and ready for download",
                text_color=THEME["success"]
            )

        # Update available resolutions in dropdown if in video mode
        if "Video" in self.mode_segmented.get():
            opts = ["Best Available"]
            if info.get("available_resolutions"):
                opts += [f"{r}p" for r in info["available_resolutions"]]
            else:
                opts += ["1080p", "720p", "480p", "360p"]
            self.quality_menu.configure(values=opts)
            self.quality_menu.set("Best Available")

        # Load thumbnail asynchronously
        thumb_url = info.get("thumbnail")
        if thumb_url:
            threading.Thread(target=self._load_thumbnail, args=(thumb_url,), daemon=True).start()

    def _load_thumbnail(self, url: str):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = resp.read()
                image = Image.open(io.BytesIO(data))
                image.thumbnail((320, 172))
                ctk_img = ctk.CTkImage(light_image=image, dark_image=image, size=image.size)
                self.after(0, lambda: self._apply_thumbnail(ctk_img))
        except Exception:
            pass

    def _apply_thumbnail(self, ctk_img: ctk.CTkImage):
        self.thumbnail_image = ctk_img
        self.thumb_label.configure(image=ctk_img, text="")

    def _apply_fetch_error(self, err_msg: str):
        self.fetch_btn.configure(state="normal", text="🔍 Fetch")
        
        # Translate technical errors into clear, friendly explanations
        lower_err = err_msg.lower()
        if "private video" in lower_err:
            friendly_explanation = (
                "🔒 Private Video\n\n"
                "The creator has set this video to Private on YouTube.\n"
                "Private videos cannot be viewed or downloaded without the owner's account permissions."
            )
        elif "video unavailable" in lower_err or "this video has been removed" in lower_err:
            friendly_explanation = (
                "❌ Video Unavailable\n\n"
                "This video has been removed, deleted, or made unavailable on the platform."
            )
        elif "sign in to confirm your age" in lower_err:
            friendly_explanation = (
                "🔞 Age-Restricted Content\n\n"
                "This video requires YouTube account login to verify age."
            )
        elif "georestricted" in lower_err or "not available in your country" in lower_err:
            friendly_explanation = (
                "🌍 Region Blocked\n\n"
                "This video is not available in your geographical region."
            )
        else:
            friendly_explanation = err_msg

        short_err = friendly_explanation.split("\n")[0]
        if len(short_err) > 80:
            short_err = short_err[:80] + "..."
        self.fetch_status_label.configure(
            text=f"⚠️ {short_err}",
            text_color=THEME["danger"]
        )
        show_modern_alert(self, "URL Error", f"Unable to fetch video information:\n\n{friendly_explanation}", kind="error")

    def _start_download(self):
        raw_url = self.url_entry.get().strip()
        if not raw_url:
            show_modern_alert(self, "Missing URL", "Please enter a URL to download.", kind="warning")
            return

        url = normalize_video_url(raw_url)

        target_dir = self.folder_entry.get().strip()
        if not target_dir:
            target_dir = self.download_dir
        os.makedirs(target_dir, exist_ok=True)
        if target_dir != self.download_dir:
            self.download_dir = target_dir
            self.config["download_dir"] = target_dir
            save_config(self.config)

        mode_choice = "audio" if "Audio" in self.mode_segmented.get() else "video"
        quality_choice = self.quality_menu.get()

        # Update UI states
        self.download_btn.configure(state="disabled", text="⏳ Downloading...")
        self.cancel_btn.configure(state="normal")
        self.fetch_btn.configure(state="disabled")
        self.open_file_btn.grid_remove()
        self.open_folder_btn.grid_remove()

        self.progress_bar.set(0)
        self.progress_bar.configure(progress_color=THEME["success"])
        self.percent_label.configure(text="0.0%", text_color=THEME["success"])
        self.stats_label.configure(text="Connecting to video source...")
        self.status_msg_label.configure(text="Starting download task...", text_color=THEME["text_muted"])

        threading.Thread(
            target=self.downloader.download,
            kwargs={
                "url": url,
                "output_dir": target_dir,
                "mode": mode_choice,
                "quality": quality_choice,
                "progress_callback": self._on_download_progress,
                "status_callback": self._on_download_status,
                "completion_callback": self._on_download_complete
            },
            daemon=True
        ).start()

    def _cancel_download(self):
        if self.downloader.is_downloading:
            self.cancel_btn.configure(state="disabled", text="Stopping...")
            self.status_msg_label.configure(text="Cancelling download...", text_color=THEME["warning"])
            self.downloader.cancel()

    def _on_download_progress(self, d: Dict[str, Any]):
        self.after(0, lambda: self._update_progress_ui(d))

    def _update_progress_ui(self, d: Dict[str, Any]):
        percent = d.get("percent", 0.0)
        self.progress_bar.set(percent / 100.0)
        self.percent_label.configure(text=f"{percent:.1f}%")

        if d.get("status") == "downloading":
            downloaded = format_bytes(d.get("downloaded_bytes", 0))
            total = format_bytes(d.get("total_bytes", 0))
            speed = f"{format_bytes(d.get('speed', 0))}/s"
            eta = f"{d.get('eta', 0)}s" if d.get('eta') else "--"
            info_dict = d.get("info_dict") or {}
            pl_idx = info_dict.get("playlist_index")
            pl_cnt = info_dict.get("n_entries") or info_dict.get("playlist_count")
            prefix = f"Item {pl_idx}/{pl_cnt}  •  " if pl_idx and pl_cnt else ""
            self.stats_label.configure(
                text=f"{prefix}{speed}  •  {downloaded}/{total}  •  ETA {eta}"
            )
        elif d.get("status") == "processing":
            self.stats_label.configure(text="Merging video/audio and converting format...")

    def _on_download_status(self, msg: str):
        self.after(0, lambda: self.status_msg_label.configure(text=msg, text_color=THEME["primary"]))

    def _on_download_complete(self, success: bool, message: str, file_path: Optional[str]):
        self.after(0, lambda: self._handle_complete_ui(success, message, file_path))

    def _handle_complete_ui(self, success: bool, message: str, file_path: Optional[str]):
        self.download_btn.configure(state="normal", text="⬇️ Start Download")
        self.cancel_btn.configure(state="disabled", text="✖ Cancel")
        self.fetch_btn.configure(state="normal")

        if success:
            self.progress_bar.set(1.0)
            self.progress_bar.configure(progress_color=THEME["success"])
            self.percent_label.configure(text="100%")
            self.status_msg_label.configure(text=f"✓ {message}", text_color=THEME["success"])
            self.stats_label.configure(text="Download and processing complete!")

            self.last_downloaded_file = file_path
            if file_path and os.path.exists(file_path):
                self.open_file_btn.grid()
                self.open_folder_btn.grid()
                self._add_to_history(file_path)
            else:
                self.open_folder_btn.grid()

            show_modern_alert(self, "Download Complete", f"Download finished successfully!\n\nSaved to: {file_path or self.folder_entry.get()}", kind="success")
        else:
            self.status_msg_label.configure(text=f"⚠️ {message}", text_color=THEME["danger"])
            if "cancelled" in message.lower():
                self.stats_label.configure(text="Download stopped by user.")
            else:
                self.stats_label.configure(text="An error occurred during download.")
                show_modern_alert(self, "Download Error", message, kind="error")

    def _add_to_history(self, file_path: str):
        if self.no_history_label.winfo_exists():
            self.no_history_label.pack_forget()

        self.history_items.append(file_path)
        self.nav_history_btn.configure(text=f"📜   History ({len(self.history_items)})")

        fname = os.path.basename(file_path)
        size_str = ""
        try:
            size_str = format_bytes(os.path.getsize(file_path))
        except Exception:
            pass

        item_frame = ctk.CTkFrame(
            self.history_container,
            fg_color=THEME["surface_alt"],
            border_width=1,
            border_color=THEME["border"],
            corner_radius=10
        )
        item_frame.pack(fill="x", pady=4)
        item_frame.grid_columnconfigure(0, weight=1)

        info_text = f"📄 {fname}"
        if size_str:
            info_text += f"  •  {size_str}"

        lbl = ctk.CTkLabel(
            item_frame,
            text=info_text,
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text"],
            anchor="w",
            wraplength=520,
            justify="left"
        )
        lbl.grid(row=0, column=0, sticky="w", padx=12, pady=10)

        btn_box = ctk.CTkFrame(item_frame, fg_color="transparent")
        btn_box.grid(row=0, column=1, padx=10, pady=6, sticky="e")

        play_btn = ctk.CTkButton(
            btn_box,
            text="▶ Play",
            width=72,
            height=28,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
            fg_color=THEME["primary"],
            hover_color=THEME["primary_hover"],
            text_color=THEME["primary_text"],
            command=lambda p=file_path: self._safe_open_file(p)
        )
        play_btn.pack(side="left", padx=4)

        dir_btn = ctk.CTkButton(
            btn_box,
            text="📂 Folder",
            width=78,
            height=28,
            corner_radius=8,
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
            fg_color=THEME["btn_secondary"],
            hover_color=THEME["btn_secondary_hover"],
            text_color=THEME["text"],
            command=lambda p=file_path: self._safe_open_folder(os.path.dirname(p))
        )
        dir_btn.pack(side="left", padx=4)

    def _safe_open_file(self, path: str):
        try:
            if os.path.exists(path):
                os.startfile(path)
            else:
                show_modern_alert(self, "File Missing", f"File could not be found:\n{path}", kind="warning")
        except Exception as e:
            show_modern_alert(self, "Error Opening File", str(e), kind="error")

    def _safe_open_folder(self, folder: str):
        try:
            if os.path.exists(folder):
                os.startfile(folder)
            else:
                show_modern_alert(self, "Folder Missing", f"Directory could not be found:\n{folder}", kind="warning")
        except Exception as e:
            show_modern_alert(self, "Error Opening Folder", str(e), kind="error")

    def _open_downloaded_file(self):
        if self.last_downloaded_file:
            self._safe_open_file(self.last_downloaded_file)

    def _open_download_folder(self):
        folder = self.folder_entry.get().strip() or self.download_dir
        self._safe_open_folder(folder)

    def _open_about_dialog(self):
        AboutDialog(self)

    def _open_update_dialog(self):
        CoreUpdaterDialog(self)

    def _refresh_dependencies_info(self):
        self._check_ffmpeg_status()

    def _start_app_update_check(self):
        """Checks GitHub Releases on every app launch without blocking UI."""
        threading.Thread(target=self._check_app_update_worker, daemon=True).start()

    def _check_app_update_worker(self):
        release = check_github_app_update()
        if release and not release.get("up_to_date"):
            self.after(0, lambda: self._show_app_update_alert(release))

    def _show_app_update_alert(self, release: Dict[str, Any]):
        self._pending_app_release = release
        latest_ver = release.get("version", "")
        self.update_banner_lbl.configure(
            text=f"🚀 App Update Available: Universal Video Downloader v{latest_ver} (current: v{APP_VERSION})"
        )
        self.banner_update_btn.configure(
            text="⬇ Install Update",
            command=lambda: self._open_app_update_dialog(release)
        )
        self.update_banner.grid(row=0, column=0, sticky="ew", pady=(0, 12))

    def _open_app_update_dialog(self, release: Dict[str, Any]):
        AppUpdateDialog(self, release)

    def _start_background_update_check(self):
        """Launches startup update inspection in a lightweight background thread."""
        threading.Thread(target=self._check_pypi_updates_worker, daemon=True).start()

    def _check_pypi_updates_worker(self):
        try:
            vers = get_installed_versions()
            current_ytdlp = vers.get("yt-dlp")
            latest_ytdlp = check_pypi_latest("yt-dlp")

            if latest_ytdlp and current_ytdlp and is_newer_version(latest_ytdlp, current_ytdlp):
                self.after(0, lambda: self._show_update_alert(latest_ytdlp, current_ytdlp))
        except Exception:
            pass

    def _show_update_alert(self, latest_ver: str, current_ver: str):
        self.update_btn.configure(
            text="🔥 Update Available!",
            fg_color=THEME["warning"],
            hover_color="#D97706",
            text_color="#111827"
        )
        if not getattr(self, "_pending_app_release", None):
            self.update_banner_lbl.configure(
                text=f"🔔 New yt-dlp release available: v{latest_ver} (current: v{current_ver})"
            )
            self.banner_update_btn.configure(
                text="⚡ Update",
                command=self._open_update_dialog
            )
            self.update_banner.grid(row=0, column=0, sticky="ew", pady=(0, 12))

    def _dismiss_update_banner(self):
        self.update_banner.grid_forget()

class AboutDialog(ctk.CTkToplevel):
    def __init__(self, parent: VideoDownloaderApp):
        super().__init__(parent)
        self.parent = parent
        self.title("About • Universal Video Downloader")
        self.geometry("580x630")
        self.minsize(520, 560)
        self.resizable(False, False)
        self.configure(fg_color=THEME["bg"])
        self.transient(parent)
        self.grab_set()

        self._checking_app_update = False
        self._build_ui()
        center_window(self, 580, 630, parent=parent)

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)

        # 1. Header Hero
        hero_frame = ctk.CTkFrame(self, fg_color="transparent")
        hero_frame.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 10))
        hero_frame.grid_columnconfigure(0, weight=1)

        logo_pill = ctk.CTkLabel(
            hero_frame,
            text="⚡",
            font=ctk.CTkFont(family=FONT_FAMILY, size=26, weight="bold"),
            fg_color=THEME["primary"],
            text_color="#FFFFFF",
            corner_radius=14,
            width=54,
            height=54
        )
        logo_pill.pack(pady=(0, 8))

        app_title = ctk.CTkLabel(
            hero_frame,
            text="Universal Video Downloader",
            font=ctk.CTkFont(family=FONT_FAMILY, size=20, weight="bold"),
            text_color=THEME["text"]
        )
        app_title.pack(pady=(0, 4))

        version_pill = ctk.CTkLabel(
            hero_frame,
            text=f"Version {APP_VERSION}  •  Standard Edition",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
            fg_color=THEME["pill_bg"],
            text_color=THEME["pill_text"],
            corner_radius=12,
            padx=14,
            pady=4
        )
        version_pill.pack(pady=2)

        # 2. Signature Developer Showcase Card
        dev_card = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["primary"]
        )
        dev_card.grid(row=1, column=0, sticky="ew", padx=24, pady=(6, 12))
        dev_card.grid_columnconfigure(0, weight=1)

        role_badge = ctk.CTkLabel(
            dev_card,
            text="★ LEAD ARCHITECT & DEVELOPER ★",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10, weight="bold"),
            text_color=THEME["primary"]
        )
        role_badge.pack(pady=(14, 2))

        dev_name = ctk.CTkLabel(
            dev_card,
            text="Mr. Dipendu Das",
            font=ctk.CTkFont(family=FONT_FAMILY, size=22, weight="bold"),
            text_color=THEME["text"]
        )
        dev_name.pack(pady=(0, 4))

        dev_tagline = ctk.CTkLabel(
            dev_card,
            text="“Architected with passion for speed, seamless UX, and reliable media extraction.”",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, slant="italic"),
            text_color=THEME["text_muted"],
            wraplength=460
        )
        dev_tagline.pack(pady=(0, 12))

        # Skill / Feature badges
        badge_frame = ctk.CTkFrame(dev_card, fg_color="transparent")
        badge_frame.pack(pady=(0, 14))

        badges = ["🚀 Clean Architecture", "⚡ High-Performance", "💎 Modern GUI"]
        for b in badges:
            b_lbl = ctk.CTkLabel(
                badge_frame,
                text=b,
                font=ctk.CTkFont(family=FONT_FAMILY, size=10, weight="bold"),
                fg_color=THEME["pill_bg"],
                text_color=THEME["pill_text"],
                corner_radius=8,
                padx=10,
                pady=3
            )
            b_lbl.pack(side="left", padx=4)

        # 3. Core Engine Credits Card
        tech_card = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"]
        )
        tech_card.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 12))
        tech_card.grid_columnconfigure(0, weight=1)

        tech_title = ctk.CTkLabel(
            tech_card,
            text="Built With Open Source Engines",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            text_color=THEME["text"]
        )
        tech_title.pack(anchor="w", padx=16, pady=(12, 6))

        techs = [
            ("yt-dlp", "Multi-platform extraction engine supporting 1,000+ video sites"),
            ("FFmpeg", "High-definition video multiplexer & MP3 audio encoder"),
            ("CustomTkinter", "Modern high-DPI responsive desktop interface framework"),
            ("Python", "Core runtime and asynchronous execution engine")
        ]
        for name, desc in techs:
            row_frame = ctk.CTkFrame(tech_card, fg_color="transparent")
            row_frame.pack(fill="x", padx=16, pady=2)
            lbl_n = ctk.CTkLabel(
                row_frame,
                text=f"• {name}",
                font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
                text_color=THEME["text"],
                width=110,
                anchor="w"
            )
            lbl_n.pack(side="left")
            lbl_d = ctk.CTkLabel(
                row_frame,
                text=desc,
                font=ctk.CTkFont(family=FONT_FAMILY, size=11),
                text_color=THEME["text_muted"],
                anchor="w"
            )
            lbl_d.pack(side="left")

        tech_spacer = ctk.CTkFrame(tech_card, height=8, fg_color="transparent")
        tech_spacer.pack()

        # 4. Bottom Footer with Copyright, Check Update & Close
        footer_frame = ctk.CTkFrame(self, fg_color="transparent")
        footer_frame.grid(row=3, column=0, sticky="ew", padx=24, pady=(4, 18))
        footer_frame.grid_columnconfigure(0, weight=1)

        copyright_lbl = ctk.CTkLabel(
            footer_frame,
            text="© 2026 Mr. Dipendu Das  •  All Rights Reserved",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=THEME["text_muted"]
        )
        copyright_lbl.grid(row=0, column=0, sticky="w")

        btn_group = ctk.CTkFrame(footer_frame, fg_color="transparent")
        btn_group.grid(row=0, column=1, sticky="e")

        self.check_app_update_btn = ctk.CTkButton(
            btn_group,
            text="🔄 Check for Update",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            width=155,
            height=34,
            corner_radius=10,
            fg_color=THEME["success"],
            hover_color=THEME["success_hover"],
            text_color="#FFFFFF",
            command=self._on_check_app_update_clicked
        )
        self.check_app_update_btn.pack(side="left", padx=(0, 8))

        close_btn = ctk.CTkButton(
            btn_group,
            text="Close",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            width=84,
            height=34,
            corner_radius=10,
            fg_color=THEME["primary"],
            hover_color=THEME["primary_hover"],
            command=self.destroy
        )
        close_btn.pack(side="left")

    def _on_check_app_update_clicked(self):
        if self._checking_app_update:
            return
        self._checking_app_update = True
        self.check_app_update_btn.configure(state="disabled", text="⏳ Checking...")
        threading.Thread(target=self._check_app_update_worker, daemon=True).start()

    def _check_app_update_worker(self):
        release = check_github_app_update()
        self.after(0, lambda: self._handle_app_update_result(release))

    def _handle_app_update_result(self, release: Optional[Dict[str, Any]]):
        self._checking_app_update = False
        self.check_app_update_btn.configure(state="normal", text="🔄 Check for Update")
        if release is None:
            show_modern_alert(
                self,
                "Update Check Failed",
                "Could not reach GitHub Releases.\nPlease check your internet connection and try again.",
                kind="error"
            )
        elif release.get("up_to_date"):
            show_modern_alert(
                self,
                "App is Up to Date",
                f"You are already running the latest version (v{APP_VERSION}).",
                kind="success"
            )
        else:
            parent_app = self.parent
            self.destroy()
            AppUpdateDialog(parent_app, release)


class AppUpdateDialog(ctk.CTkToplevel):
    """In-app GitHub release downloader & installer (no browser required)."""

    def __init__(self, parent: VideoDownloaderApp, release: Dict[str, Any]):
        super().__init__(parent)
        self.parent = parent
        self.release = release
        self._is_downloading = False
        self.title("App Update Available • Universal Video Downloader")
        self.geometry("560x440")
        self.minsize(500, 400)
        self.resizable(False, False)
        self.configure(fg_color=THEME["bg"])
        self.transient(parent)
        self.grab_set()

        self._build_ui()
        center_window(self, 560, 440, parent=parent)

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        latest_ver = self.release.get("version", "Latest")
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 10))
        header.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            header,
            text=f"🚀 Update Available: v{latest_ver}",
            font=ctk.CTkFont(family=FONT_FAMILY, size=18, weight="bold"),
            text_color=THEME["text"]
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            header,
            text=f"Installed: v{APP_VERSION}  →  New Release: v{latest_ver}",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text_muted"]
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        notes_card = ctk.CTkFrame(
            self,
            corner_radius=12,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"]
        )
        notes_card.grid(row=1, column=0, sticky="nsew", padx=24, pady=(0, 12))
        notes_card.grid_columnconfigure(0, weight=1)
        notes_card.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            notes_card,
            text="Release Notes",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            text_color=THEME["text"]
        ).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 4))

        notes_box = ctk.CTkTextbox(
            notes_card,
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            fg_color=THEME["surface_alt"],
            text_color=THEME["text_muted"],
            corner_radius=8,
            wrap="word"
        )
        notes_box.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        notes_text = (self.release.get("notes") or "Bug fixes, UI improvements, and performance enhancements.").strip()
        notes_box.insert("1.0", notes_text)
        notes_box.configure(state="disabled")

        prog_card = ctk.CTkFrame(
            self,
            corner_radius=12,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"]
        )
        prog_card.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 12))
        prog_card.grid_columnconfigure(0, weight=1)

        self.status_lbl = ctk.CTkLabel(
            prog_card,
            text=f"Ready to download {self.release.get('asset_name') or 'update'}",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
            text_color=THEME["text"],
            anchor="w"
        )
        self.status_lbl.grid(row=0, column=0, sticky="w", padx=14, pady=(10, 4))

        self.progress_bar = ctk.CTkProgressBar(
            prog_card,
            height=9,
            corner_radius=5,
            fg_color=THEME["border_strong"],
            progress_color=THEME["success"]
        )
        self.progress_bar.set(0)
        self.progress_bar.grid(row=1, column=0, sticky="ew", padx=14, pady=(0, 4))

        self.details_lbl = ctk.CTkLabel(
            prog_card,
            text="0.0%  •  Downloads directly inside the app",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=THEME["text_muted"],
            anchor="w"
        )
        self.details_lbl.grid(row=2, column=0, sticky="w", padx=14, pady=(0, 10))

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 16))
        btn_row.grid_columnconfigure(0, weight=1)

        self.install_btn = ctk.CTkButton(
            btn_row,
            text="⚡ Download & Install",
            height=36,
            width=170,
            corner_radius=10,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            fg_color=THEME["success"],
            hover_color=THEME["success_hover"],
            text_color="#FFFFFF",
            command=self._start_download
        )
        self.install_btn.pack(side="right", padx=(8, 0))

        self.cancel_btn = ctk.CTkButton(
            btn_row,
            text="Later",
            height=36,
            width=84,
            corner_radius=10,
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            fg_color=THEME["btn_secondary"],
            hover_color=THEME["btn_secondary_hover"],
            text_color=THEME["text"],
            command=self.destroy
        )
        self.cancel_btn.pack(side="right")

    def _start_download(self):
        if self._is_downloading:
            return
        asset_url = self.release.get("asset_url")
        asset_name = self.release.get("asset_name")
        if not asset_url or not asset_name:
            show_modern_alert(
                self,
                "No Package Attached",
                f"Release v{self.release.get('version')} does not have an installer (.exe) or portable (.zip) asset attached yet.",
                kind="warning"
            )
            return

        self._is_downloading = True
        self.install_btn.configure(state="disabled", text="⏳ Downloading...")
        self.cancel_btn.configure(state="disabled")
        threading.Thread(target=self._download_worker, args=(asset_url, asset_name), daemon=True).start()

    def _download_worker(self, url: str, filename: str):
        import tempfile
        import time
        import zipfile
        try:
            dest_path = os.path.join(tempfile.gettempdir(), filename)
            req = urllib.request.Request(url, headers={"User-Agent": f"UniversalVideoDownloader/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                total = int(resp.headers.get("content-length", 0)) or int(self.release.get("asset_size", 0))
                downloaded = 0
                start_t = time.time()
                with open(dest_path, "wb") as f:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        elapsed = max(0.01, time.time() - start_t)
                        speed = downloaded / elapsed
                        pct = (downloaded / total * 100.0) if total > 0 else 0.0
                        self.after(0, lambda p=pct, d=downloaded, t=total, s=speed: self._update_progress(p, d, t, s))

            self.after(0, lambda: self._apply_update(dest_path, filename))
        except Exception as e:
            err = str(e)
            self.after(0, lambda: self._on_download_error(err))

    def _update_progress(self, pct: float, downloaded: int, total: int, speed: float):
        self.progress_bar.set(min(1.0, pct / 100.0))
        self.status_lbl.configure(text="Downloading update package...")
        tot_str = format_bytes(total) if total > 0 else "--"
        self.details_lbl.configure(text=f"{pct:.1f}%  •  {format_bytes(downloaded)} / {tot_str}  •  {format_bytes(speed)}/s")

    def _on_download_error(self, err: str):
        self._is_downloading = False
        self.install_btn.configure(state="normal", text="⚡ Retry Download")
        self.cancel_btn.configure(state="normal")
        self.status_lbl.configure(text="Download failed", text_color=THEME["danger"])
        show_modern_alert(self, "Update Download Failed", f"Could not download update:\n{err}", kind="error")

    def _apply_update(self, dest_path: str, filename: str):
        import tempfile
        import zipfile
        self.progress_bar.set(1.0)
        self.status_lbl.configure(text="Installing update and restarting...", text_color=THEME["success"])

        if filename.lower().endswith(".exe"):
            try:
                subprocess.Popen([dest_path])
                self.parent.destroy()
                sys.exit(0)
            except Exception as e:
                self._on_download_error(str(e))
        elif filename.lower().endswith(".zip"):
            try:
                extract_dir = os.path.join(tempfile.gettempdir(), "uvd_update_extract")
                if os.path.exists(extract_dir):
                    import shutil
                    shutil.rmtree(extract_dir, ignore_errors=True)
                with zipfile.ZipFile(dest_path, "r") as zf:
                    zf.extractall(extract_dir)

                app_dir = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
                exe_name = os.path.basename(sys.executable) if getattr(sys, "frozen", False) else "app.py"
                bat_path = os.path.join(tempfile.gettempdir(), "uvd_apply_update.bat")
                launch_cmd = f'start "" "{os.path.join(app_dir, exe_name)}"' if getattr(sys, "frozen", False) else f'start "" "{sys.executable}" "{os.path.join(app_dir, "app.py")}"'
                bat_content = f"""@echo off
timeout /t 2 /nobreak >nul
xcopy /E /Y /I "{extract_dir}\\*" "{app_dir}\\" >nul
{launch_cmd}
del "%~f0"
"""
                with open(bat_path, "w", encoding="utf-8") as bf:
                    bf.write(bat_content)
                subprocess.Popen(["cmd", "/c", bat_path], creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                self.parent.destroy()
                sys.exit(0)
            except Exception as e:
                self._on_download_error(str(e))

class CoreUpdaterDialog(ctk.CTkToplevel):
    def __init__(self, parent: VideoDownloaderApp):
        super().__init__(parent)
        self.parent = parent
        self.title("Update Core Dependencies (yt-dlp & FFmpeg)")
        self.geometry("660x580")
        self.minsize(580, 500)
        self.configure(fg_color=THEME["bg"])
        self.transient(parent)
        self.grab_set()

        self._is_checking = False
        self._is_updating = False
        self._current_ytdlp_ver = None
        self._latest_ytdlp_ver = None

        self._build_ui()
        center_window(self, 660, 580, parent=parent)
        self._load_current_versions()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        # 1. Header Frame
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 10))
        header.grid_columnconfigure(0, weight=1)

        lbl_title = ctk.CTkLabel(
            header,
            text="🚀 Engine & Dependency Updater",
            font=ctk.CTkFont(family=FONT_FAMILY, size=18, weight="bold"),
            text_color=THEME["text"]
        )
        lbl_title.grid(row=0, column=0, sticky="w")

        lbl_desc = ctk.CTkLabel(
            header,
            text="Keeping yt-dlp and FFmpeg updated fixes signature errors, throttling, and broken downloads.",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text_muted"],
            justify="left"
        )
        lbl_desc.grid(row=1, column=0, sticky="w", pady=(4, 0))

        # 2. Installed Versions Info Card
        ver_card = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"]
        )
        ver_card.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 12))
        ver_card.grid_columnconfigure(1, weight=1)

        lbl_card_title = ctk.CTkLabel(
            ver_card,
            text="Installed Versions",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            text_color=THEME["text"]
        )
        lbl_card_title.grid(row=0, column=0, columnspan=2, sticky="w", padx=16, pady=(12, 6))

        self.lbl_ver_ytdlp = ctk.CTkLabel(
            ver_card,
            text="• yt-dlp: Detecting...",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text_muted"],
            anchor="w"
        )
        self.lbl_ver_ytdlp.grid(row=1, column=0, sticky="w", padx=16, pady=2)

        self.lbl_ver_ffmpeg = ctk.CTkLabel(
            ver_card,
            text="• FFmpeg: Detecting...",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text_muted"],
            anchor="w"
        )
        self.lbl_ver_ffmpeg.grid(row=2, column=0, sticky="w", padx=16, pady=(2, 12))

        # 3. Component Selection & Preferences Card
        sel_card = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"]
        )
        sel_card.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 12))
        sel_card.grid_columnconfigure(0, weight=1)

        lbl_sel = ctk.CTkLabel(
            sel_card,
            text="Engine Preferences",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            text_color=THEME["text"]
        )
        lbl_sel.grid(row=0, column=0, sticky="w", padx=16, pady=(12, 4))

        self.lbl_engine_info = ctk.CTkLabel(
            sel_card,
            text="• Core engines are managed locally in the 'core/' directory.",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text_muted"],
            anchor="w"
        )
        self.lbl_engine_info.grid(row=1, column=0, sticky="w", padx=16, pady=2)

        self.chk_startup = ctk.CTkCheckBox(
            sel_card,
            text="Check for core updates automatically at startup",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text"],
            fg_color=THEME["primary"],
            hover_color=THEME["primary_hover"],
            command=self._on_toggle_startup_check
        )
        if self.parent.config.get("check_updates_startup", True):
            self.chk_startup.select()
        else:
            self.chk_startup.deselect()
        self.chk_startup.grid(row=2, column=0, sticky="w", padx=16, pady=(6, 12))

        # 4. Live Log Console
        console_frame = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"]
        )
        console_frame.grid(row=3, column=0, sticky="nsew", padx=24, pady=(0, 12))
        console_frame.grid_columnconfigure(0, weight=1)
        console_frame.grid_rowconfigure(1, weight=1)

        lbl_console = ctk.CTkLabel(
            console_frame,
            text="Update Console",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            text_color=THEME["text"]
        )
        lbl_console.grid(row=0, column=0, sticky="w", padx=16, pady=(10, 4))

        self.log_textbox = ctk.CTkTextbox(
            console_frame,
            font=ctk.CTkFont(family="Consolas", size=10),
            fg_color=THEME["surface_alt"],
            text_color=THEME["text"],
            corner_radius=10,
            border_width=1,
            border_color=THEME["border"],
            wrap="word"
        )
        self.log_textbox.grid(row=1, column=0, sticky="nsew", padx=12, pady=(0, 12))
        self.log_textbox.insert("end", "Universal Video Downloader • Core Engine Manager\n")
        self.log_textbox.insert("end", "Click '⚡ Update Now' below to check for core updates.\n")
        self.log_textbox.insert("end", "• If your engine is already up to date, a confirmation popup will notify you.\n")
        self.log_textbox.insert("end", "• If a newer version is found, it will automatically download and install.\n")

        # 5. Bottom Action Bar
        action_bar = ctk.CTkFrame(self, fg_color="transparent")
        action_bar.grid(row=4, column=0, sticky="ew", padx=24, pady=(0, 18))
        action_bar.grid_columnconfigure(0, weight=1)

        self.status_lbl = ctk.CTkLabel(
            action_bar,
            text="Ready. Click '⚡ Update Now' to check for updates.",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text_muted"],
            anchor="w"
        )
        self.status_lbl.grid(row=0, column=0, sticky="w")

        btn_box = ctk.CTkFrame(action_bar, fg_color="transparent")
        btn_box.grid(row=0, column=1, sticky="e")

        self.btn_restart = ctk.CTkButton(
            btn_box,
            text="🔄 Restart App",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            width=116,
            height=34,
            corner_radius=10,
            fg_color=THEME["primary"],
            hover_color=THEME["primary_hover"],
            command=self._restart_app
        )
        # Hidden until success

        self.btn_update = ctk.CTkButton(
            btn_box,
            text="⚡ Update Now",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            width=155,
            height=34,
            corner_radius=10,
            fg_color=THEME["primary"],
            hover_color=THEME["primary_hover"],
            state="normal",
            command=self._on_update_now_clicked
        )
        self.btn_update.pack(side="left", padx=4)

        self.btn_close = ctk.CTkButton(
            btn_box,
            text="Close",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            width=80,
            height=34,
            corner_radius=10,
            fg_color=THEME["btn_secondary"],
            hover_color=THEME["btn_secondary_hover"],
            text_color=THEME["text"],
            command=self.destroy
        )
        self.btn_close.pack(side="left", padx=(4, 0))

    def _load_current_versions(self):
        vers = get_installed_versions()
        self.lbl_ver_ytdlp.configure(text=f"• yt-dlp: {vers.get('yt-dlp', 'Not installed')}")
        self.lbl_ver_ffmpeg.configure(text=f"• FFmpeg: {vers.get('imageio-ffmpeg', 'Not installed')}")

    def _on_update_now_clicked(self):
        if self._is_checking or self._is_updating:
            return

        self._is_checking = True
        self.btn_update.configure(state="disabled", text="⏳ Checking...", fg_color=("gray75", "gray30"))
        self.status_lbl.configure(text="🔍 Connecting to PyPI to inspect latest releases...", text_color="#3a86ff")

        self.log_textbox.delete("1.0", "end")
        self.log_textbox.insert("end", "Checking online repositories for core updates...\n")

        threading.Thread(target=self._check_and_update_worker, daemon=True).start()

    def _check_and_update_worker(self):
        vers = get_installed_versions()
        current_ver = vers.get("yt-dlp", "Not installed")
        latest_ver = check_pypi_latest("yt-dlp")

        if not latest_ver:
            self.after(0, lambda: self._on_check_failed(current_ver))
            return

        is_newer = is_newer_version(latest_ver, current_ver)

        if not is_newer:
            # ALREADY UP TO DATE -> Show already updated and trigger popup
            self.after(0, lambda: self._on_already_up_to_date(current_ver, latest_ver))
        else:
            # NEW VERSION FOUND -> Download immediately and show complete when done
            self.after(0, lambda: self._on_start_download(current_ver, latest_ver))

    def _on_check_failed(self, current_ver: str):
        self._is_checking = False
        self.status_lbl.configure(text="⚠️ Unable to connect to PyPI to verify updates.", text_color=THEME["danger"])
        self.btn_update.configure(state="normal", text="⚡ Update Now", fg_color=THEME["primary"], hover_color=THEME["primary_hover"])
        self._append_log("Could not retrieve latest release info from PyPI.\nPlease verify your internet connection.\n")
        show_modern_alert(
            self,
            "Connection Error",
            "Unable to connect to PyPI to check for updates.\nPlease check your internet connection and try again.",
            kind="error"
        )

    def _on_already_up_to_date(self, current_ver: str, latest_ver: str):
        self._is_checking = False
        self._current_ytdlp_ver = current_ver
        self._latest_ytdlp_ver = latest_ver

        self.status_lbl.configure(
            text=f"✓ Already Up to Date! (v{current_ver})",
            text_color=THEME["success"]
        )
        self.btn_update.configure(
            state="normal",
            text="✓ Already Updated",
            fg_color=THEME["success"],
            hover_color=THEME["success_hover"]
        )
        self._append_log(f"Installed yt-dlp version: v{current_ver}\n")
        self._append_log(f"Latest release on PyPI:   v{latest_ver}\n")
        self._append_log("=" * 55 + "\n")
        self._append_log(f"✓ Already up to date! yt-dlp is running the latest available version (v{current_ver}).\nNo download is needed.\n")

        self.parent.update_btn.configure(text="✓ Up to Date", fg_color=THEME["success"], hover_color=THEME["success_hover"], text_color="#FFFFFF")
        self.parent._dismiss_update_banner()

        show_modern_alert(
            self,
            "Already Up to Date",
            f"yt-dlp is already at the latest version (v{current_ver})!\n\nNo download is needed.",
            kind="success"
        )

    def _on_start_download(self, current_ver: str, latest_ver: str):
        self._is_checking = False
        self._is_updating = True
        self._current_ytdlp_ver = current_ver
        self._latest_ytdlp_ver = latest_ver

        self.status_lbl.configure(
            text=f"🔥 New version v{latest_ver} found! Downloading update...",
            text_color="#fd7e14"
        )
        self.btn_update.configure(
            state="disabled",
            text="⏳ Downloading...",
            fg_color=("gray75", "gray30")
        )
        self.btn_close.configure(state="disabled")

        self._append_log(f"Installed yt-dlp version: v{current_ver}\n")
        self._append_log(f"Latest release on PyPI:   v{latest_ver}\n")
        self._append_log("=" * 55 + "\n")
        self._append_log(f"🔥 New version found: v{latest_ver}!\nDownloading and installing core updates now...\n")

        threading.Thread(target=self._download_worker, daemon=True).start()

    def _download_worker(self):
        def on_status(msg):
            self.after(0, lambda: (self.status_lbl.configure(text=msg), self._append_log(msg + "\n")))

        def on_prog(pct, details):
            self.after(0, lambda: self._append_log(f"{details}\n"))

        success, err = install_dependencies(force_ytdlp=True, status_callback=on_status, progress_callback=on_prog)
        self.after(0, lambda: self._on_download_finished(success, err))

    def _on_download_finished(self, success: bool, err: str):
        self._is_updating = False
        self.btn_close.configure(state="normal")

        if success:
            self._load_current_versions()
            new_ver = self._latest_ytdlp_ver or "Latest"
            self.status_lbl.configure(text=f"✓ Download Complete! (v{new_ver} ready)", text_color=THEME["success"])
            self.btn_update.configure(state="disabled", text="✓ Download Complete", fg_color=THEME["success"])
            self.btn_restart.pack(side="left", padx=4)
            self.parent._dismiss_update_banner()
            self.parent.update_btn.configure(
                text="✓ Up to Date",
                fg_color=THEME["success"],
                hover_color=THEME["success_hover"],
                text_color="#FFFFFF"
            )
            self.parent._refresh_dependencies_info()
            self._append_log("\n" + "=" * 55 + f"\n✓ DOWNLOAD COMPLETE! Successfully updated to v{new_ver}.\nClick 'Restart App' to apply changes.\n")

            show_modern_alert(
                self,
                "Download Complete",
                f"Download complete!\n\nyt-dlp has been updated to v{new_ver}.\n\nPlease click 'Restart App' to apply the update.",
                kind="success"
            )
        else:
            self.status_lbl.configure(text="⚠️ Update failed", text_color=THEME["danger"])
            self.btn_update.configure(state="normal", text="⚡ Retry Download", fg_color=THEME["primary"], hover_color=THEME["primary_hover"])
            self._append_log(f"\n⚠️ Update failed: {err}\nPlease check your connection and retry.\n")
            show_modern_alert(
                self,
                "Update Failed",
                f"Failed to download update:\n{err}\n\nPlease check your internet connection and try again.",
                kind="error"
            )

    def _append_log(self, text: str):
        self.log_textbox.insert("end", text)
        self.log_textbox.see("end")

    def _on_toggle_startup_check(self):
        enabled = bool(self.chk_startup.get())
        self.parent.config["check_updates_startup"] = enabled
        save_config(self.parent.config)

    def _restart_app(self):
        try:
            subprocess.Popen([sys.executable] + sys.argv)
            self.parent.destroy()
            sys.exit(0)
        except Exception as e:
            show_modern_alert(
                self,
                "Restart Failed",
                f"Could not restart automatically:\n{e}\n\nPlease close and re-open the app.",
                kind="error"
            )

class DependencySetupApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Universal Video Downloader • First-Time Setup")
        self.geometry("600x480")
        self.minsize(560, 440)
        self.resizable(False, False)
        self.configure(fg_color=THEME["bg"])

        self.is_successful = False
        self._is_installing = False

        self._build_ui()
        center_window(self, 600, 480)
        # Auto-trigger install after 800ms
        self.after(800, self._start_install)

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)

        # Header Hero
        hero = ctk.CTkFrame(self, fg_color="transparent")
        hero.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 8))
        hero.grid_columnconfigure(0, weight=1)

        lbl_logo = ctk.CTkLabel(
            hero,
            text="⚡",
            font=ctk.CTkFont(family=FONT_FAMILY, size=24, weight="bold"),
            fg_color=THEME["primary"],
            text_color="#FFFFFF",
            corner_radius=12,
            width=48,
            height=48
        )
        lbl_logo.pack(pady=(0, 6))

        lbl_title = ctk.CTkLabel(
            hero,
            text="Universal Video Downloader",
            font=ctk.CTkFont(family=FONT_FAMILY, size=18, weight="bold"),
            text_color=THEME["text"]
        )
        lbl_title.pack(pady=(2, 2))

        lbl_badge = ctk.CTkLabel(
            hero,
            text="First-Time Setup  •  Core Engines Installation",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"),
            fg_color=THEME["pill_bg"],
            text_color=THEME["pill_text"],
            corner_radius=12,
            padx=14,
            pady=4
        )
        lbl_badge.pack(pady=4)

        # Explanatory Card
        info_card = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"]
        )
        info_card.grid(row=1, column=0, sticky="ew", padx=24, pady=(6, 12))
        info_card.grid_columnconfigure(0, weight=1)

        lbl_info_title = ctk.CTkLabel(
            info_card,
            text="📦 Downloading Required Engines",
            font=ctk.CTkFont(family=FONT_FAMILY, size=13, weight="bold"),
            text_color=THEME["text"]
        )
        lbl_info_title.pack(anchor="w", padx=16, pady=(12, 4))

        lbl_desc = ctk.CTkLabel(
            info_card,
            text="To keep the application package lightweight, the two essential media engines are automatically downloaded directly to this computer now on first startup:",
            font=ctk.CTkFont(family=FONT_FAMILY, size=11),
            text_color=THEME["text_muted"],
            wraplength=510,
            justify="left"
        )
        lbl_desc.pack(anchor="w", padx=16, pady=(0, 8))

        bullets = [
            ("• yt-dlp (~3 MB):", "High-speed extractor for YouTube, TikTok, Instagram & 1000+ sites"),
            ("• FFmpeg (~38 MB):", "Multiplexes 1080p/4K separate video/audio streams and converts MP3s")
        ]
        for name, desc in bullets:
            row = ctk.CTkFrame(info_card, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=2)
            ctk.CTkLabel(row, text=name, font=ctk.CTkFont(family=FONT_FAMILY, size=11, weight="bold"), text_color=THEME["text"], width=128, anchor="w").pack(side="left")
            ctk.CTkLabel(row, text=desc, font=ctk.CTkFont(family=FONT_FAMILY, size=11), text_color=THEME["text_muted"], anchor="w").pack(side="left")

        note_lbl = ctk.CTkLabel(
            info_card,
            text="✨ Note: This download only runs once. All future startups will launch immediately without this setup.",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10, slant="italic"),
            text_color=THEME["success"],
            wraplength=510,
            justify="left"
        )
        note_lbl.pack(anchor="w", padx=16, pady=(8, 12))

        # Progress Section
        prog_card = ctk.CTkFrame(
            self,
            corner_radius=14,
            fg_color=THEME["surface"],
            border_width=1,
            border_color=THEME["border"]
        )
        prog_card.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 14))
        prog_card.grid_columnconfigure(0, weight=1)

        self.status_lbl = ctk.CTkLabel(
            prog_card,
            text="Connecting to download servers...",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            text_color=THEME["text"],
            anchor="w"
        )
        self.status_lbl.grid(row=0, column=0, sticky="w", padx=16, pady=(12, 6))

        self.progress_bar = ctk.CTkProgressBar(
            prog_card,
            height=10,
            corner_radius=5,
            fg_color=THEME["surface_alt"],
            progress_color=THEME["primary"]
        )
        self.progress_bar.set(0.0)
        self.progress_bar.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 6))

        self.details_lbl = ctk.CTkLabel(
            prog_card,
            text="Preparing environment...",
            font=ctk.CTkFont(family=FONT_FAMILY, size=10),
            text_color=THEME["text_muted"],
            anchor="w"
        )
        self.details_lbl.grid(row=2, column=0, sticky="w", padx=16, pady=(0, 12))

        # Action Buttons
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 18))
        btn_frame.grid_columnconfigure(0, weight=1)

        self.btn_action = ctk.CTkButton(
            btn_frame,
            text="⚡ Start Download",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            height=36,
            corner_radius=10,
            fg_color=THEME["primary"],
            hover_color=THEME["primary_hover"],
            command=self._start_install
        )
        self.btn_action.pack(side="right", padx=(8, 0))

        self.btn_exit = ctk.CTkButton(
            btn_frame,
            text="Cancel",
            font=ctk.CTkFont(family=FONT_FAMILY, size=12, weight="bold"),
            width=86,
            height=36,
            corner_radius=10,
            fg_color=THEME["btn_secondary"],
            hover_color=THEME["btn_secondary_hover"],
            text_color=THEME["text"],
            command=self.destroy
        )
        self.btn_exit.pack(side="right")

    def _start_install(self):
        if self._is_installing:
            return
        self._is_installing = True
        self.btn_action.configure(state="disabled", text="⏳ Installing...")
        self.btn_exit.configure(state="disabled")

        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self):
        def on_status(msg):
            self.after(0, lambda: self.status_lbl.configure(text=msg))

        def on_progress(pct, details):
            self.after(0, lambda: self._update_progress(pct, details))

        success, err = install_dependencies(status_callback=on_status, progress_callback=on_progress)
        self.after(0, lambda: self._on_finish(success, err))

    def _update_progress(self, pct, details):
        self.progress_bar.set(pct / 100.0)
        self.details_lbl.configure(text=details)

    def _on_finish(self, success, err):
        self._is_installing = False
        if success:
            self.is_successful = True
            self.progress_bar.set(1.0)
            self.status_lbl.configure(text="✓ Setup complete! Launching Downloader...", text_color="#198754")
            self.details_lbl.configure(text="All components ready.")
            self.btn_action.configure(text="✓ Ready", state="normal")
            self.after(1000, self.destroy)
        else:
            self.btn_action.configure(state="normal", text="⚡ Retry")
            self.btn_exit.configure(state="normal")
            self.status_lbl.configure(text=f"⚠️ Setup failed: {err}", text_color=THEME["danger"])
            show_modern_alert(
                self,
                "Setup Error",
                f"Failed to download components:\n\n{err}\n\nPlease check your internet connection and click Retry.",
                kind="error"
            )

def main():
    ensure_core_in_sys_path()
    if are_dependencies_ready():
        # From second startup: dependencies found, skip download popup completely!
        app = VideoDownloaderApp()
        app.mainloop()
    else:
        # First startup: dependencies not found, show setup popup
        setup = DependencySetupApp()
        setup.mainloop()
        if setup.is_successful:
            # Once installed, launch main app directly!
            app = VideoDownloaderApp()
            app.mainloop()

if __name__ == "__main__":
    main()
