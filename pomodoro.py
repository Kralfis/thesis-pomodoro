import calendar
import csv
import html
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from tkinter import font as tkfont
from tkinter import messagebox
from xml.sax.saxutils import escape as xml_escape

try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    HAS_WINSOUND = False

try:
    from PIL import Image, ImageDraw, ImageTk
    HAS_PIL = True
except ImportError:
    HAS_PIL = False


def enable_high_dpi():
    """Enable native Per-Monitor DPI rendering and taskbar AppID on Windows."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ThesisPomodoro.App.1")
        except Exception:
            pass
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:
                ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


# PyInstaller-safe directories:
# BASE_DIR stays right beside the .exe/.py for writable study logs & wallpapers.
# RESOURCE_DIR points to bundled read-only assets (like app.ico).
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
    RESOURCE_DIR = getattr(sys, "_MEIPASS", BASE_DIR)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    RESOURCE_DIR = BASE_DIR

LOG_FILE = os.path.join(BASE_DIR, "thesis_study_log.csv")
PLANNER_FILE = os.path.join(BASE_DIR, "thesis_planner.json")
CONFIG_FILE = os.path.join(BASE_DIR, "thesis_config.json")
WALLPAPER_DIR = os.path.join(BASE_DIR, "wallpapers")
CUSTOM_WP_DIR = os.path.join(WALLPAPER_DIR, "custom")

DEFAULT_CONFIG = {
    "work_minutes": 45,
    "short_break_minutes": 10,
    "long_break_minutes": 25,
    "cycles_before_long_break": 4,
    "daily_goal_blocks": 5,
    "weekly_goal_blocks": 25,
    "monthly_goal_blocks": 100,
    "thesis_goal_hours": 250,
    "clock_style": "dial_time",      # "dial_time", "dial_pure", "digital"
    "wallpaper_source": "wikimedia",  # "wikimedia", "local", "none"
    "wallpaper_dim_percent": 54,
    "wallpaper_index": 0,
    "sound_enabled": True,
    "notifications_enabled": True,
    "auto_start_breaks": False,
    "auto_start_focus": False,
    "has_seen_intro": False,
}

MILESTONES = [
    (3, "3d Spark"),
    (7, "7d Momentum"),
    (14, "14d Habit"),
    (30, "30d Deep Flow"),
    (60, "60d Relentless"),
    (100, "100d Thesis Master"),
]

MISSION_PALETTE = [
    ("Sky", "#BBDAFF"),
    ("Mint", "#D1F1A9"),
    ("Gold", "#FFEEAD"),
    ("Cyan", "#99FFFF"),
    ("Coral", "#FF9DA4"),
    ("Lavender", "#EBBBFF"),
]

# --- Theme (Tomorrow Night Blue — High-Contrast Crisp Edition) ---
BG = "#001F47"
SURFACE = "#002A5E"
SURFACE_ALT = "#003474"
BORDER = "#1557AB"
FG = "#F4F8FF"
MUTED = "#8CA3D1"
ACCENT_WORK = "#BBDAFF"
ACCENT_BREAK = "#D1F1A9"
ACCENT_LONG = "#99FFFF"
ACCENT_WARN = "#FFEEAD"
ACCENT_DANGER = "#FF9DA4"
BTN = "#003B82"
BTN_HOVER = "#0B4FA3"
HEAT_COLORS = ["#00224D", "#124E89", "#2874B8", "#5FA8E6", "#BBDAFF"]
NOTE_PLACEHOLDER = "Session note (what did you prove, write, or read?)..."
WIKI_UA = "ThesisPomodoroDesktop/2.0 (https://commons.wikimedia.org; local-study-timer)"


def hex_to_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def format_duration(total_minutes: int) -> str:
    hours, mins = divmod(max(0, int(total_minutes)), 60)
    if hours > 0:
        return f"{hours}h {mins:02d}m"
    return f"{mins}m"


def format_pct(current: float, target: float) -> str:
    if target <= 0:
        return "0%"
    pct = (current / target) * 100.0
    if pct >= 100:
        return f"{int(round(pct))}%"
    return f"{pct:.0f}%" if pct >= 10 else f"{pct:.1f}%"


def get_week_key(d: date) -> str:
    iso = d.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def atomic_write_json(path: str, payload: dict):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    os.replace(tmp, path)


def clean_html_text(raw: str, max_len: int = 86) -> str:
    txt = re.sub(r"<[^>]+>", "", raw or "")
    txt = html.unescape(txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    if len(txt) > max_len:
        txt = txt[: max_len - 1].rstrip() + "…"
    return txt


def send_desktop_notification(title: str, message: str):
    """Send a native Windows toast notification via PowerShell (zero dependencies)."""
    if sys.platform != "win32":
        return

    safe_title = xml_escape(title).replace("'", "''")
    safe_msg = xml_escape(message).replace("'", "''")

    ps_script = f"""
    [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
    [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null
    $xmlStr = @'
    <toast>
        <visual>
            <binding template="ToastText02">
                <text id="1">{safe_title}</text>
                <text id="2">{safe_msg}</text>
            </binding>
        </visual>
    </toast>
'@
    $xml = New-Object Windows.Data.Xml.Dom.XmlDocument
    $xml.LoadXml($xmlStr)
    $toast = [Windows.UI.Notifications.ToastNotification]::new($xml)
    $appId = '{{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}}\\WindowsPowerShell\\v1.0\\powershell.exe'
    [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
    """
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except Exception:
        pass


def fetch_wikimedia_wallpaper(idx: int = 0) -> tuple[str | None, str]:
    """
    Fetch Wikimedia Commons Picture of the Day (2560px high-res) and cache locally.
    idx=0 is today, idx=1..13 are previous days. Falls back gracefully if offline.
    """
    os.makedirs(WALLPAPER_DIR, exist_ok=True)
    idx = max(0, min(13, int(idx)))
    headers = {"User-Agent": WIKI_UA}

    for offset in range(idx, idx + 4):
        target_day = (date.today() - timedelta(days=offset)).isoformat()
        img_path = os.path.join(WALLPAPER_DIR, f"wiki_{target_day}.jpg")
        meta_path = os.path.join(WALLPAPER_DIR, f"wiki_{target_day}.json")

        if os.path.isfile(img_path) and os.path.getsize(img_path) > 10_000:
            caption = ""
            if os.path.isfile(meta_path):
                try:
                    with open(meta_path, "r", encoding="utf-8") as f:
                        caption = json.load(f).get("caption", "")
                except Exception:
                    pass
            return img_path, caption

        try:
            tpl_q = urllib.parse.urlencode({
                "action": "expandtemplates",
                "text": f"{{{{Potd/{target_day}}}}}",
                "prop": "wikitext",
                "format": "json",
            })
            req1 = urllib.request.Request(f"https://commons.wikimedia.org/w/api.php?{tpl_q}", headers=headers)
            with urllib.request.urlopen(req1, timeout=10) as r1:
                d1 = json.loads(r1.read().decode("utf-8"))

            filename = (d1.get("expandtemplates", {}).get("wikitext") or "").strip()
            if not filename or "Potd/" in filename or "{{" in filename:
                continue

            info_q = urllib.parse.urlencode({
                "action": "query",
                "titles": f"File:{filename}",
                "prop": "imageinfo",
                "iiprop": "url|mime|extmetadata",
                "iiurlwidth": "2560",
                "format": "json",
            })
            req2 = urllib.request.Request(f"https://commons.wikimedia.org/w/api.php?{info_q}", headers=headers)
            with urllib.request.urlopen(req2, timeout=10) as r2:
                d2 = json.loads(r2.read().decode("utf-8"))

            pages = d2.get("query", {}).get("pages", {})
            page = next(iter(pages.values()), {})
            ii_list = page.get("imageinfo", [])
            if not ii_list:
                continue
            ii = ii_list[0]
            mime = (ii.get("mime") or "").lower()
            if mime.startswith("video/") or mime.startswith("audio/"):
                continue

            img_url = ii.get("thumburl") or ii.get("url")
            if not img_url:
                continue

            meta = ii.get("extmetadata", {})
            raw_cap = (
                meta.get("ImageDescription", {}).get("value")
                or meta.get("ObjectName", {}).get("value")
                or os.path.splitext(filename)[0].replace("_", " ")
            )
            caption = clean_html_text(raw_cap, max_len=84)

            req3 = urllib.request.Request(img_url, headers=headers)
            with urllib.request.urlopen(req3, timeout=20) as r3:
                img_bytes = r3.read()

            if len(img_bytes) > 10_000:
                tmp = f"{img_path}.tmp"
                with open(tmp, "wb") as f:
                    f.write(img_bytes)
                os.replace(tmp, img_path)
                atomic_write_json(meta_path, {"caption": caption, "date": target_day, "file": filename})
                return img_path, caption
        except Exception:
            continue

    try:
        cached = sorted(f for f in os.listdir(WALLPAPER_DIR) if f.startswith("wiki_") and f.endswith(".jpg"))
        if cached:
            latest = os.path.join(WALLPAPER_DIR, cached[-1])
            latest_meta = latest[:-4] + ".json"
            caption = ""
            if os.path.isfile(latest_meta):
                with open(latest_meta, "r", encoding="utf-8") as f:
                    caption = json.load(f).get("caption", "")
            return latest, caption
    except Exception:
        pass
    return None, ""


def fetch_local_wallpaper(idx: int = 0) -> tuple[str | None, str]:
    """Rotate daily through user-provided images placed in wallpapers/custom/."""
    os.makedirs(CUSTOM_WP_DIR, exist_ok=True)
    exts = (".jpg", ".jpeg", ".png", ".webp", ".bmp")
    files = sorted(f for f in os.listdir(CUSTOM_WP_DIR) if f.lower().endswith(exts))
    if not files:
        return None, "Drop photos into wallpapers/custom/"
    pick = (date.today().toordinal() + int(idx)) % len(files)
    chosen = files[pick]
    return os.path.join(CUSTOM_WP_DIR, chosen), os.path.splitext(chosen)[0].replace("_", " ")


def render_wallpaper_ps_fallback(img_path: str, tw: int, th: int, dim_pct: int) -> str | None:
    """Zero-dependency Windows fallback using .NET System.Drawing."""
    if sys.platform != "win32":
        return None
    out_png = os.path.join(WALLPAPER_DIR, f"_rendered_{tw}x{th}_{dim_pct}.png")
    alpha = max(30, min(235, int(round((dim_pct / 100.0) * 255))))
    safe_in = img_path.replace("'", "''")
    safe_out = out_png.replace("'", "''")

    ps = f"""
    Add-Type -AssemblyName System.Drawing
    $src = [System.Drawing.Image]::FromFile('{safe_in}')
    $dst = New-Object System.Drawing.Bitmap({tw}, {th})
    $g = [System.Drawing.Graphics]::FromImage($dst)
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $scale = [Math]::Max({tw} / $src.Width, {th} / $src.Height)
    $sw = [float]({tw} / $scale); $sh = [float]({th} / $scale)
    $sx = [float](($src.Width - $sw) / 2.0); $sy = [float](($src.Height - $sh) / 2.0)
    $g.DrawImage($src, (New-Object System.Drawing.RectangleF(0, 0, [float]{tw}, [float]{th})), (New-Object System.Drawing.RectangleF($sx, $sy, $sw, $sh)), [System.Drawing.GraphicsUnit]::Pixel)
    $brush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb({alpha}, 0, 20, 48))
    $g.FillRectangle($brush, 0, 0, {tw}, {th})
    $dst.Save('{safe_out}', [System.Drawing.Imaging.ImageFormat]::Png)
    $brush.Dispose(); $g.Dispose(); $dst.Dispose(); $src.Dispose()
    """
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if res.returncode == 0 and os.path.isfile(out_png):
            return out_png
    except Exception:
        pass
    return None


def render_hi_res_dial_image(diameter: int, progress: float, accent_hex: str, is_running: bool):
    """
    Render a 2x supersampled anti-aliased sweeping turning clock dial with Pillow.
    Returns a transparent RGBA PhotoImage ready to composite directly over wallpaper.
    """
    if not HAS_PIL or diameter < 60:
        return None

    ss = 2
    size = diameter * ss
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    cx = cy = size / 2.0
    pad = 12 * ss
    r_outer = (size / 2.0) - pad
    r_track = r_outer - 10 * ss
    r_ticks_out = r_track - 14 * ss

    accent_rgba = hex_to_rgba(accent_hex, 255)
    accent_soft = hex_to_rgba(accent_hex, 58)
    glass_fill = (0, 22, 52, 178)
    glass_rim = (187, 218, 255, 72)
    track_bg = (140, 163, 209, 52)
    tick_major = (244, 248, 255, 215)
    tick_minor = (140, 163, 209, 105)

    draw.ellipse(
        [cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer],
        fill=glass_fill,
        outline=glass_rim,
        width=max(2, int(1.5 * ss)),
    )

    ring_w = max(6, int(diameter * 0.032) * ss)
    track_box = [cx - r_track, cy - r_track, cx + r_track, cy + r_track]
    draw.ellipse(track_box, outline=track_bg, width=ring_w)

    pct = max(0.0, min(1.0, progress))
    sweep_deg = pct * 360.0
    if sweep_deg >= 0.4:
        pie_r = r_track - ring_w / 2.0
        pie_box = [cx - pie_r, cy - pie_r, cx + pie_r, cy + pie_r]
        if sweep_deg >= 359.6:
            draw.ellipse(pie_box, fill=accent_soft)
            draw.ellipse(track_box, outline=accent_rgba, width=ring_w)
        else:
            draw.pieslice(pie_box, start=-90.0, end=-90.0 + sweep_deg, fill=accent_soft)
            draw.arc(track_box, start=-90.0, end=-90.0 + sweep_deg, fill=accent_rgba, width=ring_w)

            cap_r = ring_w / 2.0 - 0.5
            for deg in (-90.0, -90.0 + sweep_deg):
                rad = math.radians(deg)
                ex = cx + (r_track - ring_w / 2.0 + 0.5) * math.cos(rad)
                ey = cy + (r_track - ring_w / 2.0 + 0.5) * math.sin(rad)
                draw.ellipse([ex - cap_r, ey - cap_r, ex + cap_r, ey + cap_r], fill=accent_rgba)

    for i in range(60):
        ang = math.radians(i * 6.0 - 90.0)
        is_cardinal = (i % 15 == 0)
        is_major = (i % 5 == 0)
        t_len = (13 if is_cardinal else (9 if is_major else 4.5)) * ss
        t_w = max(2, int((2.4 if is_cardinal else (1.7 if is_major else 1.0)) * ss))
        t_col = accent_rgba if is_cardinal else (tick_major if is_major else tick_minor)

        x1 = cx + r_ticks_out * math.cos(ang)
        y1 = cy + r_ticks_out * math.sin(ang)
        x2 = cx + (r_ticks_out - t_len) * math.cos(ang)
        y2 = cy + (r_ticks_out - t_len) * math.sin(ang)
        draw.line([(x1, y1), (x2, y2)], fill=t_col, width=t_w)

    theta = -math.pi / 2.0 + pct * 2.0 * math.pi
    hand_len = r_ticks_out - 14 * ss
    tail_len = 20 * ss
    hx = cx + hand_len * math.cos(theta)
    hy = cy + hand_len * math.sin(theta)
    tx = cx - tail_len * math.cos(theta)
    ty = cy - tail_len * math.sin(theta)

    perp = theta + math.pi / 2.0
    base_half = 3.2 * ss
    tip_half = 1.1 * ss
    poly = [
        (tx + base_half * 0.8 * math.cos(perp), ty + base_half * 0.8 * math.sin(perp)),
        (hx + tip_half * math.cos(perp), hy + tip_half * math.sin(perp)),
        (hx - tip_half * math.cos(perp), hy - tip_half * math.sin(perp)),
        (tx - base_half * 0.8 * math.cos(perp), ty - base_half * 0.8 * math.sin(perp)),
    ]
    hand_color = (255, 255, 255, 245) if is_running else (235, 243, 255, 200)
    draw.polygon(poly, fill=hand_color)

    tip_r = 3.2 * ss
    draw.ellipse([hx - tip_r, hy - tip_r, hx + tip_r, hy + tip_r], fill=accent_rgba)

    hub_o = 7.5 * ss
    hub_i = 3.5 * ss
    draw.ellipse([cx - hub_o, cy - hub_o, cx + hub_o, cy + hub_o], fill=accent_rgba)
    draw.ellipse([cx - hub_i, cy - hub_i, cx + hub_i, cy + hub_i], fill=(0, 31, 71, 255))

    resample = getattr(Image, "Resampling", Image).LANCZOS
    final = img.resize((diameter, diameter), resample)
    return ImageTk.PhotoImage(final)


class ScrollableFrame(tk.Frame):
    """Mouse-wheel-enabled vertical scrollable container."""

    def __init__(self, parent, bg=SURFACE, **kwargs):
        super().__init__(parent, bg=bg, **kwargs)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.scrollbar = tk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)

        self.window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Enter>", self._bind_wheel)
        self.canvas.bind("<Leave>", self._unbind_wheel)

    def _on_inner_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self.window_id, width=event.width)

    def _bind_wheel(self, _event=None):
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_wheel(self, _event=None):
        self.canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event):
        if not self.canvas.winfo_exists():
            return
        delta = event.delta
        steps = int(-1 * (delta / 120)) if delta else 0
        if steps == 0 and delta:
            steps = -1 if delta > 0 else 1
        if steps:
            self.canvas.yview_scroll(steps, "units")


class ThesisPomodoroApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Thesis Pomodoro")
        self.root.configure(bg=BG)

        # Apply custom app icon if present
        for candidate in (os.path.join(RESOURCE_DIR, "app.ico"), os.path.join(BASE_DIR, "app.ico")):
            if os.path.isfile(candidate):
                try:
                    self.root.iconbitmap(default=candidate)
                    break
                except Exception:
                    pass

        # DPI & Fonts
        self.scale = self._init_dpi_scaling()
        self.ui_font, self.mono_font = self._pick_fonts()

        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        init_w = min(self.s(1240), max(800, int(sw * 0.90)))
        init_h = min(self.s(790), max(560, int(sh * 0.88)))
        min_w = min(self.s(980), max(760, int(sw * 0.78)))
        min_h = min(self.s(650), max(520, int(sh * 0.75)))
        self._win_geom = f"{init_w}x{init_h}"
        self._min_size = (min_w, min_h)
        self.root.geometry(self._win_geom)
        self.root.minsize(*self._min_size)

        # Load & migrate persistent data
        self.config = self._load_config()
        self.planner = self._load_planner()
        self._migrate_csv_if_needed()
        self._sessions_cache: list[dict] = self._read_csv_sessions()
        self._last_known_date = date.today()

        # Window State
        self.is_fullscreen = True
        self.is_mini = False
        self.root.attributes("-fullscreen", True)

        # Timer State (monotonic clock — zero drift)
        self.mode = "Focus"
        self.block_total = float(self.config["work_minutes"] * 60)
        self.remaining = self.block_total
        self.end_time = None
        self.running = False
        self.timer_id = None
        self.cycle_count = 0
        self.active_task_id = None

        # Wallpaper & Dial Cache
        self._wp_path: str | None = None
        self._wp_caption: str = ""
        self._wp_photo = None
        self._wp_resize_job = None
        self._wp_last_size = (0, 0)
        self._wp_loading = False
        self._dial_photo = None
        self._dial_cache_key = None

        # Navigation & Filter State
        self.current_view = "timer"
        self.log_filter = "Month"
        self.mission_filter_id = None
        today = date.today()
        self.selected_year = today.year
        self.selected_month = today.month

        # Build UI
        self._build_shell()
        self._build_timer_view()
        self._build_planner_view()
        self._build_analytics_view()
        self._build_mini_view()

        # Shortcuts & Close Guard
        self.root.bind("<F11>", self.toggle_fullscreen)
        self.root.bind("<Escape>", self.exit_fullscreen)
        self.root.bind("<space>", self._on_space_key)
        self.root.bind("1", lambda e: self._shortcut(e, lambda: self.show_view("timer")))
        self.root.bind("2", lambda e: self._shortcut(e, lambda: self.show_view("planner")))
        self.root.bind("3", lambda e: self._shortcut(e, lambda: self.show_view("analytics")))
        self.root.bind("m", lambda e: self._shortcut(e, self.toggle_mini_mode))
        self.root.bind("M", lambda e: self._shortcut(e, self.toggle_mini_mode))
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.show_view("timer")
        self._update_timer_display()

        if self.config.get("wallpaper_source", "wikimedia") != "none":
            self._load_wallpaper_async(self.config.get("wallpaper_index", 0))
        self.root.after(60_000, self._check_day_rollover)

        if not self.config.get("has_seen_intro", False):
            self.root.after(280, lambda: self.open_intro(mark_seen=True))

    # =========================================================================
    # DPI & VISUAL HELPERS
    # =========================================================================
    def _init_dpi_scaling(self) -> float:
        dpi = 96.0
        if sys.platform == "win32":
            try:
                import ctypes
                self.root.update_idletasks()
                win_dpi = ctypes.windll.user32.GetDpiForWindow(self.root.winfo_id())
                dpi = float(win_dpi if win_dpi > 0 else ctypes.windll.user32.GetDpiForSystem())
            except Exception:
                dpi = self.root.winfo_fpixels("1i")
        else:
            dpi = self.root.winfo_fpixels("1i")

        scale = max(1.0, dpi / 96.0)
        self.root.tk.call("tk", "scaling", dpi / 72.0)
        return scale

    def s(self, px: float) -> int:
        return max(1, int(round(px * self.scale)))

    def _pick_fonts(self) -> tuple[str, str]:
        families = set(tkfont.families(self.root))
        ui = next((f for f in ("Segoe UI", "SF Pro Display", "Ubuntu", "Helvetica") if f in families), "Helvetica")
        mono = next((f for f in ("Cascadia Mono", "Consolas", "JetBrains Mono", "Menlo", "Courier") if f in families), "Courier")
        return ui, mono

    def _make_card(self, parent, bg=SURFACE, padx=16, pady=12) -> tk.Frame:
        outer = tk.Frame(parent, bg=BORDER, padx=1, pady=1)
        inner = tk.Frame(outer, bg=bg, padx=self.s(padx), pady=self.s(pady))
        inner.pack(fill="both", expand=True)
        outer.inner = inner
        return outer

    def _style_option_menu(self, menu_widget: tk.OptionMenu, width: int = 16):
        menu_widget.config(
            font=(self.ui_font, 9),
            bg=BG,
            fg=FG,
            activebackground=BTN,
            activeforeground=FG,
            highlightthickness=1,
            highlightbackground=BORDER,
            relief="flat",
            bd=0,
            width=width,
            anchor="w",
            cursor="hand2",
        )
        menu_widget["menu"].config(
            font=(self.ui_font, 9),
            bg=SURFACE,
            fg=FG,
            activebackground=BTN,
            activeforeground=FG,
            relief="flat",
        )

    # =========================================================================
    # DATA PERSISTENCE, MISSIONS & CHAIN ENGINE
    # =========================================================================
    def _load_config(self) -> dict:
        cfg = DEFAULT_CONFIG.copy()
        if os.path.isfile(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    cfg.update(json.load(f))
            except Exception:
                pass
        return cfg

    def _save_config(self):
        atomic_write_json(CONFIG_FILE, self.config)

    def _load_planner(self) -> dict:
        data = {
            "daily": {},
            "weekly": {},
            "missions": [],
            "rest_days": [],
            "next_id": 1,
        }
        if os.path.isfile(PLANNER_FILE):
            try:
                with open(PLANNER_FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        data.update(loaded)
                        data.setdefault("daily", {})
                        data.setdefault("weekly", {})
                        data.setdefault("missions", [])
                        data.setdefault("rest_days", [])
                        data.setdefault("next_id", 1)
            except Exception:
                pass
        return data

    def _save_planner(self):
        atomic_write_json(PLANNER_FILE, self.planner)

    def _migrate_csv_if_needed(self):
        target_header = ["timestamp", "duration_minutes", "mission", "task", "note"]
        if not os.path.isfile(LOG_FILE):
            return
        try:
            with open(LOG_FILE, "r", newline="", encoding="utf-8") as f:
                first_row = next(csv.reader(f), [])
                if first_row == target_header:
                    return
                f.seek(0)
                rows = list(csv.DictReader(f))
            with open(LOG_FILE, "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(target_header)
                for r in rows:
                    writer.writerow([
                        r.get("timestamp", ""),
                        r.get("duration_minutes", ""),
                        r.get("mission", ""),
                        r.get("task", ""),
                        r.get("note", ""),
                    ])
        except Exception:
            pass

    def _read_csv_sessions(self) -> list[dict]:
        if not os.path.isfile(LOG_FILE):
            return []
        sessions = []
        with open(LOG_FILE, mode="r", newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    dt = datetime.fromisoformat(row["timestamp"])
                    mins = int(row["duration_minutes"])
                    mission = (row.get("mission") or "").strip()
                    task = (row.get("task") or "").strip()
                    note = (row.get("note") or "").strip()
                    sessions.append({"dt": dt, "minutes": mins, "mission": mission, "task": task, "note": note})
                except (KeyError, ValueError):
                    continue
        sessions.sort(key=lambda s: s["dt"])
        return sessions

    def _rewrite_csv_from_cache(self):
        tmp = f"{LOG_FILE}.tmp"
        with open(tmp, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "duration_minutes", "mission", "task", "note"])
            for s in self._sessions_cache:
                writer.writerow([
                    s["dt"].isoformat(timespec="seconds"),
                    int(s["minutes"]),
                    s["mission"],
                    s["task"],
                    s["note"],
                ])
        os.replace(tmp, LOG_FILE)

    def _log_session(self, minutes: int, mission_name: str, task_title: str, note: str, when: datetime | None = None):
        file_exists = os.path.isfile(LOG_FILE)
        dt = (when or datetime.now()).replace(microsecond=0)
        with open(LOG_FILE, mode="a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if not file_exists:
                writer.writerow(["timestamp", "duration_minutes", "mission", "task", "note"])
            writer.writerow([dt.isoformat(timespec="seconds"), int(minutes), mission_name, task_title, note])
        self._sessions_cache.append({
            "dt": dt,
            "minutes": int(minutes),
            "mission": mission_name,
            "task": task_title,
            "note": note,
        })
        self._sessions_cache.sort(key=lambda s: s["dt"])

    def _get_missions(self) -> list[dict]:
        return self.planner["missions"]

    def _get_mission_by_id(self, mid: int | None) -> dict | None:
        if mid is None:
            return None
        for m in self.planner["missions"]:
            if m["id"] == mid:
                return m
        return None

    def _get_mission_by_name(self, name: str) -> dict | None:
        for m in self.planner["missions"]:
            if m["name"] == name:
                return m
        return None

    def _mission_logged_minutes(self, mission_name: str) -> int:
        return sum(s["minutes"] for s in self._sessions_cache if s["mission"] == mission_name)

    def _get_today_tasks(self) -> list[dict]:
        return self.planner["daily"].setdefault(date.today().isoformat(), [])

    def _get_week_tasks(self) -> list[dict]:
        return self.planner["weekly"].setdefault(get_week_key(date.today()), [])

    def _find_previous_unfinished_tasks(self) -> tuple[str | None, list[dict]]:
        today_key = date.today().isoformat()
        past_keys = sorted(k for k in self.planner["daily"].keys() if k < today_key)
        for k in reversed(past_keys):
            unfinished = [t for t in self.planner["daily"][k] if not t.get("completed")]
            if unfinished:
                return k, unfinished
        return None, []

    def _find_active_task(self) -> dict | None:
        if self.active_task_id is None:
            return None
        for t in self._get_today_tasks():
            if t["id"] == self.active_task_id:
                return t
        self.active_task_id = None
        return None

    def _compute_chain_stats(self) -> dict:
        day_mins: dict[date, int] = {}
        for s in self._sessions_cache:
            d = s["dt"].date()
            day_mins[d] = day_mins.get(d, 0) + s["minutes"]

        rest_dates = set()
        for iso in self.planner.get("rest_days", []):
            try:
                rest_dates.add(date.fromisoformat(iso))
            except ValueError:
                pass

        today = date.today()
        studied_days = set(day_mins.keys())
        goal_mins = max(1, self.config["daily_goal_blocks"] * self.config["work_minutes"])

        cursor = today if (today in studied_days or today in rest_dates) else (today - timedelta(days=1))
        current_chain = 0
        while cursor in studied_days or cursor in rest_dates:
            if cursor in studied_days:
                current_chain += 1
            cursor -= timedelta(days=1)

        best_chain = current_chain
        all_marked = sorted(studied_days | rest_dates)
        if all_marked:
            run = 0
            d = all_marked[0]
            end_d = max(all_marked[-1], today)
            while d <= end_d:
                if d in studied_days:
                    run += 1
                    best_chain = max(best_chain, run)
                elif d not in rest_dates:
                    run = 0
                d += timedelta(days=1)

        earned_shields = 1 + (len(studied_days) // 5)
        available_shields = max(0, earned_shields - len(rest_dates))
        next_ms = next((m for m in MILESTONES if m[0] > current_chain), (current_chain + 25, f"{current_chain + 25}d Legend"))
        achieved_ms = [m for m in MILESTONES if m[0] <= best_chain]

        return {
            "current": current_chain,
            "best": best_chain,
            "today_active": today in studied_days,
            "today_rest": today in rest_dates,
            "yesterday_missed": (today - timedelta(days=1)) not in studied_days and (today - timedelta(days=1)) not in rest_dates,
            "day_mins": day_mins,
            "rest_dates": rest_dates,
            "goal_mins": goal_mins,
            "available_shields": available_shields,
            "next_milestone": next_ms,
            "achieved_milestones": achieved_ms,
        }

    def _check_day_rollover(self):
        today = date.today()
        if today != self._last_known_date:
            self._last_known_date = today
            self.selected_year = today.year
            self.selected_month = today.month
            self.config["wallpaper_index"] = 0
            self._save_config()
            if self.config.get("wallpaper_source", "wikimedia") != "none":
                self._load_wallpaper_async(0)
            self._update_timer_display()
            if self.current_view == "planner":
                self._refresh_planner_ui()
            elif self.current_view == "analytics":
                self._refresh_analytics_ui()
        self.root.after(60_000, self._check_day_rollover)

    # =========================================================================
    # WALLPAPER ENGINE (WIKIMEDIA POTD + LOCAL FOLDER)
    # =========================================================================
    def _load_wallpaper_async(self, idx: int = 0):
        source = self.config.get("wallpaper_source", "wikimedia")
        if source == "none":
            self._wp_path = None
            self._wp_caption = ""
            self._render_wallpaper_for_canvas()
            return
        if self._wp_loading:
            return
        self._wp_loading = True
        if hasattr(self, "wp_next_btn"):
            self.wp_next_btn.config(text="Loading...")

        def _worker():
            if source == "local":
                path, cap = fetch_local_wallpaper(idx)
            else:
                path, cap = fetch_wikimedia_wallpaper(idx)
            self.root.after(0, lambda: self._on_wallpaper_fetched(path, cap))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_wallpaper_fetched(self, img_path: str | None, caption: str):
        self._wp_loading = False
        if hasattr(self, "wp_next_btn"):
            self.wp_next_btn.config(text="↻ Photo")
        self._wp_path = img_path
        self._wp_caption = caption
        self._wp_last_size = (0, 0)
        self._render_wallpaper_for_canvas()

    def _cycle_wallpaper(self):
        source = self.config.get("wallpaper_source", "wikimedia")
        if source == "none":
            self.config["wallpaper_source"] = "wikimedia"
        next_idx = (int(self.config.get("wallpaper_index", 0)) + 1) % 14
        self.config["wallpaper_index"] = next_idx
        self._save_config()
        self._load_wallpaper_async(next_idx)

    def _render_wallpaper_for_canvas(self):
        if not hasattr(self, "timer_canvas"):
            return
        if self.config.get("wallpaper_source", "wikimedia") == "none" or not self._wp_path:
            self._wp_photo = None
            self.timer_canvas.delete("bg_img")
            self._layout_timer_canvas()
            return

        w = self.timer_canvas.winfo_width()
        h = self.timer_canvas.winfo_height()
        if w < 100 or h < 100:
            return
        if (w, h) == self._wp_last_size and self._wp_photo is not None:
            return
        self._wp_last_size = (w, h)

        dim_pct = max(25, min(85, int(self.config.get("wallpaper_dim_percent", 54))))

        if HAS_PIL:
            try:
                img = Image.open(self._wp_path).convert("RGB")
                scale = max(w / img.width, h / img.height)
                nw = max(1, int(round(img.width * scale)))
                nh = max(1, int(round(img.height * scale)))
                resample = getattr(Image, "Resampling", Image).LANCZOS
                img = img.resize((nw, nh), resample)
                left = (nw - w) // 2
                top = (nh - h) // 2
                img = img.crop((left, top, left + w, top + h))
                scrim = Image.new("RGB", (w, h), (0, 20, 48))
                img = Image.blend(img, scrim, dim_pct / 100.0)
                self._wp_photo = ImageTk.PhotoImage(img)
                self._apply_bg_photo()
            except Exception:
                self._wp_photo = None
        else:
            p = self._wp_path

            def _ps_worker():
                png = render_wallpaper_ps_fallback(p, w, h, dim_pct)
                if png:
                    self.root.after(0, lambda f=png: self._load_tk_png(f))

            threading.Thread(target=_ps_worker, daemon=True).start()

    def _load_tk_png(self, png_path: str):
        try:
            self._wp_photo = tk.PhotoImage(file=png_path)
            self._apply_bg_photo()
        except Exception:
            self._wp_photo = None

    def _apply_bg_photo(self):
        self.timer_canvas.delete("bg_img")
        if self._wp_photo is not None:
            self.timer_canvas.create_image(0, 0, image=self._wp_photo, anchor="nw", tags="bg_img")
            self.timer_canvas.tag_lower("bg_img")
        self._layout_timer_canvas()

    # =========================================================================
    # SHELL, NAVIGATION & MINI MODE
    # =========================================================================
    def _build_shell(self):
        self.main_shell = tk.Frame(self.root, bg=BG)
        self.main_shell.pack(fill="both", expand=True)

        self.nav_bar = tk.Frame(self.main_shell, bg=SURFACE, height=self.s(52))
        self.nav_bar.pack(fill="x", side="top")
        self.nav_bar.pack_propagate(False)
        tk.Frame(self.main_shell, bg=BORDER, height=1).pack(fill="x", side="top")

        tk.Label(
            self.nav_bar, text="THESIS POMODORO", font=(self.mono_font, 11, "bold"), bg=SURFACE, fg=ACCENT_WORK
        ).pack(side="left", padx=self.s(24))

        tabs_frame = tk.Frame(self.nav_bar, bg=SURFACE)
        tabs_frame.pack(side="left", expand=True)

        self.nav_buttons = {}
        for key, label in [("timer", "1  Timer"), ("planner", "2  Missions & Plan"), ("analytics", "3  Analytics")]:
            btn = tk.Button(
                tabs_frame,
                text=label,
                command=lambda k=key: self.show_view(k),
                font=(self.ui_font, 10, "bold"),
                bg=SURFACE,
                fg=MUTED,
                activebackground=BTN,
                activeforeground=FG,
                relief="flat",
                bd=0,
                padx=self.s(18),
                pady=self.s(6),
                cursor="hand2",
            )
            btn.pack(side="left", padx=self.s(4))
            self.nav_buttons[key] = btn

        right_frame = tk.Frame(self.nav_bar, bg=SURFACE)
        right_frame.pack(side="right", padx=self.s(18))

        util_btn = {
            "font": (self.ui_font, 9),
            "bg": BTN,
            "fg": FG,
            "activebackground": BTN_HOVER,
            "activeforeground": FG,
            "relief": "flat",
            "bd": 0,
            "padx": self.s(11),
            "pady": self.s(5),
            "cursor": "hand2",
        }
        tk.Button(right_frame, text="Guide", command=lambda: self.open_intro(mark_seen=False), **util_btn).pack(side="left", padx=self.s(4))
        tk.Button(right_frame, text="Mini (M)", command=self.toggle_mini_mode, **util_btn).pack(side="left", padx=self.s(4))
        tk.Button(right_frame, text="Settings", command=self.open_settings, **util_btn).pack(side="left", padx=self.s(4))
        self.fs_btn = tk.Button(right_frame, text="Windowed", command=self.toggle_fullscreen, **util_btn)
        self.fs_btn.pack(side="left", padx=self.s(4))
        tk.Button(right_frame, text="Quit", command=self._on_close, **util_btn).pack(side="left", padx=(self.s(4), 0))

        self.container = tk.Frame(self.main_shell, bg=BG)
        self.container.pack(fill="both", expand=True)

        self.views = {
            "timer": tk.Frame(self.container, bg=BG),
            "planner": tk.Frame(self.container, bg=BG),
            "analytics": tk.Frame(self.container, bg=BG),
        }

    def _build_mini_view(self):
        self.mini_frame = tk.Frame(self.root, bg=BG, padx=self.s(16), pady=self.s(12))

        top = tk.Frame(self.mini_frame, bg=BG)
        top.pack(fill="x")
        self.mini_mode_lbl = tk.Label(top, text="FOCUS", font=(self.mono_font, 9, "bold"), bg=BG, fg=ACCENT_WORK)
        self.mini_mode_lbl.pack(side="left")

        tk.Button(
            top, text="Expand", command=self.toggle_mini_mode, font=(self.ui_font, 8, "bold"),
            bg=BTN, fg=FG, activebackground=BTN_HOVER, relief="flat", padx=self.s(8), pady=self.s(2), cursor="hand2"
        ).pack(side="right")

        mid = tk.Frame(self.mini_frame, bg=BG)
        mid.pack(fill="x", pady=(self.s(4), self.s(2)))
        self.mini_time_lbl = tk.Label(mid, text="45:00", font=(self.mono_font, 26, "bold"), bg=BG, fg=FG)
        self.mini_time_lbl.pack(side="left")

        self.mini_start_btn = tk.Button(
            mid, text="Start", command=self.toggle_timer, font=(self.ui_font, 9, "bold"),
            bg=ACCENT_WORK, fg=BG, relief="flat", padx=self.s(14), pady=self.s(5), cursor="hand2"
        )
        self.mini_start_btn.pack(side="right", pady=self.s(4))

        self.mini_task_lbl = tk.Label(self.mini_frame, text="No active task", font=(self.ui_font, 9), bg=BG, fg=MUTED, anchor="w")
        self.mini_task_lbl.pack(fill="x")

    def toggle_mini_mode(self):
        self.is_mini = not self.is_mini
        if self.is_mini:
            if self.is_fullscreen:
                self.root.attributes("-fullscreen", False)
            self.main_shell.pack_forget()
            self.mini_frame.pack(fill="both", expand=True)
            self.root.minsize(self.s(300), self.s(110))
            self.root.geometry(f"{self.s(340)}x{self.s(124)}+40+40")
            self.root.attributes("-topmost", True)
            self.root.resizable(False, False)
        else:
            self.root.attributes("-topmost", False)
            self.root.resizable(True, True)
            self.mini_frame.pack_forget()
            self.main_shell.pack(fill="both", expand=True)
            self.root.minsize(*self._min_size)
            self.root.geometry(self._win_geom)
            if self.is_fullscreen:
                self.root.attributes("-fullscreen", True)
        self._update_timer_display()

    def show_view(self, name: str):
        if self.is_mini:
            self.toggle_mini_mode()
        self.current_view = name
        for key, frame in self.views.items():
            frame.pack_forget()
            btn = self.nav_buttons[key]
            btn.config(bg=BTN if key == name else SURFACE, fg=FG if key == name else MUTED)

        self.views[name].pack(fill="both", expand=True)
        if name == "planner":
            self._refresh_planner_ui()
        elif name == "analytics":
            self._refresh_analytics_ui()
        elif name == "timer":
            self._update_timer_display()
            self._layout_timer_canvas()

    def _shortcut(self, _event, action):
        if isinstance(self.root.focus_get(), (tk.Entry, tk.Text, tk.Spinbox)):
            return
        action()

    def _on_space_key(self, _event):
        if not self.is_mini and self.current_view != "timer":
            return
        if isinstance(self.root.focus_get(), (tk.Entry, tk.Text, tk.Spinbox)):
            return
        self.toggle_timer()

    def toggle_fullscreen(self, _event=None):
        if self.is_mini:
            return
        self.is_fullscreen = not self.is_fullscreen
        self.root.attributes("-fullscreen", self.is_fullscreen)
        self.fs_btn.config(text="Windowed" if self.is_fullscreen else "Fullscreen")

    def exit_fullscreen(self, _event=None):
        if not self.is_mini and self.is_fullscreen:
            self.toggle_fullscreen()

    def _on_close(self):
        if self.running:
            if not messagebox.askyesno("Timer Running", "A session is currently running. Quit anyway?", parent=self.root):
                return
        self.root.destroy()

    # =========================================================================
    # VIEW 1: TIMER (WIKIMEDIA WALLPAPER + HIGH-RES SWEEPING DIAL)
    # =========================================================================
    def _build_timer_view(self):
        v = self.views["timer"]

        tk.Frame(v, bg=BORDER, height=1).pack(fill="x", side="bottom")
        footer = tk.Frame(v, bg=SURFACE, height=self.s(50))
        footer.pack(fill="x", side="bottom")
        footer.pack_propagate(False)

        self.footer_left = tk.Label(
            footer, text="Today: 0%", font=(self.ui_font, 10, "bold"), bg=SURFACE, fg=ACCENT_WORK
        )
        self.footer_left.pack(side="left", padx=(self.s(24), self.s(12)))

        self.goal_canvas = tk.Canvas(footer, width=self.s(200), height=self.s(8), bg=BG, highlightthickness=0)
        self.goal_canvas.pack(side="left")

        self.footer_mid = tk.Label(footer, text="", font=(self.ui_font, 9), bg=SURFACE, fg=ACCENT_BREAK)
        self.footer_mid.pack(side="left", padx=self.s(18))

        self.footer_right = tk.Label(
            footer, text="Click dial to change clock style  •  Space: Start/Pause", font=(self.ui_font, 9), bg=SURFACE, fg=MUTED
        )
        self.footer_right.pack(side="right", padx=self.s(24))

        self.timer_canvas = tk.Canvas(v, bg=BG, highlightthickness=0, bd=0)
        self.timer_canvas.pack(fill="both", expand=True)
        self.timer_canvas.bind("<Configure>", self._on_timer_canvas_configure)
        self.timer_canvas.bind("<Button-1>", self._on_canvas_click)

        self.mode_pill_wrap = tk.Frame(self.timer_canvas, bg=BORDER, padx=1, pady=1)
        mode_bar = tk.Frame(self.mode_pill_wrap, bg=SURFACE, padx=self.s(5), pady=self.s(5))
        mode_bar.pack()
        self.mode_buttons = {}
        for m in ["Focus", "Short Break", "Long Break"]:
            b = tk.Button(
                mode_bar,
                text=m,
                command=lambda mode=m: self.set_mode(mode),
                font=(self.ui_font, 10, "bold"),
                bg=SURFACE,
                fg=MUTED,
                activebackground=BTN,
                activeforeground=FG,
                relief="flat",
                bd=0,
                padx=self.s(15),
                pady=self.s(4),
                cursor="hand2",
            )
            b.pack(side="left", padx=self.s(3))
            self.mode_buttons[m] = b

        self.note_wrap = tk.Frame(self.timer_canvas, bg=BORDER, padx=1, pady=1)
        self.note_var = tk.StringVar()
        self.note_entry = tk.Entry(
            self.note_wrap,
            textvariable=self.note_var,
            font=(self.ui_font, 11),
            bg=SURFACE,
            fg=MUTED,
            insertbackground=FG,
            relief="flat",
            bd=0,
            width=48,
            justify="center",
        )
        self.note_entry.pack(ipady=self.s(8), ipadx=self.s(10))
        self._set_placeholder()
        self.note_entry.bind("<FocusIn>", self._clear_placeholder)
        self.note_entry.bind("<FocusOut>", self._restore_placeholder)
        self.note_entry.bind("<Return>", lambda e: self.root.focus())

        self.ctrl_wrap = tk.Frame(self.timer_canvas, bg=BORDER, padx=1, pady=1)
        ctrl_inner = tk.Frame(self.ctrl_wrap, bg=BG, padx=self.s(5), pady=self.s(5))
        ctrl_inner.pack()

        primary_style = {
            "font": (self.ui_font, 10, "bold"),
            "bg": ACCENT_WORK,
            "fg": BG,
            "activebackground": FG,
            "activeforeground": BG,
            "relief": "flat",
            "bd": 0,
            "width": 11,
            "cursor": "hand2",
        }
        sec_style = {
            "font": (self.ui_font, 10, "bold"),
            "bg": BTN,
            "fg": FG,
            "activebackground": BTN_HOVER,
            "activeforeground": FG,
            "relief": "flat",
            "bd": 0,
            "width": 10,
            "cursor": "hand2",
        }

        self.start_btn = tk.Button(ctrl_inner, text="Start", command=self.toggle_timer, **primary_style)
        self.start_btn.grid(row=0, column=0, padx=self.s(4), ipady=self.s(7))

        self.reset_btn = tk.Button(ctrl_inner, text="Reset", command=self.reset_timer, **sec_style)
        self.reset_btn.grid(row=0, column=1, padx=self.s(4), ipady=self.s(7))

        self.extend_btn = tk.Button(ctrl_inner, text="+5 min", command=self.extend_five_minutes, **sec_style)
        self.extend_btn.grid(row=0, column=2, padx=self.s(4), ipady=self.s(7))

        self.finish_btn = tk.Button(ctrl_inner, text="Finish / Skip", command=self.finish_or_skip, **sec_style)
        self.finish_btn.grid(row=0, column=3, padx=self.s(4), ipady=self.s(7))

        self.wp_btn_wrap = tk.Frame(self.timer_canvas, bg=BORDER, padx=1, pady=1)
        self.wp_next_btn = tk.Button(
            self.wp_btn_wrap,
            text="↻ Photo",
            command=self._cycle_wallpaper,
            font=(self.ui_font, 9),
            bg=SURFACE,
            fg=ACCENT_WORK,
            activebackground=BTN,
            activeforeground=FG,
            relief="flat",
            bd=0,
            padx=self.s(10),
            pady=self.s(4),
            cursor="hand2",
        )
        self.wp_next_btn.pack()

        c = self.timer_canvas
        self._cid_mode = c.create_window(0, 0, window=self.mode_pill_wrap)
        self._cid_chain_badge = c.create_text(0, 0, text="", font=(self.mono_font, 10, "bold"), fill=ACCENT_WARN)
        self._cid_task = c.create_text(0, 0, text="", font=(self.ui_font, 12, "bold"), fill=FG, tags="active_task")

        self._cid_dial_img = c.create_image(0, 0, anchor="center", tags="dial_click")
        self._cid_dial_subtime = c.create_text(0, 0, text="45:00", font=(self.mono_font, 17, "bold"), fill=FG, tags="dial_click")
        self._cid_dial_mode_lbl = c.create_text(0, 0, text="FOCUS", font=(self.mono_font, 8, "bold"), fill=MUTED, tags="dial_click")

        self._cid_time_shadow = c.create_text(0, 0, text="45:00", font=(self.mono_font, 104, "bold"), fill="#000B1C", tags="dial_click")
        self._cid_time = c.create_text(0, 0, text="45:00", font=(self.mono_font, 104, "bold"), fill=FG, tags="dial_click")
        self._cid_prog_bg = c.create_rectangle(0, 0, 1, 1, fill=SURFACE_ALT, outline="")
        self._cid_prog_fg = c.create_rectangle(0, 0, 1, 1, fill=ACCENT_WORK, outline="")

        self._cid_cycles = c.create_text(0, 0, text="○  ○  ○  ○", font=(self.mono_font, 13), fill=ACCENT_WORK)
        self._cid_note = c.create_window(0, 0, window=self.note_wrap)
        self._cid_ctrl = c.create_window(0, 0, window=self.ctrl_wrap)
        self._cid_wp_btn = c.create_window(0, 0, window=self.wp_btn_wrap, anchor="ne")
        self._cid_caption = c.create_text(0, 0, text="", font=(self.ui_font, 9), fill=MUTED, anchor="se")

        c.tag_bind("active_task", "<Button-1>", lambda e: self.show_view("planner"))
        c.tag_bind("active_task", "<Enter>", lambda e: c.config(cursor="hand2"))
        c.tag_bind("active_task", "<Leave>", lambda e: c.config(cursor=""))

        c.tag_bind("dial_click", "<Button-1>", lambda e: self._cycle_clock_style())
        c.tag_bind("dial_click", "<Enter>", lambda e: c.config(cursor="hand2"))
        c.tag_bind("dial_click", "<Leave>", lambda e: c.config(cursor=""))

    def _cycle_clock_style(self):
        order = ["dial_time", "dial_pure", "digital"]
        cur = self.config.get("clock_style", "dial_time")
        nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "dial_time"
        self.config["clock_style"] = nxt
        self._save_config()
        self._dial_cache_key = None
        self._layout_timer_canvas()

    def _on_canvas_click(self, _event):
        if isinstance(self.root.focus_get(), tk.Entry):
            self.root.focus()

    def _on_timer_canvas_configure(self, _event=None):
        self._layout_timer_canvas()
        if self._wp_resize_job is not None:
            self.root.after_cancel(self._wp_resize_job)
        self._wp_resize_job = self.root.after(140, self._render_wallpaper_for_canvas)

    def _active_accent_color(self) -> str:
        if self.mode == "Short Break":
            return ACCENT_BREAK
        if self.mode == "Long Break":
            return ACCENT_LONG
        active_task = self._find_active_task()
        if active_task and active_task.get("mission_id") is not None:
            m = self._get_mission_by_id(active_task["mission_id"])
            if m and m.get("color"):
                return m["color"]
        return ACCENT_WORK

    def _layout_timer_canvas(self):
        c = self.timer_canvas
        w = max(self.s(700), c.winfo_width())
        h = max(self.s(460), c.winfo_height())
        cx = w / 2.0

        c.coords(self._cid_mode, cx, h * 0.08)
        c.coords(self._cid_chain_badge, cx, h * 0.148)
        c.coords(self._cid_task, cx, h * 0.192)

        dial_cy = h * 0.455
        dial_d = int(max(self.s(190), min(self.s(360), min(w * 0.36, h * 0.44))))

        c.coords(self._cid_cycles, cx, h * 0.715)
        c.coords(self._cid_note, cx, h * 0.778)
        c.coords(self._cid_ctrl, cx, h * 0.872)

        style = self.config.get("clock_style", "dial_time")
        accent = self._active_accent_color()
        total_dur = max(1.0, self.block_total)
        pct_elapsed = min(1.0, max(0.0, (total_dur - self.remaining) / total_dur))

        disp_sec = max(0, int(math.ceil(self.remaining)))
        mins, secs = divmod(disp_sec, 60)
        time_str = f"{mins:02d}:{secs:02d}"

        c.delete("vec_dial")

        if style == "digital":
            c.itemconfig(self._cid_dial_img, state="hidden")
            c.itemconfig(self._cid_dial_subtime, state="hidden")
            c.itemconfig(self._cid_dial_mode_lbl, state="hidden")

            clock_pt = max(62, int(round(min(112, h * 0.155 / self.scale))))
            c.itemconfig(self._cid_time, text=time_str, font=(self.mono_font, clock_pt, "bold"), state="normal")
            c.itemconfig(self._cid_time_shadow, text=time_str, font=(self.mono_font, clock_pt, "bold"), state="normal")
            c.coords(self._cid_time_shadow, cx + self.s(3), dial_cy - self.s(10) + self.s(3))
            c.coords(self._cid_time, cx, dial_cy - self.s(10))

            bw = self.s(420)
            bh = self.s(6)
            py = dial_cy + self.s(74)
            c.itemconfig(self._cid_prog_bg, state="normal")
            c.itemconfig(self._cid_prog_fg, fill=accent, state="normal")
            c.coords(self._cid_prog_bg, cx - bw / 2, py, cx + bw / 2, py + bh)
            c.coords(self._cid_prog_fg, cx - bw / 2, py, cx - bw / 2 + bw * pct_elapsed, py + bh)
        else:
            c.itemconfig(self._cid_time, state="hidden")
            c.itemconfig(self._cid_time_shadow, state="hidden")
            c.itemconfig(self._cid_prog_bg, state="hidden")
            c.itemconfig(self._cid_prog_fg, state="hidden")

            if HAS_PIL:
                quant = int(round(pct_elapsed * 720))
                cache_key = (dial_d, quant, accent, self.running)
                if cache_key != self._dial_cache_key:
                    self._dial_photo = render_hi_res_dial_image(dial_d, pct_elapsed, accent, self.running)
                    self._dial_cache_key = cache_key
                    if self._dial_photo is not None:
                        c.itemconfig(self._cid_dial_img, image=self._dial_photo)
                c.coords(self._cid_dial_img, cx, dial_cy)
                c.itemconfig(self._cid_dial_img, state="normal")
            else:
                c.itemconfig(self._cid_dial_img, state="hidden")
                self._draw_vector_dial_fallback(cx, dial_cy, dial_d / 2.0, pct_elapsed, accent)

            if style == "dial_time":
                sub_pt = max(12, int(round(dial_d * 0.062 / self.scale)))
                c.itemconfig(self._cid_dial_subtime, text=time_str, font=(self.mono_font, sub_pt, "bold"), fill=FG, state="normal")
                c.coords(self._cid_dial_subtime, cx, dial_cy + dial_d * 0.21)
                c.itemconfig(self._cid_dial_mode_lbl, text=self.mode.upper(), fill=accent, state="normal")
                c.coords(self._cid_dial_mode_lbl, cx, dial_cy - dial_d * 0.21)
            else:
                c.itemconfig(self._cid_dial_subtime, state="hidden")
                c.itemconfig(self._cid_dial_mode_lbl, state="hidden")

        src = self.config.get("wallpaper_source", "wikimedia")
        if src != "none":
            c.coords(self._cid_wp_btn, w - self.s(22), self.s(16))
            c.itemconfig(self._cid_wp_btn, state="normal")
            src_tag = "Wikimedia Commons" if src == "wikimedia" else "Local Pack"
            cap = f"{self._wp_caption}  •  {src_tag}" if self._wp_caption else ""
            c.itemconfig(self._cid_caption, text=cap)
            c.coords(self._cid_caption, w - self.s(22), h - self.s(15))
        else:
            c.itemconfig(self._cid_wp_btn, state="hidden")
            c.itemconfig(self._cid_caption, text="")

        self._draw_mini_chain_on_canvas(h)

    def _draw_vector_dial_fallback(self, cx: float, cy: float, r: float, pct: float, accent: str):
        c = self.timer_canvas
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill="#001B3E", outline=BORDER, width=2, tags=("vec_dial", "dial_click"))
        rt = r - self.s(10)
        c.create_oval(cx - rt, cy - rt, cx + rt, cy + rt, outline=SURFACE_ALT, width=self.s(6), tags=("vec_dial", "dial_click"))
        if pct > 0.002:
            c.create_arc(
                cx - rt, cy - rt, cx + rt, cy + rt,
                start=90, extent=-pct * 360.0, style="arc",
                outline=accent, width=self.s(6), tags=("vec_dial", "dial_click")
            )
        for i in range(60):
            ang = math.radians(i * 6 - 90)
            l1 = rt - self.s(10)
            l2 = l1 - self.s(9 if i % 5 == 0 else 4)
            c.create_line(
                cx + l1 * math.cos(ang), cy + l1 * math.sin(ang),
                cx + l2 * math.cos(ang), cy + l2 * math.sin(ang),
                fill=FG if i % 5 == 0 else MUTED, width=2 if i % 15 == 0 else 1, tags="vec_dial"
            )
        theta = -math.pi / 2.0 + pct * 2.0 * math.pi
        hl = rt - self.s(22)
        c.create_line(
            cx - self.s(14) * math.cos(theta), cy - self.s(14) * math.sin(theta),
            cx + hl * math.cos(theta), cy + hl * math.sin(theta),
            fill=FG, width=self.s(3), tags="vec_dial"
        )
        hr = self.s(5)
        c.create_oval(cx - hr, cy - hr, cx + hr, cy + hr, fill=accent, outline="", tags="vec_dial")

    def _draw_mini_chain_on_canvas(self, canvas_h: int):
        c = self.timer_canvas
        c.delete("mini_chain")
        stats = self._compute_chain_stats()
        today = date.today()
        x0 = self.s(24)
        y0 = canvas_h - self.s(20)
        step = self.s(17)
        r = self.s(4.5)

        c.create_text(
            x0, y0 - self.s(14), text="14-DAY CHAIN", anchor="w",
            font=(self.mono_font, 8, "bold"), fill=MUTED, tags="mini_chain"
        )
        prev_active = False
        for i in range(14):
            d = today - timedelta(days=13 - i)
            cx = x0 + r + i * step
            mins = stats["day_mins"].get(d, 0)
            is_rest = d in stats["rest_dates"]
            is_active = mins > 0 or is_rest
            if i > 0 and prev_active and is_active:
                c.create_line(cx - step + r, y0, cx - r, y0, fill=ACCENT_WORK, width=self.s(2), tags="mini_chain")
            if mins >= stats["goal_mins"]:
                fill_c, out_c = ACCENT_BREAK, ACCENT_BREAK
            elif mins > 0:
                fill_c, out_c = ACCENT_WORK, ACCENT_WORK
            elif is_rest:
                fill_c, out_c = ACCENT_LONG, ACCENT_LONG
            else:
                fill_c, out_c = SURFACE, BORDER
            c.create_oval(cx - r, y0 - r, cx + r, y0 + r, fill=fill_c, outline=out_c, width=1, tags="mini_chain")
            prev_active = is_active

    def _set_placeholder(self):
        self.note_var.set(NOTE_PLACEHOLDER)
        self.note_entry.config(fg=MUTED)

    def _clear_placeholder(self, _event=None):
        if self.note_var.get() == NOTE_PLACEHOLDER:
            self.note_var.set("")
            self.note_entry.config(fg=FG)

    def _restore_placeholder(self, _event=None):
        if not self.note_var.get().strip():
            self._set_placeholder()

    def _get_clean_note(self) -> str:
        text = self.note_var.get().strip()
        return "" if text == NOTE_PLACEHOLDER else text

    def _mode_duration(self, mode: str) -> int:
        if mode == "Focus":
            return self.config["work_minutes"] * 60
        if mode == "Short Break":
            return self.config["short_break_minutes"] * 60
        return self.config["long_break_minutes"] * 60

    def set_mode(self, mode: str):
        if self.running:
            self.toggle_timer()
        self.mode = mode
        self.block_total = float(self._mode_duration(mode))
        self.remaining = self.block_total
        self._update_timer_display()

    def toggle_timer(self):
        if self.running:
            if self.end_time is not None:
                self.remaining = max(0.0, self.end_time - time.monotonic())
            self.running = False
            self.end_time = None
            if self.timer_id:
                self.root.after_cancel(self.timer_id)
                self.timer_id = None
            self.start_btn.config(text="Start")
            self.mini_start_btn.config(text="Start")
            self._dial_cache_key = None
            self._layout_timer_canvas()
        else:
            if self.remaining <= 0:
                self.block_total = float(self._mode_duration(self.mode))
                self.remaining = self.block_total
            self.running = True
            self.end_time = time.monotonic() + self.remaining
            self.start_btn.config(text="Pause")
            self.mini_start_btn.config(text="Pause")
            self._dial_cache_key = None
            self._tick()

    def reset_timer(self):
        if self.running:
            self.toggle_timer()
        self.block_total = float(self._mode_duration(self.mode))
        self.remaining = self.block_total
        self._update_timer_display()

    def extend_five_minutes(self):
        add_sec = 300.0
        self.block_total += add_sec
        self.remaining += add_sec
        if self.running and self.end_time is not None:
            self.end_time += add_sec
        self._update_timer_display()

    def finish_or_skip(self):
        if self.running:
            self.toggle_timer()
        if self.mode == "Focus":
            elapsed_mins = int(round((self.block_total - self.remaining) / 60.0))
            if elapsed_mins >= 1:
                ans = messagebox.askyesnocancel(
                    "Finish Focus Block Early",
                    f"You focused for {elapsed_mins}m.\n\nLog these {elapsed_mins}m to your thesis log?",
                    parent=self.root,
                )
                if ans is None:
                    return
                if ans is True:
                    self._complete_focus_block(elapsed_mins)
                    return
            self.mode = "Short Break"
        else:
            self.mode = "Focus"
        self.block_total = float(self._mode_duration(self.mode))
        self.remaining = self.block_total
        self._update_timer_display()

    def _tick(self):
        if not self.running or self.end_time is None:
            return
        left = self.end_time - time.monotonic()
        if left > 0:
            self.remaining = left
            self._update_timer_display(lightweight=True)
            self.timer_id = self.root.after(200, self._tick)
        else:
            self.remaining = 0.0
            self._on_finish()

    def _on_finish(self):
        self.running = False
        self.end_time = None
        self.start_btn.config(text="Start")
        self.mini_start_btn.config(text="Start")

        if self.mode == "Focus":
            logged = max(1, int(round(self.block_total / 60.0)))
            self._complete_focus_block(logged)
            if self.config.get("auto_start_breaks", False):
                self.root.after(1200, lambda: self.toggle_timer() if not self.running else None)
        else:
            finished_mode = self.mode
            self.mode = "Focus"
            self.block_total = float(self._mode_duration("Focus"))
            self.remaining = self.block_total
            self._update_timer_display()
            self._notify(f"Thesis Pomodoro — {finished_mode} Done", "Break is over. Ready for your next focus block?")
            if self.config.get("auto_start_focus", False):
                self.root.after(1200, lambda: self.toggle_timer() if not self.running else None)

    def _complete_focus_block(self, logged_minutes: int):
        note = self._get_clean_note()
        active_task = self._find_active_task()
        task_title = active_task["title"] if active_task else ""
        mission_name = ""
        if active_task and active_task.get("mission_id") is not None:
            m = self._get_mission_by_id(active_task["mission_id"])
            if m:
                mission_name = m["name"]

        self._log_session(logged_minutes, mission_name, task_title, note)

        if active_task:
            active_task["done_blocks"] = active_task.get("done_blocks", 0) + 1
            self._save_planner()

        self._set_placeholder()
        self.root.focus()

        self.cycle_count += 1
        if self.cycle_count >= self.config["cycles_before_long_break"]:
            self.cycle_count = 0
            self.mode = "Long Break"
            notif_msg = f"Logged {logged_minutes}m! Enjoy a {self.config['long_break_minutes']}m long break."
        else:
            self.mode = "Short Break"
            notif_msg = f"Logged {logged_minutes}m! Take a {self.config['short_break_minutes']}m break."

        self.block_total = float(self._mode_duration(self.mode))
        self.remaining = self.block_total
        self._update_timer_display()
        self._notify("Thesis Pomodoro — Focus Block Complete", notif_msg)

    def _notify(self, title: str, message: str):
        def _worker():
            if self.config.get("sound_enabled", True):
                if HAS_WINSOUND:
                    winsound.Beep(784, 170)
                    winsound.Beep(988, 170)
                    winsound.Beep(1175, 320)
                else:
                    print("\a", end="", flush=True)
            if self.config.get("notifications_enabled", True):
                send_desktop_notification(title, message)

        threading.Thread(target=_worker, daemon=True).start()

    def _update_timer_display(self, lightweight: bool = False):
        disp_sec = max(0, int(math.ceil(self.remaining)))
        mins, secs = divmod(disp_sec, 60)
        time_str = f"{mins:02d}:{secs:02d}"
        accent = self._active_accent_color()

        self.root.title(f"{time_str} • {self.mode} — Thesis Pomodoro")
        self.mini_time_lbl.config(text=time_str)
        self.mini_mode_lbl.config(text=self.mode.upper(), fg=accent)
        self.mini_start_btn.config(bg=accent)

        self._layout_timer_canvas()
        if lightweight:
            return

        for m, btn in self.mode_buttons.items():
            btn.config(bg=accent if m == self.mode else SURFACE, fg=BG if m == self.mode else MUTED)
        self.start_btn.config(bg=accent)

        total_cycles = self.config["cycles_before_long_break"]
        dots = "  ".join("●" if i < self.cycle_count else "○" for i in range(total_cycles))
        self.timer_canvas.itemconfig(self._cid_cycles, text=dots, fill=accent)

        ch = self._compute_chain_stats()
        cur = ch["current"]
        nxt_d, nxt_name = ch["next_milestone"]
        if cur > 0 and ch["today_active"]:
            badge, bcol = f"● {cur}-DAY CHAIN ACTIVE  •  Next: {nxt_name} ({nxt_d - cur}d left)", ACCENT_BREAK
        elif cur > 0 and ch["today_rest"]:
            badge, bcol = f"◈ {cur}-DAY CHAIN PROTECTED (REST DAY)", ACCENT_LONG
        elif cur > 0:
            badge, bcol = f"▲ {cur}-DAY CHAIN  •  Complete 1 block today to keep it alive", ACCENT_WARN
        else:
            badge, bcol = "○ START YOUR THESIS CHAIN TODAY", ACCENT_WORK
        self.timer_canvas.itemconfig(self._cid_chain_badge, text=badge, fill=bcol)

        active_task = self._find_active_task()
        if active_task:
            est = active_task.get("est_blocks", 1)
            done = active_task.get("done_blocks", 0)
            m = self._get_mission_by_id(active_task.get("mission_id"))
            m_prefix = f"[{m['name']}]  " if m else ""
            t_col = m["color"] if m else ACCENT_WARN
            self.timer_canvas.itemconfig(
                self._cid_task, text=f"{m_prefix}{active_task['title']}  ({done}/{est} blocks)", fill=t_col
            )
            self.mini_task_lbl.config(text=f"{m_prefix}{active_task['title']} ({done}/{est})", fg=t_col)
        else:
            self.timer_canvas.itemconfig(
                self._cid_task, text="Click here to assign a Mission & Task in Planner", fill=ACCENT_WORK
            )
            self.mini_task_lbl.config(text="No active task", fg=MUTED)

        today = date.today()
        week_start = today - timedelta(days=today.weekday())
        today_m = sum(s["minutes"] for s in self._sessions_cache if s["dt"].date() == today)
        week_m = sum(s["minutes"] for s in self._sessions_cache if s["dt"].date() >= week_start)
        all_m = sum(s["minutes"] for s in self._sessions_cache)

        d_goal = max(1, self.config["daily_goal_blocks"] * self.config["work_minutes"])
        w_goal = max(1, self.config["weekly_goal_blocks"] * self.config["work_minutes"])
        t_goal = max(1, self.config["thesis_goal_hours"] * 60)

        self.footer_left.config(
            text=f"Today: {format_pct(today_m, d_goal)} ({format_duration(today_m)} / {format_duration(d_goal)})"
        )
        self.footer_mid.config(
            text=f"Week: {format_pct(week_m, w_goal)}   •   Thesis Goal: {format_pct(all_m, t_goal)}"
        )

        gw, gh = self.s(200), self.s(8)
        self.goal_canvas.delete("all")
        fw = int(gw * min(1.0, today_m / d_goal))
        if fw > 0:
            self.goal_canvas.create_rectangle(0, 0, fw, gh, fill=ACCENT_BREAK if today_m >= d_goal else ACCENT_WORK, outline="")

    # =========================================================================
    # VIEW 2: MISSIONS, DAILY PLANNER & WEEKLY PLANNER
    # =========================================================================
    def _build_planner_view(self):
        v = self.views["planner"]
        outer = tk.Frame(v, bg=BG)
        outer.pack(fill="both", expand=True, padx=self.s(28), pady=self.s(18))

        m_card = self._make_card(outer, padx=16, pady=12)
        m_card.pack(fill="x", pady=(0, self.s(14)))
        mp = m_card.inner

        m_hdr = tk.Frame(mp, bg=SURFACE)
        m_hdr.pack(fill="x", pady=(0, self.s(8)))
        tk.Label(
            m_hdr, text="THESIS MISSIONS", font=(self.mono_font, 10, "bold"), bg=SURFACE, fg=ACCENT_WARN
        ).pack(side="left")
        tk.Label(
            m_hdr, text="Click a mission to filter tasks • Double-click a task to edit",
            font=(self.ui_font, 9), bg=SURFACE, fg=MUTED
        ).pack(side="left", padx=self.s(14))

        tk.Button(
            m_hdr, text="+ New Mission", command=lambda: self.open_mission_dialog(None),
            font=(self.ui_font, 9, "bold"), bg=ACCENT_WARN, fg=BG,
            relief="flat", bd=0, padx=self.s(12), pady=self.s(4), cursor="hand2"
        ).pack(side="right")

        self.missions_strip = tk.Frame(mp, bg=SURFACE)
        self.missions_strip.pack(fill="x")

        split = tk.Frame(outer, bg=BG)
        split.pack(fill="both", expand=True)
        split.columnconfigure(0, weight=1, uniform="col")
        split.columnconfigure(1, weight=1, uniform="col")
        split.rowconfigure(0, weight=1)

        d_card = self._make_card(split, padx=18, pady=14)
        d_card.grid(row=0, column=0, sticky="nsew", padx=(0, self.s(10)))
        dp = d_card.inner

        d_top = tk.Frame(dp, bg=SURFACE)
        d_top.pack(fill="x", pady=(0, self.s(6)))
        self.daily_header = tk.Label(d_top, text="", font=(self.mono_font, 11, "bold"), bg=SURFACE, fg=ACCENT_WORK)
        self.daily_header.pack(side="left")

        self.carry_btn = tk.Button(
            d_top, text="Carry Over", command=self._carry_over_tasks, font=(self.ui_font, 9, "bold"),
            bg=BTN, fg=ACCENT_WARN, activebackground=BTN_HOVER, relief="flat", padx=self.s(10), pady=self.s(3), cursor="hand2"
        )

        self.daily_summary_lbl = tk.Label(dp, text="", font=(self.ui_font, 9), bg=SURFACE, fg=MUTED)
        self.daily_summary_lbl.pack(anchor="w", pady=(0, self.s(4)))
        self.daily_prog_canvas = tk.Canvas(dp, height=self.s(5), bg=BG, highlightthickness=0)
        self.daily_prog_canvas.pack(fill="x", pady=(0, self.s(10)))

        d_in = tk.Frame(dp, bg=SURFACE)
        d_in.pack(fill="x", pady=(0, self.s(10)))

        d_ew = tk.Frame(d_in, bg=BORDER, padx=1, pady=1)
        d_ew.pack(side="left", fill="x", expand=True, padx=(0, self.s(6)))
        self.daily_entry = tk.Entry(d_ew, font=(self.ui_font, 10), bg=BG, fg=FG, insertbackground=FG, relief="flat", bd=0)
        self.daily_entry.pack(fill="x", ipady=self.s(6), ipadx=self.s(8))
        self.daily_entry.bind("<Return>", lambda e: self._add_daily_task())

        self.daily_mission_var = tk.StringVar(value="No Mission")
        self.daily_mission_menu = tk.OptionMenu(d_in, self.daily_mission_var, "No Mission")
        self._style_option_menu(self.daily_mission_menu, width=13)
        self.daily_mission_menu.pack(side="left", padx=(0, self.s(6)), ipady=self.s(2))

        self.daily_blocks_var = tk.StringVar(value="2")
        tk.Spinbox(
            d_in, from_=1, to=12, width=3, textvariable=self.daily_blocks_var,
            font=(self.mono_font, 10), bg=BG, fg=FG, buttonbackground=BTN, relief="flat"
        ).pack(side="left", padx=(0, self.s(6)), ipady=self.s(4))

        tk.Button(
            d_in, text="+ Add", command=self._add_daily_task, font=(self.ui_font, 9, "bold"),
            bg=ACCENT_WORK, fg=BG, relief="flat", padx=self.s(12), pady=self.s(5), cursor="hand2"
        ).pack(side="left")

        self.daily_scroll = ScrollableFrame(dp, bg=SURFACE)
        self.daily_scroll.pack(fill="both", expand=True)

        w_card = self._make_card(split, padx=18, pady=14)
        w_card.grid(row=0, column=1, sticky="nsew", padx=(self.s(10), 0))
        wp = w_card.inner

        self.weekly_header = tk.Label(wp, text="", font=(self.mono_font, 11, "bold"), bg=SURFACE, fg=ACCENT_BREAK)
        self.weekly_header.pack(anchor="w", pady=(0, self.s(6)))

        self.weekly_summary_lbl = tk.Label(wp, text="", font=(self.ui_font, 9), bg=SURFACE, fg=MUTED)
        self.weekly_summary_lbl.pack(anchor="w", pady=(0, self.s(4)))
        self.weekly_prog_canvas = tk.Canvas(wp, height=self.s(5), bg=BG, highlightthickness=0)
        self.weekly_prog_canvas.pack(fill="x", pady=(0, self.s(10)))

        w_in = tk.Frame(wp, bg=SURFACE)
        w_in.pack(fill="x", pady=(0, self.s(10)))

        w_ew = tk.Frame(w_in, bg=BORDER, padx=1, pady=1)
        w_ew.pack(side="left", fill="x", expand=True, padx=(0, self.s(6)))
        self.weekly_entry = tk.Entry(w_ew, font=(self.ui_font, 10), bg=BG, fg=FG, insertbackground=FG, relief="flat", bd=0)
        self.weekly_entry.pack(fill="x", ipady=self.s(6), ipadx=self.s(8))
        self.weekly_entry.bind("<Return>", lambda e: self._add_weekly_task())

        self.weekly_mission_var = tk.StringVar(value="No Mission")
        self.weekly_mission_menu = tk.OptionMenu(w_in, self.weekly_mission_var, "No Mission")
        self._style_option_menu(self.weekly_mission_menu, width=13)
        self.weekly_mission_menu.pack(side="left", padx=(0, self.s(6)), ipady=self.s(2))

        tk.Button(
            w_in, text="+ Add", command=self._add_weekly_task, font=(self.ui_font, 9, "bold"),
            bg=ACCENT_BREAK, fg=BG, relief="flat", padx=self.s(12), pady=self.s(5), cursor="hand2"
        ).pack(side="left")

        self.weekly_scroll = ScrollableFrame(wp, bg=SURFACE)
        self.weekly_scroll.pack(fill="both", expand=True)

    def _rebuild_mission_dropdowns(self):
        names = ["No Mission"] + [m["name"] for m in self._get_missions()]
        for var, om in ((self.daily_mission_var, self.daily_mission_menu), (self.weekly_mission_var, self.weekly_mission_menu)):
            menu = om["menu"]
            menu.delete(0, "end")
            for n in names:
                menu.add_command(label=n, command=lambda v=var, val=n: v.set(val))
            if var.get() not in names:
                var.set("No Mission")

    def open_mission_dialog(self, mission: dict | None):
        is_edit = mission is not None
        win = tk.Toplevel(self.root)
        win.title("Edit Mission" if is_edit else "New Thesis Mission")
        win.geometry(f"{self.s(420)}x{self.s(340)}")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        tk.Label(
            win, text="EDIT MISSION" if is_edit else "NEW THESIS MISSION",
            font=(self.mono_font, 11, "bold"), bg=BG, fg=ACCENT_WARN
        ).pack(pady=(self.s(16), self.s(10)))

        form = tk.Frame(win, bg=BG, padx=self.s(24))
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)

        name_var = tk.StringVar(value=mission["name"] if is_edit else "")
        hours_var = tk.StringVar(value=str(mission.get("target_hours", 30)) if is_edit else "30")
        due_var = tk.StringVar(value=mission.get("deadline", "") if is_edit else "")
        color_var = tk.StringVar(value=mission.get("color", MISSION_PALETTE[0][1]) if is_edit else MISSION_PALETTE[len(self._get_missions()) % len(MISSION_PALETTE)][1])

        for i, (lbl, var) in enumerate([
            ("Mission Name", name_var),
            ("Target Hours", hours_var),
            ("Deadline (YYYY-MM-DD, opt)", due_var),
        ]):
            tk.Label(form, text=lbl, font=(self.ui_font, 9), bg=BG, fg=FG).grid(row=i, column=0, sticky="w", pady=self.s(6))
            tk.Entry(form, textvariable=var, font=(self.ui_font, 10), bg=SURFACE, fg=FG, insertbackground=FG, relief="flat").grid(
                row=i, column=1, sticky="ew", padx=(self.s(10), 0), ipady=self.s(5)
            )

        tk.Label(form, text="Accent Color", font=(self.ui_font, 9), bg=BG, fg=FG).grid(row=3, column=0, sticky="w", pady=self.s(8))
        pal_row = tk.Frame(form, bg=BG)
        pal_row.grid(row=3, column=1, sticky="w", padx=(self.s(10), 0))

        swatches = {}

        def pick_col(hex_c: str):
            color_var.set(hex_c)
            for hx, b in swatches.items():
                b.config(relief="solid" if hx == hex_c else "flat", bd=2 if hx == hex_c else 0)

        for _, hx in MISSION_PALETTE:
            b = tk.Button(pal_row, bg=hx, activebackground=hx, width=3, command=lambda c=hx: pick_col(c), cursor="hand2")
            b.pack(side="left", padx=self.s(3))
            swatches[hx] = b
        pick_col(color_var.get())

        def save():
            name = name_var.get().strip()
            if not name:
                messagebox.showerror("Missing Name", "Please enter a mission name.", parent=win)
                return
            try:
                hrs = max(1, int(hours_var.get().strip()))
            except ValueError:
                messagebox.showerror("Invalid Hours", "Target hours must be a positive whole number.", parent=win)
                return
            due = due_var.get().strip()
            if due:
                try:
                    date.fromisoformat(due)
                except ValueError:
                    messagebox.showerror("Invalid Date", "Deadline must be YYYY-MM-DD or left blank.", parent=win)
                    return

            if is_edit:
                old_name = mission["name"]
                mission["name"] = name
                mission["target_hours"] = hrs
                mission["deadline"] = due
                mission["color"] = color_var.get()
                if old_name != name:
                    for s in self._sessions_cache:
                        if s["mission"] == old_name:
                            s["mission"] = name
                    self._rewrite_csv_from_cache()
            else:
                self.planner["missions"].append({
                    "id": self.planner["next_id"],
                    "name": name,
                    "target_hours": hrs,
                    "deadline": due,
                    "color": color_var.get(),
                })
                self.planner["next_id"] += 1
            self._save_planner()
            win.destroy()
            self._refresh_planner_ui()
            self._update_timer_display()

        def delete_mission():
            if not is_edit:
                return
            if not messagebox.askyesno("Delete Mission", f"Delete mission '{mission['name']}'?\nYour logged study hours remain safe.", parent=win):
                return
            mid = mission["id"]
            if self.mission_filter_id == mid:
                self.mission_filter_id = None
            for day_list in self.planner["daily"].values():
                for t in day_list:
                    if t.get("mission_id") == mid:
                        t["mission_id"] = None
            for wk_list in self.planner["weekly"].values():
                for t in wk_list:
                    if t.get("mission_id") == mid:
                        t["mission_id"] = None
            self.planner["missions"].remove(mission)
            self._save_planner()
            win.destroy()
            self._refresh_planner_ui()
            self._update_timer_display()

        btns = tk.Frame(win, bg=BG)
        btns.pack(pady=self.s(14))
        tk.Button(
            btns, text="Save Mission", command=save, font=(self.ui_font, 10, "bold"),
            bg=ACCENT_WARN, fg=BG, relief="flat", padx=self.s(18), pady=self.s(6), cursor="hand2"
        ).pack(side="left", padx=self.s(6))
        if is_edit:
            tk.Button(
                btns, text="Delete", command=delete_mission, font=(self.ui_font, 10, "bold"),
                bg=BTN, fg=ACCENT_DANGER, relief="flat", padx=self.s(14), pady=self.s(6), cursor="hand2"
            ).pack(side="left", padx=self.s(6))

    def _open_edit_task_dialog(self, task: dict, is_daily: bool):
        win = tk.Toplevel(self.root)
        win.title("Edit Task")
        win.geometry(f"{self.s(410)}x{self.s(260)}")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        tk.Label(win, text="EDIT TASK", font=(self.mono_font, 11, "bold"), bg=BG, fg=ACCENT_WORK).pack(pady=(self.s(14), self.s(8)))
        form = tk.Frame(win, bg=BG, padx=self.s(22))
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)

        title_var = tk.StringVar(value=task["title"])
        tk.Label(form, text="Title", font=(self.ui_font, 9), bg=BG, fg=FG).grid(row=0, column=0, sticky="w", pady=self.s(6))
        tk.Entry(form, textvariable=title_var, font=(self.ui_font, 10), bg=SURFACE, fg=FG, insertbackground=FG, relief="flat").grid(
            row=0, column=1, sticky="ew", padx=(self.s(10), 0), ipady=self.s(5)
        )

        cur_m = self._get_mission_by_id(task.get("mission_id"))
        m_var = tk.StringVar(value=cur_m["name"] if cur_m else "No Mission")
        names = ["No Mission"] + [m["name"] for m in self._get_missions()]
        tk.Label(form, text="Mission", font=(self.ui_font, 9), bg=BG, fg=FG).grid(row=1, column=0, sticky="w", pady=self.s(6))
        om = tk.OptionMenu(form, m_var, *names)
        self._style_option_menu(om, width=20)
        om.grid(row=1, column=1, sticky="ew", padx=(self.s(10), 0))

        est_var = tk.StringVar(value=str(task.get("est_blocks", 2)))
        if is_daily:
            tk.Label(form, text="Est. Blocks", font=(self.ui_font, 9), bg=BG, fg=FG).grid(row=2, column=0, sticky="w", pady=self.s(6))
            tk.Entry(form, textvariable=est_var, width=6, font=(self.mono_font, 10), bg=SURFACE, fg=FG, insertbackground=FG, relief="flat").grid(
                row=2, column=1, sticky="w", padx=(self.s(10), 0), ipady=self.s(4)
            )

        def save():
            new_t = title_var.get().strip()
            if not new_t:
                return
            task["title"] = new_t
            chosen = self._get_mission_by_name(m_var.get())
            task["mission_id"] = chosen["id"] if chosen else None
            if is_daily:
                try:
                    task["est_blocks"] = max(1, int(est_var.get().strip()))
                except ValueError:
                    pass
            self._save_planner()
            win.destroy()
            self._refresh_planner_ui()
            self._update_timer_display()

        tk.Button(
            win, text="Save Changes", command=save, font=(self.ui_font, 10, "bold"),
            bg=ACCENT_WORK, fg=BG, relief="flat", padx=self.s(18), pady=self.s(6), cursor="hand2"
        ).pack(pady=self.s(12))

    def _add_daily_task(self):
        title = self.daily_entry.get().strip()
        if not title:
            return
        try:
            est = max(1, int(self.daily_blocks_var.get()))
        except ValueError:
            est = 1
        m = self._get_mission_by_name(self.daily_mission_var.get())
        mid = m["id"] if m else self.mission_filter_id
        self._get_today_tasks().append({
            "id": self.planner["next_id"],
            "title": title,
            "mission_id": mid,
            "est_blocks": est,
            "done_blocks": 0,
            "completed": False,
        })
        self.planner["next_id"] += 1
        self._save_planner()
        self.daily_entry.delete(0, "end")
        self._refresh_planner_ui()

    def _add_weekly_task(self):
        title = self.weekly_entry.get().strip()
        if not title:
            return
        m = self._get_mission_by_name(self.weekly_mission_var.get())
        mid = m["id"] if m else self.mission_filter_id
        self._get_week_tasks().append({
            "id": self.planner["next_id"],
            "title": title,
            "mission_id": mid,
            "completed": False,
        })
        self.planner["next_id"] += 1
        self._save_planner()
        self.weekly_entry.delete(0, "end")
        self._refresh_planner_ui()

    def _carry_over_tasks(self):
        _, unfinished = self._find_previous_unfinished_tasks()
        if not unfinished:
            return
        today_tasks = self._get_today_tasks()
        existing = {t["title"] for t in today_tasks}
        added = 0
        for old in unfinished:
            if old["title"] in existing:
                continue
            rem = max(1, old.get("est_blocks", 1) - old.get("done_blocks", 0))
            today_tasks.append({
                "id": self.planner["next_id"],
                "title": old["title"],
                "mission_id": old.get("mission_id"),
                "est_blocks": rem,
                "done_blocks": 0,
                "completed": False,
            })
            self.planner["next_id"] += 1
            added += 1
        self._save_planner()
        self._refresh_planner_ui()
        if added == 0:
            messagebox.showinfo("Carry Over", "All unfinished tasks are already in Today's plan.", parent=self.root)

    def _draw_bar(self, canvas: tk.Canvas, ratio: float, color: str):
        self.root.update_idletasks()
        canvas.delete("all")
        w = max(self.s(80), canvas.winfo_width())
        h = max(self.s(5), canvas.winfo_height())
        fw = int(w * min(1.0, max(0.0, ratio)))
        if fw > 0:
            canvas.create_rectangle(0, 0, fw, h, fill=color, outline="")

    def _toggle_mission_filter(self, mid: int | None):
        self.mission_filter_id = None if self.mission_filter_id == mid else mid
        self._refresh_planner_ui()

    def _refresh_planner_ui(self):
        self._rebuild_mission_dropdowns()
        today = date.today()
        wk_start = today - timedelta(days=today.weekday())
        wk_end = wk_start + timedelta(days=6)

        self.daily_header.config(text=f"TODAY'S PLAN  •  {today.strftime('%a, %b %d')}")
        self.weekly_header.config(text=f"WEEKLY GOALS  •  {wk_start.strftime('%b %d')} – {wk_end.strftime('%b %d')}")

        _, unfinished = self._find_previous_unfinished_tasks()
        if unfinished:
            self.carry_btn.config(text=f"Carry Over ({len(unfinished)})")
            self.carry_btn.pack(side="right")
        else:
            self.carry_btn.pack_forget()

        for w in self.missions_strip.winfo_children():
            w.destroy()

        missions = self._get_missions()
        if not missions:
            tk.Label(
                self.missions_strip,
                text="No missions created yet — click '+ New Mission' to assign yourself thesis chapters, proofs, or paper milestones.",
                font=(self.ui_font, 9), bg=SURFACE, fg=MUTED
            ).pack(anchor="w", pady=self.s(4))
        else:
            all_sel = self.mission_filter_id is None
            tk.Button(
                self.missions_strip, text="All", command=lambda: self._toggle_mission_filter(None),
                font=(self.ui_font, 9, "bold"), bg=ACCENT_WORK if all_sel else BTN, fg=BG if all_sel else FG,
                relief="flat", bd=0, padx=self.s(12), pady=self.s(6), cursor="hand2"
            ).pack(side="left", padx=(0, self.s(8)), fill="y")

            for m in missions:
                logged_m = self._mission_logged_minutes(m["name"])
                target_m = max(60, m.get("target_hours", 10) * 60)
                pct_str = format_pct(logged_m, target_m)
                is_sel = self.mission_filter_id == m["id"]

                due_txt = ""
                if m.get("deadline"):
                    try:
                        dl = (date.fromisoformat(m["deadline"]) - today).days
                        due_txt = f" • {dl}d left" if dl >= 0 else " • due"
                    except ValueError:
                        pass

                card_bg = SURFACE_ALT if is_sel else BG
                box = tk.Frame(self.missions_strip, bg=m["color"] if is_sel else BORDER, padx=1, pady=1)
                box.pack(side="left", padx=(0, self.s(8)), fill="y")
                inner = tk.Frame(box, bg=card_bg, padx=self.s(10), pady=self.s(6))
                inner.pack(fill="both", expand=True)

                top_r = tk.Frame(inner, bg=card_bg)
                top_r.pack(fill="x")
                name_lbl = tk.Label(
                    top_r, text=f"● {m['name']}", font=(self.ui_font, 9, "bold"),
                    bg=card_bg, fg=m["color"], cursor="hand2"
                )
                name_lbl.pack(side="left")
                name_lbl.bind("<Button-1>", lambda e, mid=m["id"]: self._toggle_mission_filter(mid))

                tk.Button(
                    top_r, text="✎", command=lambda ms=m: self.open_mission_dialog(ms),
                    font=(self.ui_font, 8), bg=card_bg, fg=MUTED, activebackground=card_bg,
                    activeforeground=FG, relief="flat", bd=0, padx=self.s(4), cursor="hand2"
                ).pack(side="right", padx=(self.s(6), 0))

                sub_lbl = tk.Label(
                    inner, text=f"{pct_str}  ({logged_m / 60.0:.1f}h / {m['target_hours']}h{due_txt})",
                    font=(self.mono_font, 8), bg=card_bg, fg=FG, cursor="hand2"
                )
                sub_lbl.pack(anchor="w")
                sub_lbl.bind("<Button-1>", lambda e, mid=m["id"]: self._toggle_mission_filter(mid))

        for w in self.daily_scroll.inner.winfo_children():
            w.destroy()
        for w in self.weekly_scroll.inner.winfo_children():
            w.destroy()

        all_daily = self._get_today_tasks()
        daily_tasks = [t for t in all_daily if self.mission_filter_id is None or t.get("mission_id") == self.mission_filter_id]
        if all_daily:
            done_cnt = sum(1 for t in all_daily if t.get("completed"))
            est_tot = sum(t.get("est_blocks", 1) for t in all_daily)
            done_blk = sum(min(t.get("done_blocks", 0), t.get("est_blocks", 1)) for t in all_daily)
            self.daily_summary_lbl.config(
                text=f"{format_pct(done_cnt, len(all_daily))} tasks done ({done_cnt}/{len(all_daily)})  •  {done_blk}/{est_tot} planned blocks"
            )
            self._draw_bar(self.daily_prog_canvas, done_cnt / len(all_daily), ACCENT_WORK)
        else:
            self.daily_summary_lbl.config(text="Plan concrete thesis blocks for today.")
            self._draw_bar(self.daily_prog_canvas, 0.0, ACCENT_WORK)

        if not daily_tasks:
            tk.Label(
                self.daily_scroll.inner,
                text="No tasks here yet. Add a concrete section, proof, or paper above.",
                font=(self.ui_font, 10), bg=SURFACE, fg=MUTED, justify="left"
            ).pack(anchor="w", pady=self.s(10))
        else:
            for t in daily_tasks:
                self._render_daily_row(t)

        all_weekly = self._get_week_tasks()
        weekly_tasks = [t for t in all_weekly if self.mission_filter_id is None or t.get("mission_id") == self.mission_filter_id]
        if all_weekly:
            w_done = sum(1 for t in all_weekly if t.get("completed"))
            self.weekly_summary_lbl.config(
                text=f"{format_pct(w_done, len(all_weekly))} weekly milestones done ({w_done}/{len(all_weekly)})"
            )
            self._draw_bar(self.weekly_prog_canvas, w_done / len(all_weekly), ACCENT_BREAK)
        else:
            self.weekly_summary_lbl.config(text="Set your key thesis milestones for this week.")
            self._draw_bar(self.weekly_prog_canvas, 0.0, ACCENT_BREAK)

        if not weekly_tasks:
            tk.Label(
                self.weekly_scroll.inner,
                text="No weekly milestones here yet. Pull any milestone into Today with one click.",
                font=(self.ui_font, 10), bg=SURFACE, fg=MUTED, justify="left"
            ).pack(anchor="w", pady=self.s(10))
        else:
            for t in weekly_tasks:
                self._render_weekly_row(t)

    def _render_daily_row(self, task: dict):
        is_active = task["id"] == self.active_task_id
        m = self._get_mission_by_id(task.get("mission_id"))
        row_bg = SURFACE_ALT if is_active else BG
        border = tk.Frame(self.daily_scroll.inner, bg=(m["color"] if (is_active and m) else (ACCENT_WARN if is_active else BORDER)), padx=1, pady=1)
        border.pack(fill="x", pady=self.s(4), padx=(0, self.s(6)))

        row = tk.Frame(border, bg=row_bg, padx=self.s(10), pady=self.s(7))
        row.pack(fill="x")

        tk.Button(
            row, text="☑" if task["completed"] else "☐", command=lambda t=task: self._toggle_task(t),
            font=(self.mono_font, 12), bg=row_bg, fg=ACCENT_BREAK if task["completed"] else FG,
            activebackground=row_bg, relief="flat", bd=0, cursor="hand2"
        ).pack(side="left")

        if m:
            tk.Label(
                row, text=m["name"], font=(self.ui_font, 8, "bold"),
                bg=SURFACE, fg=m["color"], padx=self.s(6), pady=self.s(1)
            ).pack(side="left", padx=(self.s(4), self.s(6)))

        lbl = tk.Label(
            row, text=task["title"], font=(self.ui_font, 10, "overstrike" if task["completed"] else "normal"),
            bg=row_bg, fg=MUTED if task["completed"] else FG, anchor="w"
        )
        lbl.pack(side="left", fill="x", expand=True, padx=(self.s(2), self.s(8)))
        lbl.bind("<Double-Button-1>", lambda e, t=task: self._open_edit_task_dialog(t, True))

        adj = {"font": (self.mono_font, 9, "bold"), "bg": row_bg, "fg": MUTED, "activebackground": row_bg, "activeforeground": FG, "relief": "flat", "bd": 0, "cursor": "hand2"}
        tk.Button(row, text="-", command=lambda t=task: self._adjust_est(t, -1), **adj).pack(side="left")
        tk.Label(row, text=f"{task.get('done_blocks', 0)}/{task.get('est_blocks', 1)}", font=(self.mono_font, 9), bg=row_bg, fg=ACCENT_WORK).pack(side="left", padx=self.s(3))
        tk.Button(row, text="+", command=lambda t=task: self._adjust_est(t, 1), **adj).pack(side="left", padx=(0, self.s(6)))

        tk.Button(
            row, text="Active" if is_active else "Focus", command=lambda tid=task["id"]: self._set_active_task(tid),
            font=(self.ui_font, 9, "bold"), bg=ACCENT_WARN if is_active else BTN, fg=BG if is_active else FG,
            relief="flat", bd=0, padx=self.s(10), pady=self.s(3), cursor="hand2"
        ).pack(side="left", padx=self.s(4))

        tk.Button(
            row, text="✕", command=lambda t=task: self._delete_daily_task(t),
            font=(self.ui_font, 9), bg=row_bg, fg=ACCENT_DANGER, activebackground=row_bg, relief="flat", bd=0, cursor="hand2"
        ).pack(side="left", padx=(self.s(4), 0))

    def _render_weekly_row(self, task: dict):
        m = self._get_mission_by_id(task.get("mission_id"))
        border = tk.Frame(self.weekly_scroll.inner, bg=BORDER, padx=1, pady=1)
        border.pack(fill="x", pady=self.s(4), padx=(0, self.s(6)))
        row = tk.Frame(border, bg=BG, padx=self.s(10), pady=self.s(7))
        row.pack(fill="x")

        tk.Button(
            row, text="☑" if task["completed"] else "☐", command=lambda t=task: self._toggle_task(t),
            font=(self.mono_font, 12), bg=BG, fg=ACCENT_BREAK if task["completed"] else FG,
            activebackground=BG, relief="flat", bd=0, cursor="hand2"
        ).pack(side="left")

        if m:
            tk.Label(
                row, text=m["name"], font=(self.ui_font, 8, "bold"),
                bg=SURFACE, fg=m["color"], padx=self.s(6), pady=self.s(1)
            ).pack(side="left", padx=(self.s(4), self.s(6)))

        lbl = tk.Label(
            row, text=task["title"], font=(self.ui_font, 10, "overstrike" if task["completed"] else "normal"),
            bg=BG, fg=MUTED if task["completed"] else FG, anchor="w"
        )
        lbl.pack(side="left", fill="x", expand=True, padx=(self.s(2), self.s(8)))
        lbl.bind("<Double-Button-1>", lambda e, t=task: self._open_edit_task_dialog(t, False))

        tk.Button(
            row, text="→ Today", command=lambda t=task: self._send_weekly_to_today(t),
            font=(self.ui_font, 9, "bold"), bg=BTN, fg=ACCENT_WORK,
            relief="flat", bd=0, padx=self.s(10), pady=self.s(3), cursor="hand2"
        ).pack(side="left", padx=self.s(4))

        tk.Button(
            row, text="✕", command=lambda t=task: self._delete_weekly_task(t),
            font=(self.ui_font, 9), bg=BG, fg=ACCENT_DANGER, activebackground=BG, relief="flat", bd=0, cursor="hand2"
        ).pack(side="left", padx=(self.s(4), 0))

    def _adjust_est(self, task: dict, delta: int):
        task["est_blocks"] = max(1, min(20, task.get("est_blocks", 1) + delta))
        self._save_planner()
        self._refresh_planner_ui()

    def _toggle_task(self, task: dict):
        task["completed"] = not task["completed"]
        self._save_planner()
        self._refresh_planner_ui()

    def _set_active_task(self, task_id: int):
        self.active_task_id = task_id
        self.show_view("timer")

    def _send_weekly_to_today(self, weekly_task: dict):
        self._get_today_tasks().append({
            "id": self.planner["next_id"],
            "title": weekly_task["title"],
            "mission_id": weekly_task.get("mission_id"),
            "est_blocks": 2,
            "done_blocks": 0,
            "completed": False,
        })
        self.planner["next_id"] += 1
        self._save_planner()
        self._refresh_planner_ui()

    def _delete_daily_task(self, task: dict):
        if self.active_task_id == task["id"]:
            self.active_task_id = None
        self._get_today_tasks().remove(task)
        self._save_planner()
        self._refresh_planner_ui()

    def _delete_weekly_task(self, task: dict):
        self._get_week_tasks().remove(task)
        self._save_planner()
        self._refresh_planner_ui()

    # =========================================================================
    # VIEW 3: ANALYTICS
    # =========================================================================
    def _build_analytics_view(self):
        v = self.views["analytics"]
        wrap = tk.Frame(v, bg=BG)
        wrap.pack(fill="both", expand=True, padx=self.s(26), pady=self.s(14))

        self.cards_row = tk.Frame(wrap, bg=BG)
        self.cards_row.pack(fill="x", pady=(0, self.s(10)))

        chain_card = self._make_card(wrap, padx=16, pady=10)
        chain_card.pack(fill="x", pady=(0, self.s(10)))
        cp = chain_card.inner

        c_top = tk.Frame(cp, bg=SURFACE)
        c_top.pack(fill="x", pady=(0, self.s(6)))
        self.chain_headline = tk.Label(c_top, text="", font=(self.mono_font, 10, "bold"), bg=SURFACE, fg=ACCENT_WARN)
        self.chain_headline.pack(side="left")
        self.chain_hover_lbl = tk.Label(c_top, text="", font=(self.ui_font, 9), bg=SURFACE, fg=MUTED)
        self.chain_hover_lbl.pack(side="left", padx=self.s(14))

        self.shield_btn = tk.Button(
            c_top, text="Use Rest Shield", command=self._use_rest_shield, font=(self.ui_font, 9, "bold"),
            bg=BTN, fg=ACCENT_LONG, activebackground=BTN_HOVER, relief="flat", bd=0, padx=self.s(11), pady=self.s(3), cursor="hand2"
        )
        self.shield_btn.pack(side="right")

        self.chain_canvas = tk.Canvas(cp, height=self.s(42), bg=SURFACE, highlightthickness=0)
        self.chain_canvas.pack(fill="x")
        self.chain_canvas.bind("<Configure>", lambda e: self._draw_analytics_chain())

        self.chain_sub_lbl = tk.Label(cp, text="", font=(self.ui_font, 8), bg=SURFACE, fg=MUTED)
        self.chain_sub_lbl.pack(anchor="w", pady=(self.s(3), 0))

        charts_row = tk.Frame(wrap, bg=BG)
        charts_row.pack(fill="x", pady=(0, self.s(10)))
        charts_row.columnconfigure(0, weight=4, uniform="ch")
        charts_row.columnconfigure(1, weight=5, uniform="ch")
        charts_row.columnconfigure(2, weight=4, uniform="ch")

        wk_card = self._make_card(charts_row, padx=14, pady=10)
        wk_card.grid(row=0, column=0, sticky="nsew", padx=(0, self.s(6)))
        tk.Label(wk_card.inner, text="THIS WEEK (MON – SUN)", font=(self.mono_font, 9, "bold"), bg=SURFACE, fg=MUTED).pack(anchor="w", pady=(0, self.s(4)))
        self.week_canvas = tk.Canvas(wk_card.inner, height=self.s(136), bg=SURFACE, highlightthickness=0)
        self.week_canvas.pack(fill="both", expand=True)
        self.week_canvas.bind("<Configure>", lambda e: self._draw_weekly_chart())

        mo_card = self._make_card(charts_row, padx=14, pady=10)
        mo_card.grid(row=0, column=1, sticky="nsew", padx=self.s(4))
        mo_top = tk.Frame(mo_card.inner, bg=SURFACE)
        mo_top.pack(fill="x", pady=(0, self.s(4)))
        nav_s = {"font": (self.mono_font, 9, "bold"), "bg": BTN, "fg": FG, "relief": "flat", "bd": 0, "padx": self.s(7), "pady": self.s(1), "cursor": "hand2"}
        tk.Button(mo_top, text="‹", command=lambda: self._shift_month(-1), **nav_s).pack(side="left")
        self.month_title_lbl = tk.Label(mo_top, text="", font=(self.mono_font, 9, "bold"), bg=SURFACE, fg=ACCENT_WARN)
        self.month_title_lbl.pack(side="left", padx=self.s(6))
        tk.Button(mo_top, text="›", command=lambda: self._shift_month(1), **nav_s).pack(side="left")
        self.month_hover_lbl = tk.Label(mo_top, text="", font=(self.ui_font, 8), bg=SURFACE, fg=MUTED)
        self.month_hover_lbl.pack(side="right")
        self.heatmap_frame = tk.Frame(mo_card.inner, bg=SURFACE)
        self.heatmap_frame.pack(fill="both", expand=True)

        ms_card = self._make_card(charts_row, padx=14, pady=10)
        ms_card.grid(row=0, column=2, sticky="nsew", padx=(self.s(6), 0))
        tk.Label(ms_card.inner, text="MISSION PROGRESS", font=(self.mono_font, 9, "bold"), bg=SURFACE, fg=MUTED).pack(anchor="w", pady=(0, self.s(4)))
        self.mission_stats_frame = ScrollableFrame(ms_card.inner, bg=SURFACE)
        self.mission_stats_frame.canvas.config(height=self.s(136))
        self.mission_stats_frame.pack(fill="both", expand=True)

        bar = tk.Frame(wrap, bg=BG)
        bar.pack(fill="x", pady=(self.s(2), self.s(5)))
        tk.Label(bar, text="SESSION LOG & NOTES", font=(self.mono_font, 9, "bold"), bg=BG, fg=MUTED).pack(side="left")

        tk.Button(
            bar, text="Export Month .md", command=self._export_markdown, font=(self.ui_font, 9, "bold"),
            bg=BTN, fg=ACCENT_WARN, relief="flat", bd=0, padx=self.s(10), pady=self.s(3), cursor="hand2"
        ).pack(side="right", padx=(self.s(6), 0))

        tk.Button(
            bar, text="Undo Last", command=self._undo_last_session, font=(self.ui_font, 9),
            bg=BTN, fg=ACCENT_DANGER, relief="flat", bd=0, padx=self.s(9), pady=self.s(3), cursor="hand2"
        ).pack(side="right", padx=(self.s(6), 0))

        tk.Button(
            bar, text="+ Log Session", command=self.open_manual_log, font=(self.ui_font, 9, "bold"),
            bg=BTN, fg=ACCENT_BREAK, relief="flat", bd=0, padx=self.s(10), pady=self.s(3), cursor="hand2"
        ).pack(side="right", padx=(self.s(10), 0))

        self.filter_btns = {}
        for period in ["All", "Month", "Week", "Today"]:
            b = tk.Button(
                bar, text=period, command=lambda p=period: self._set_log_filter(p),
                font=(self.ui_font, 9, "bold"), relief="flat", bd=0, padx=self.s(9), pady=self.s(3), cursor="hand2"
            )
            b.pack(side="right", padx=self.s(3))
            self.filter_btns[period] = b

        log_card = self._make_card(wrap, padx=0, pady=0)
        log_card.pack(fill="both", expand=True)
        sb = tk.Scrollbar(log_card.inner)
        sb.pack(side="right", fill="y")
        self.log_box = tk.Text(
            log_card.inner, font=(self.mono_font, 9), bg=SURFACE, fg=FG,
            relief="flat", bd=0, wrap="word", padx=self.s(14), pady=self.s(8), yscrollcommand=sb.set
        )
        self.log_box.pack(fill="both", expand=True)
        sb.config(command=self.log_box.yview)

    def _undo_last_session(self):
        if not self._sessions_cache:
            return
        last = self._sessions_cache[-1]
        stamp = last["dt"].strftime("%Y-%m-%d %H:%M")
        if messagebox.askyesno(
            "Undo Last Session",
            f"Remove the most recent log entry?\n\n{stamp} ({last['minutes']}m) {last['mission']} {last['task']}",
            parent=self.root,
        ):
            self._sessions_cache.pop()
            self._rewrite_csv_from_cache()
            self._refresh_analytics_ui()
            self._update_timer_display()

    def _use_rest_shield(self):
        stats = self._compute_chain_stats()
        if stats["available_shields"] <= 0:
            messagebox.showinfo("No Rest Shields Available", "You earn +1 Rest Shield for every 5 days you study.", parent=self.root)
            return

        today = date.today()
        yesterday = today - timedelta(days=1)
        if stats["yesterday_missed"]:
            target, msg = yesterday, f"Use 1 Rest Shield to protect yesterday ({yesterday.strftime('%a, %b %d')})?"
        elif not stats["today_active"] and not stats["today_rest"]:
            target, msg = today, f"Use 1 Rest Shield to mark today ({today.strftime('%a, %b %d')}) as a Rest Day?"
        else:
            messagebox.showinfo("Chain Already Safe", "Your chain is already active or protected for today and yesterday!", parent=self.root)
            return

        if messagebox.askyesno("Use Rest Shield", msg, parent=self.root):
            iso = target.isoformat()
            if iso not in self.planner["rest_days"]:
                self.planner["rest_days"].append(iso)
                self._save_planner()
            self._refresh_analytics_ui()
            self._update_timer_display()

    def _shift_month(self, delta: int):
        m = self.selected_month + delta
        y = self.selected_year
        if m < 1:
            m, y = 12, y - 1
        elif m > 12:
            m, y = 1, y + 1
        self.selected_year, self.selected_month = y, m
        self._refresh_analytics_ui()

    def _set_log_filter(self, period: str):
        self.log_filter = period
        self._refresh_analytics_ui()

    def _refresh_analytics_ui(self):
        all_s = self._sessions_cache
        today = date.today()
        week_start = today - timedelta(days=today.weekday())

        today_s = [s for s in all_s if s["dt"].date() == today]
        week_s = [s for s in all_s if s["dt"].date() >= week_start]
        month_s = [s for s in all_s if s["dt"].year == self.selected_year and s["dt"].month == self.selected_month]

        today_m = sum(s["minutes"] for s in today_s)
        week_m = sum(s["minutes"] for s in week_s)
        month_m = sum(s["minutes"] for s in month_s)
        all_m = sum(s["minutes"] for s in all_s)

        d_goal = max(1, self.config["daily_goal_blocks"] * self.config["work_minutes"])
        w_goal = max(1, self.config["weekly_goal_blocks"] * self.config["work_minutes"])
        m_goal = max(1, self.config["monthly_goal_blocks"] * self.config["work_minutes"])
        t_goal = max(1, self.config["thesis_goal_hours"] * 60)
        month_name = date(self.selected_year, self.selected_month, 1).strftime("%B %Y")

        for w in self.cards_row.winfo_children():
            w.destroy()

        cards = [
            ("TODAY GOAL", format_pct(today_m, d_goal), f"{format_duration(today_m)} / {format_duration(d_goal)} ({len(today_s)} blk)", today_m / d_goal, ACCENT_WORK),
            ("WEEKLY GOAL", format_pct(week_m, w_goal), f"{format_duration(week_m)} / {format_duration(w_goal)} ({len(week_s)} blk)", week_m / w_goal, ACCENT_BREAK),
            (month_name.upper(), format_pct(month_m, m_goal), f"{format_duration(month_m)} / {format_duration(m_goal)} ({len(month_s)} blk)", month_m / m_goal, ACCENT_WARN),
            ("THESIS PROGRESS", format_pct(all_m, t_goal), f"{all_m / 60.0:.1f}h / {self.config['thesis_goal_hours']}h total", all_m / t_goal, ACCENT_LONG),
        ]
        for idx, (title, pct_txt, sub, ratio, accent) in enumerate(cards):
            pad = (0, self.s(6)) if idx == 0 else ((self.s(6), 0) if idx == 3 else (self.s(3), self.s(3)))
            c = self._make_card(self.cards_row, padx=14, pady=9)
            c.pack(side="left", expand=True, fill="both", padx=pad)
            tk.Label(c.inner, text=title, font=(self.mono_font, 8, "bold"), bg=SURFACE, fg=MUTED).pack(anchor="w")
            tk.Label(c.inner, text=pct_txt, font=(self.mono_font, 19, "bold"), bg=SURFACE, fg=accent).pack(anchor="w")
            tk.Label(c.inner, text=sub, font=(self.ui_font, 8), bg=SURFACE, fg=FG).pack(anchor="w", pady=(0, self.s(5)))
            bar_c = tk.Canvas(c.inner, height=self.s(4), bg=BG, highlightthickness=0)
            bar_c.pack(fill="x")
            bar_c.bind("<Configure>", lambda e, cv=bar_c, r=ratio, col=accent: self._draw_card_bar(cv, r, col))

        self._cached_chain = self._compute_chain_stats()
        ch = self._cached_chain
        nxt_d, nxt_name = ch["next_milestone"]
        self.chain_headline.config(text=f"THESIS CHAIN:  {ch['current']} DAY{'S' if ch['current'] != 1 else ''}   •   BEST: {ch['best']}d")
        self.shield_btn.config(text=f"Use Rest Shield ({ch['available_shields']} left)")
        badges = " • ".join(m[1] for m in ch["achieved_milestones"]) if ch["achieved_milestones"] else "None yet"
        self.chain_sub_lbl.config(
            text=f"Next: {nxt_name} ({max(0, nxt_d - ch['current'])}d to go)  |  Unlocked: {badges}  |  Green = 100% Goal, Blue = Active, Cyan = Rest Shield"
        )
        self._draw_analytics_chain()

        self._cached_week_sessions = week_s
        self._draw_weekly_chart()
        self._draw_monthly_heatmap(month_s, month_name)
        self._draw_mission_progress_panel()

        buckets = {"Today": today_s, "Week": week_s, "Month": month_s, "All": all_s}
        for name, btn in self.filter_btns.items():
            btn.config(bg=ACCENT_WORK if name == self.log_filter else SURFACE, fg=BG if name == self.log_filter else MUTED)

        self.log_box.config(state="normal")
        self.log_box.delete("1.0", "end")
        items = list(reversed(buckets[self.log_filter]))
        if not items:
            self.log_box.insert("end", f"No sessions logged for {self.log_filter.lower()} yet.")
        else:
            for s in items:
                stamp = s["dt"].strftime("%Y-%m-%d %H:%M")
                m_part = f"  <{s['mission']}>" if s["mission"] else ""
                t_part = f"  [{s['task']}]" if s["task"] else ""
                n_part = f"  —  {s['note']}" if s["note"] else ""
                self.log_box.insert("end", f"{stamp}  ({s['minutes']:>2}m){m_part}{t_part}{n_part}\n")
        self.log_box.config(state="disabled")

    def _draw_mission_progress_panel(self):
        for w in self.mission_stats_frame.inner.winfo_children():
            w.destroy()
        missions = self._get_missions()
        if not missions:
            tk.Label(
                self.mission_stats_frame.inner,
                text="Create Thesis Missions in the Planner tab to track per-chapter completion %.",
                font=(self.ui_font, 9), bg=SURFACE, fg=MUTED, wraplength=self.s(260), justify="left"
            ).pack(anchor="w", pady=self.s(8))
            return

        for m in missions:
            logged_m = self._mission_logged_minutes(m["name"])
            target_m = max(60, m.get("target_hours", 10) * 60)
            ratio = logged_m / target_m
            row = tk.Frame(self.mission_stats_frame.inner, bg=SURFACE, pady=self.s(4))
            row.pack(fill="x", padx=(0, self.s(6)))

            top = tk.Frame(row, bg=SURFACE)
            top.pack(fill="x")
            tk.Label(top, text=m["name"], font=(self.ui_font, 9, "bold"), bg=SURFACE, fg=m["color"]).pack(side="left")
            tk.Label(
                top, text=f"{format_pct(logged_m, target_m)} ({logged_m / 60.0:.1f}/{m['target_hours']}h)",
                font=(self.mono_font, 8), bg=SURFACE, fg=FG
            ).pack(side="right")

            bc = tk.Canvas(row, height=self.s(5), bg=BG, highlightthickness=0)
            bc.pack(fill="x", pady=(self.s(3), 0))
            bc.bind("<Configure>", lambda e, cv=bc, r=ratio, col=m["color"]: self._draw_card_bar(cv, r, col))

    def _draw_card_bar(self, cv: tk.Canvas, ratio: float, color: str):
        cv.delete("all")
        w, h = max(1, cv.winfo_width()), max(1, cv.winfo_height())
        fw = int(w * min(1.0, max(0.0, ratio)))
        if fw > 0:
            cv.create_rectangle(0, 0, fw, h, fill=color, outline="")

    def _draw_analytics_chain(self):
        if not hasattr(self, "_cached_chain"):
            return
        ch = self._cached_chain
        cv = self.chain_canvas
        cv.delete("all")
        w, h = max(self.s(500), cv.winfo_width()), max(self.s(38), cv.winfo_height())
        n_days = 21
        today = date.today()
        pad_x = self.s(20)
        step = (w - 2 * pad_x) / (n_days - 1)
        cy = h * 0.42
        r = self.s(8.5)

        prev_ok = False
        for i in range(n_days):
            d = today - timedelta(days=(n_days - 1 - i))
            cx = pad_x + i * step
            mins = ch["day_mins"].get(d, 0)
            is_rest = d in ch["rest_dates"]
            is_ok = mins > 0 or is_rest
            if i > 0 and prev_ok and is_ok:
                cv.create_line(cx - step + r, cy, cx - r, cy, fill=ACCENT_WORK, width=self.s(2.5))

            if mins >= ch["goal_mins"]:
                fc, oc, sym = ACCENT_BREAK, ACCENT_BREAK, "✓"
            elif mins > 0:
                fc, oc, sym = ACCENT_WORK, ACCENT_WORK, "•"
            elif is_rest:
                fc, oc, sym = ACCENT_LONG, ACCENT_LONG, "◈"
            else:
                fc, oc, sym = BG, BORDER, ""

            tag = f"ch_{i}"
            cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=fc, outline=ACCENT_WARN if d == today else oc, width=self.s(2) if d == today else 1, tags=tag)
            if sym:
                cv.create_text(cx, cy, text=sym, font=(self.mono_font, 8, "bold"), fill=BG, tags=tag)
            if i % 3 == 0 or d == today:
                cv.create_text(cx, h - self.s(6), text="Today" if d == today else d.strftime("%d"), font=(self.mono_font, 7, "bold" if d == today else "normal"), fill=ACCENT_WARN if d == today else MUTED)

            tip = (
                f"{d.strftime('%a %b %d')}: Rest Shield"
                if (is_rest and mins == 0)
                else (f"{d.strftime('%a %b %d')}: {format_duration(mins)} ({format_pct(mins, ch['goal_mins'])})" if mins > 0 else f"{d.strftime('%a %b %d')}: No sessions")
            )
            cv.tag_bind(tag, "<Enter>", lambda e, t=tip: self.chain_hover_lbl.config(text=t, fg=ACCENT_WORK))
            prev_ok = is_ok

    def _draw_weekly_chart(self):
        if not hasattr(self, "_cached_week_sessions"):
            return
        week_s = self._cached_week_sessions
        today = date.today()
        week_start = today - timedelta(days=today.weekday())
        self.week_canvas.delete("all")
        w, h = max(self.s(240), self.week_canvas.winfo_width()), max(self.s(110), self.week_canvas.winfo_height())

        day_names = ["M", "T", "W", "T", "F", "S", "S"]
        day_totals = [sum(s["minutes"] for s in week_s if s["dt"].date() == week_start + timedelta(days=i)) for i in range(7)]
        goal_mins = max(1, self.config["daily_goal_blocks"] * self.config["work_minutes"])
        max_mins = max(day_totals + [goal_mins, 60])

        top_pad, bot_y = self.s(20), h - self.s(20)
        usable_h = max(self.s(30), bot_y - top_pad)

        goal_y = bot_y - int((goal_mins / max_mins) * usable_h)
        self.week_canvas.create_line(self.s(6), goal_y, w - self.s(6), goal_y, fill=BORDER, dash=(4, 4))
        self.week_canvas.create_text(w - self.s(6), goal_y - self.s(8), text="100%", anchor="e", font=(self.ui_font, 7), fill=MUTED)

        col_w = w / 7
        hb = min(self.s(15), int(col_w * 0.28))
        for i, mins in enumerate(day_totals):
            cx = col_w * i + col_w / 2
            bh = int((mins / max_mins) * usable_h) if mins > 0 else self.s(3)
            is_today = (week_start + timedelta(days=i)) == today
            color = ACCENT_WORK if is_today else (ACCENT_BREAK if mins >= goal_mins else (BTN_HOVER if mins > 0 else BG))
            self.week_canvas.create_rectangle(cx - hb, bot_y - bh, cx + hb, bot_y, fill=color, outline="")
            self.week_canvas.create_text(cx, h - self.s(8), text=day_names[i], font=(self.mono_font, 8, "bold" if is_today else "normal"), fill=ACCENT_WORK if is_today else MUTED)
            if mins > 0:
                self.week_canvas.create_text(cx, bot_y - bh - self.s(8), text=format_pct(mins, goal_mins), font=(self.mono_font, 7), fill=FG)

    def _draw_monthly_heatmap(self, month_sessions: list[dict], month_name: str):
        self.month_title_lbl.config(text=month_name.upper())
        self.month_hover_lbl.config(text="Hover day", fg=MUTED)
        for w in self.heatmap_frame.winfo_children():
            w.destroy()

        day_stats: dict[int, tuple[int, int]] = {}
        for s in month_sessions:
            d = s["dt"].day
            pm, pc = day_stats.get(d, (0, 0))
            day_stats[d] = (pm + s["minutes"], pc + 1)

        for col, name in enumerate(["M", "T", "W", "T", "F", "S", "S"]):
            self.heatmap_frame.columnconfigure(col, weight=1, uniform="hm")
            tk.Label(self.heatmap_frame, text=name, font=(self.mono_font, 7, "bold"), bg=SURFACE, fg=MUTED).grid(row=0, column=col)

        cal = calendar.Calendar(firstweekday=0).monthdayscalendar(self.selected_year, self.selected_month)
        today = date.today()
        goal_mins = max(45, self.config["daily_goal_blocks"] * self.config["work_minutes"])

        for r_idx, week in enumerate(cal, start=1):
            for c_idx, day_num in enumerate(week):
                if day_num == 0:
                    continue
                mins, cnt = day_stats.get(day_num, (0, 0))
                if mins == 0:
                    bg_c, fg_c = HEAT_COLORS[0], MUTED
                elif mins < goal_mins * 0.4:
                    bg_c, fg_c = HEAT_COLORS[1], FG
                elif mins < goal_mins * 0.8:
                    bg_c, fg_c = HEAT_COLORS[2], FG
                elif mins < goal_mins:
                    bg_c, fg_c = HEAT_COLORS[3], BG
                else:
                    bg_c, fg_c = HEAT_COLORS[4], BG

                is_today = (self.selected_year == today.year and self.selected_month == today.month and day_num == today.day)
                cell = tk.Frame(self.heatmap_frame, bg=ACCENT_WARN if is_today else BORDER, padx=1, pady=1)
                cell.grid(row=r_idx, column=c_idx, padx=self.s(1.5), pady=self.s(1), sticky="nsew")
                lbl = tk.Label(cell, text=str(day_num), font=(self.mono_font, 7, "bold" if is_today or mins > 0 else "normal"), bg=bg_c, fg=fg_c, pady=self.s(1.5))
                lbl.pack(fill="both", expand=True)

                d_obj = date(self.selected_year, self.selected_month, day_num)
                info = f"{d_obj.strftime('%b %d')}: {format_duration(mins)} ({format_pct(mins, goal_mins)})" if mins > 0 else f"{d_obj.strftime('%b %d')}: 0%"
                lbl.bind("<Enter>", lambda e, txt=info: self.month_hover_lbl.config(text=txt, fg=ACCENT_WORK))

    def _export_markdown(self):
        month_s = [s for s in self._sessions_cache if s["dt"].year == self.selected_year and s["dt"].month == self.selected_month]
        m_date = date(self.selected_year, self.selected_month, 1)
        filename = os.path.join(BASE_DIR, f"thesis_summary_{m_date.strftime('%Y_%m')}.md")

        total_mins = sum(s["minutes"] for s in month_s)
        all_mins = sum(s["minutes"] for s in self._sessions_cache)
        m_goal = max(1, self.config["monthly_goal_blocks"] * self.config["work_minutes"])
        t_goal = max(1, self.config["thesis_goal_hours"] * 60)
        ch = self._compute_chain_stats()

        lines = [
            f"# Thesis Study Summary — {m_date.strftime('%B %Y')}",
            "",
            f"- **Monthly Focus Time:** {format_duration(total_mins)} ({format_pct(total_mins, m_goal)} of monthly goal)",
            f"- **Completed Blocks:** {len(month_s)}",
            f"- **Overall Thesis Goal:** {all_mins / 60.0:.1f}h / {self.config['thesis_goal_hours']}h ({format_pct(all_mins, t_goal)})",
            f"- **Current / Best Chain:** {ch['current']}d / {ch['best']}d",
            "",
            "## Missions Progress",
            "",
        ]
        for m in self._get_missions():
            lm = self._mission_logged_minutes(m["name"])
            tm = max(60, m.get("target_hours", 10) * 60)
            lines.append(f"- **{m['name']}:** {lm / 60.0:.1f}h / {m['target_hours']}h ({format_pct(lm, tm)})")

        lines.extend(["", "## Session Log", ""])
        for s in month_s:
            stamp = s["dt"].strftime("%Y-%m-%d %H:%M")
            m_tag = f"**[{s['mission']}]** " if s["mission"] else ""
            task = f"{s['task']} " if s["task"] else ""
            note = f"— {s['note']}" if s["note"] else ""
            lines.append(f"- `{stamp}` ({s['minutes']}m) {m_tag}{task}{note}")

        with open(filename, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        messagebox.showinfo("Export Complete", f"Saved summary to:\n{filename}", parent=self.root)

    # =========================================================================
    # POPUPS: MANUAL LOG & SETTINGS
    # =========================================================================
    def open_manual_log(self):
        win = tk.Toplevel(self.root)
        win.title("Log Offline / Missed Session")
        win.geometry(f"{self.s(430)}x{self.s(340)}")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        tk.Label(win, text="LOG SESSION MANUALLY", font=(self.mono_font, 11, "bold"), bg=BG, fg=ACCENT_BREAK).pack(pady=(self.s(14), self.s(8)))
        form = tk.Frame(win, bg=BG, padx=self.s(24))
        form.pack(fill="both", expand=True)
        form.columnconfigure(1, weight=1)

        date_var = tk.StringVar(value=date.today().isoformat())
        mins_var = tk.StringVar(value=str(self.config["work_minutes"]))
        mission_var = tk.StringVar(value="No Mission")
        task_var = tk.StringVar()
        note_var = tk.StringVar()

        rows = [("Date (YYYY-MM-DD)", date_var), ("Duration (minutes)", mins_var), ("Task (optional)", task_var), ("Note (optional)", note_var)]
        for i, (label, var) in enumerate(rows):
            tk.Label(form, text=label, font=(self.ui_font, 9), bg=BG, fg=FG).grid(row=i, column=0, sticky="w", pady=self.s(6))
            tk.Entry(form, textvariable=var, font=(self.ui_font, 10), bg=SURFACE, fg=FG, insertbackground=FG, relief="flat").grid(
                row=i, column=1, sticky="ew", padx=(self.s(12), 0), ipady=self.s(5)
            )

        tk.Label(form, text="Mission", font=(self.ui_font, 9), bg=BG, fg=FG).grid(row=4, column=0, sticky="w", pady=self.s(6))
        m_names = ["No Mission"] + [m["name"] for m in self._get_missions()]
        om = tk.OptionMenu(form, mission_var, *m_names)
        self._style_option_menu(om, width=20)
        om.grid(row=4, column=1, sticky="ew", padx=(self.s(12), 0))

        def save():
            try:
                d = date.fromisoformat(date_var.get().strip())
                m = max(1, int(mins_var.get().strip()))
            except ValueError:
                messagebox.showerror("Invalid Input", "Enter a valid YYYY-MM-DD date and positive minutes.", parent=win)
                return
            when = datetime.combine(d, datetime.now().time().replace(microsecond=0))
            m_name = "" if mission_var.get() == "No Mission" else mission_var.get()
            self._log_session(m, m_name, task_var.get().strip(), note_var.get().strip(), when=when)
            win.destroy()
            self._refresh_analytics_ui()
            self._update_timer_display()

        tk.Button(
            win, text="Save Session", command=save, font=(self.ui_font, 10, "bold"),
            bg=ACCENT_BREAK, fg=BG, relief="flat", padx=self.s(20), pady=self.s(6), cursor="hand2"
        ).pack(pady=self.s(12))

    def open_settings(self):
        win = tk.Toplevel(self.root)
        win.title("Settings")
        win.geometry(f"{self.s(600)}x{self.s(490)}")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        tk.Label(win, text="SETTINGS", font=(self.mono_font, 12, "bold"), bg=BG, fg=ACCENT_WORK).pack(pady=(self.s(14), self.s(8)))

        body = tk.Frame(win, bg=BG, padx=self.s(24))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1, uniform="s")
        body.columnconfigure(1, weight=1, uniform="s")

        left = tk.Frame(body, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, self.s(14)))
        left.columnconfigure(0, weight=1)

        vars_map = {}
        fields = [
            ("Focus (min)", "work_minutes"),
            ("Short Break (min)", "short_break_minutes"),
            ("Long Break (min)", "long_break_minutes"),
            ("Blocks to Long Break", "cycles_before_long_break"),
            ("Daily Goal (blocks)", "daily_goal_blocks"),
            ("Weekly Goal (blocks)", "weekly_goal_blocks"),
            ("Monthly Goal (blocks)", "monthly_goal_blocks"),
            ("Thesis Goal (hours)", "thesis_goal_hours"),
            ("Wallpaper Dim (25–85%)", "wallpaper_dim_percent"),
        ]
        for i, (label, key) in enumerate(fields):
            tk.Label(left, text=label, font=(self.ui_font, 9), bg=BG, fg=FG).grid(row=i, column=0, sticky="w", pady=self.s(5))
            v = tk.StringVar(value=str(self.config[key]))
            tk.Entry(left, textvariable=v, width=7, font=(self.mono_font, 10), bg=SURFACE, fg=FG, insertbackground=FG, relief="flat", justify="center").grid(
                row=i, column=1, sticky="e", ipady=self.s(3)
            )
            vars_map[key] = v

        right = tk.Frame(body, bg=BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(self.s(14), 0))

        clock_labels = {"dial_time": "Sweeping Dial + Time", "dial_pure": "Pure Sweeping Dial", "digital": "Digital Countdown"}
        clock_rev = {v: k for k, v in clock_labels.items()}
        clock_var = tk.StringVar(value=clock_labels.get(self.config["clock_style"], "Sweeping Dial + Time"))

        tk.Label(right, text="Clock Display", font=(self.ui_font, 9, "bold"), bg=BG, fg=ACCENT_WORK).pack(anchor="w", pady=(self.s(4), self.s(3)))
        c_om = tk.OptionMenu(right, clock_var, *clock_labels.values())
        self._style_option_menu(c_om, width=22)
        c_om.pack(fill="x", pady=(0, self.s(12)))

        wp_labels = {"wikimedia": "Wikimedia Picture of the Day", "local": "Local Folder (wallpapers/custom)", "none": "Solid Theme (No Photo)"}
        wp_rev = {v: k for k, v in wp_labels.items()}
        wp_var = tk.StringVar(value=wp_labels.get(self.config["wallpaper_source"], "Wikimedia Picture of the Day"))

        tk.Label(right, text="Daily Wallpaper Pack", font=(self.ui_font, 9, "bold"), bg=BG, fg=ACCENT_WORK).pack(anchor="w", pady=(0, self.s(3)))
        w_om = tk.OptionMenu(right, wp_var, *wp_labels.values())
        self._style_option_menu(w_om, width=22)
        w_om.pack(fill="x", pady=(0, self.s(14)))

        sound_var = tk.BooleanVar(value=self.config["sound_enabled"])
        notif_var = tk.BooleanVar(value=self.config["notifications_enabled"])
        auto_brk_var = tk.BooleanVar(value=self.config["auto_start_breaks"])
        auto_foc_var = tk.BooleanVar(value=self.config["auto_start_focus"])

        chk = {"font": (self.ui_font, 9), "bg": BG, "fg": FG, "selectcolor": SURFACE, "activebackground": BG, "activeforeground": FG}
        tk.Checkbutton(right, text="Play chime when timer ends", variable=sound_var, **chk).pack(anchor="w", pady=self.s(3))
        tk.Checkbutton(right, text="Windows desktop notifications", variable=notif_var, **chk).pack(anchor="w", pady=self.s(3))
        tk.Checkbutton(right, text="Auto-start breaks", variable=auto_brk_var, **chk).pack(anchor="w", pady=self.s(3))
        tk.Checkbutton(right, text="Auto-start next focus block", variable=auto_foc_var, **chk).pack(anchor="w", pady=self.s(3))

        tk.Button(
            right, text="Test Sound & Notification",
            command=lambda: self._notify("Thesis Pomodoro Test", "Sound and Windows notifications are working!"),
            font=(self.ui_font, 9), bg=BTN, fg=ACCENT_BREAK, relief="flat", bd=0, padx=self.s(12), pady=self.s(5), cursor="hand2"
        ).pack(anchor="w", pady=(self.s(14), 0))

        def save():
            prev_src = self.config["wallpaper_source"]
            prev_dim = self.config["wallpaper_dim_percent"]
            try:
                for key, var in vars_map.items():
                    val = int(var.get().strip())
                    self.config[key] = max(25, min(85, val)) if key == "wallpaper_dim_percent" else max(1, val)
            except ValueError:
                messagebox.showerror("Invalid Input", "Please enter valid whole numbers.", parent=win)
                return

            self.config["clock_style"] = clock_rev[clock_var.get()]
            self.config["wallpaper_source"] = wp_rev[wp_var.get()]
            self.config["sound_enabled"] = sound_var.get()
            self.config["notifications_enabled"] = notif_var.get()
            self.config["auto_start_breaks"] = auto_brk_var.get()
            self.config["auto_start_focus"] = auto_foc_var.get()
            self._save_config()

            if not self.running:
                self.block_total = float(self._mode_duration(self.mode))
                self.remaining = self.block_total
            self._dial_cache_key = None
            self._update_timer_display()

            if self.config["wallpaper_source"] != prev_src:
                self.config["wallpaper_index"] = 0
                self._save_config()
                self._load_wallpaper_async(0)
            elif self.config["wallpaper_dim_percent"] != prev_dim:
                self._wp_last_size = (0, 0)
                self._render_wallpaper_for_canvas()

            if self.current_view == "analytics":
                self._refresh_analytics_ui()
            win.destroy()

        tk.Button(
            win, text="Save Settings", command=save, font=(self.ui_font, 10, "bold"),
            bg=ACCENT_WORK, fg=BG, relief="flat", padx=self.s(26), pady=self.s(7), cursor="hand2"
        ).pack(pady=self.s(14))


    def open_intro(self, mark_seen: bool = False):
        """First-launch welcome tour (also re-openable anytime via the Guide button)."""
        win = tk.Toplevel(self.root)
        win.title("Welcome to Thesis Pomodoro")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.root)
        win.grab_set()

        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        ww = min(self.s(640), max(480, int(sw * 0.74)))
        wh = min(self.s(540), max(430, int(sh * 0.82)))
        wx = max(0, (sw - ww) // 2)
        wy = max(0, (sh - wh) // 2)
        win.geometry(f"{ww}x{wh}+{wx}+{wy}")

        slides = [
            {
                "eyebrow": "WELCOME  •  1 / 4",
                "title": "Hey, fellow traveler!",
                "accent": ACCENT_WORK,
                "intro": (
                    "Hey fellow traveler who wants to keep track of their time!\n\n"
                    "Welcome to Thesis Pomodoro — a quiet, distraction-free study timer "
                    "built for deep focus blocks and seeing big projects through to the finish line."
                ),
                "bullets": [
                    ("100% Local & Private", "No accounts, no subscriptions, no cloud tracking — your data stays right on your PC."),
                    ("Built for Deep Work", "Defaults to 45-minute focus blocks with short & long breaks (fully customizable in Settings)."),
                ],
                "outro": "Take 20 seconds for a quick tour, or hit Skip to start your first block.",
            },
            {
                "eyebrow": "FOCUS & ATMOSPHERE  •  2 / 4",
                "title": "Focus Without the Clutter",
                "accent": ACCENT_BREAK,
                "intro": "Your main screen stays calm so you can get straight into flow:",
                "bullets": [
                    ("Sweeping Clock Dial", "Click the clock anytime to switch between Dial + Time, Pure Dial (no numbers), or Digital."),
                    ("Daily Nature Wallpapers", "A fresh high-res Wikimedia Picture of the Day greets you every morning — click '↻ Photo' to browse or use your own folder in Settings."),
                    ("Notes, +5 min & Mini Mode", "Jot a quick note for each session, add +5 min mid-block if you're on a roll, or press M for a floating corner timer."),
                ],
                "outro": "Tip: Press Space to start or pause, and F11 / Esc to toggle fullscreen.",
            },
            {
                "eyebrow": "MISSIONS, PLANS & CHAIN  •  3 / 4",
                "title": "Plan the Work, Keep the Chain Alive",
                "accent": ACCENT_WARN,
                "intro": "Press 2 for Missions & Plan, and 3 for Analytics:",
                "bullets": [
                    ("Missions & Daily/Weekly Planner", "Create color-coded Missions with target hours & deadlines, plan concrete daily blocks, and pin one active task straight to the timer."),
                    ("Daily Chain & Rest Shields", "Every day you log a block extends your chain. Taking a planned day off? Spend an earned Rest Shield (+1 per 5 study days) so your chain stays intact."),
                    ("Goal % & Monthly Summaries", "Watch your Daily, Weekly, Monthly, and overall Goal percentages climb, inspect your heatmap, and export clean Markdown logs."),
                ],
                "outro": "Tip: Double-click any task in the Planner to edit it, or use '+ Log Session' for offline reading.",
            },
            {
                "eyebrow": "BEFORE YOU BEGIN  •  4 / 4",
                "title": "One Last Thing",
                "accent": ACCENT_LONG,
                "intro": (
                    "Open Settings anytime to tune your block lengths, daily/weekly goals, "
                    "and test your desktop notifications.\n\n"
                    "For any bugs and ideas, please write to me! If you don't have my number, "
                    "then it turns out this app was successful enough!\n\n"
                    "Wish you the best with your journey of time tracking."
                ),
                "bullets": [],
                "outro": "You can replay this guide anytime from the 'Guide' button in the top bar.",
            },
        ]

        state = {"idx": 0}

        outer = tk.Frame(win, bg=BORDER, padx=1, pady=1)
        outer.pack(fill="both", expand=True, padx=self.s(18), pady=self.s(18))
        card = tk.Frame(outer, bg=SURFACE, padx=self.s(26), pady=self.s(22))
        card.pack(fill="both", expand=True)

        eyebrow_lbl = tk.Label(card, text="", font=(self.mono_font, 9, "bold"), bg=SURFACE, fg=MUTED)
        eyebrow_lbl.pack(anchor="w")

        title_lbl = tk.Label(card, text="", font=(self.ui_font, 18, "bold"), bg=SURFACE, fg=ACCENT_WORK)
        title_lbl.pack(anchor="w", pady=(self.s(4), self.s(12)))

        body_frame = tk.Frame(card, bg=SURFACE)
        body_frame.pack(fill="both", expand=True)

        # Bottom Navigation Row
        tk.Frame(card, bg=BORDER, height=1).pack(fill="x", pady=(self.s(12), self.s(12)))
        nav = tk.Frame(card, bg=SURFACE)
        nav.pack(fill="x", side="bottom")

        def finish():
            if mark_seen and not self.config.get("has_seen_intro", False):
                self.config["has_seen_intro"] = True
                self._save_config()
            if win.winfo_exists():
                win.destroy()

        skip_btn = tk.Button(
            nav, text="Skip", command=finish, font=(self.ui_font, 9),
            bg=SURFACE, fg=MUTED, activebackground=SURFACE, activeforeground=FG,
            relief="flat", bd=0, padx=self.s(8), pady=self.s(5), cursor="hand2"
        )
        skip_btn.pack(side="left")

        right_btns = tk.Frame(nav, bg=SURFACE)
        right_btns.pack(side="right")

        next_btn = tk.Button(
            right_btns, text="Next  →", font=(self.ui_font, 10, "bold"),
            bg=ACCENT_WORK, fg=BG, activebackground=FG, activeforeground=BG,
            relief="flat", bd=0, padx=self.s(18), pady=self.s(6), cursor="hand2"
        )
        next_btn.pack(side="right")

        back_btn = tk.Button(
            right_btns, text="←  Back", font=(self.ui_font, 10),
            bg=BTN, fg=FG, activebackground=BTN_HOVER, activeforeground=FG,
            relief="flat", bd=0, padx=self.s(14), pady=self.s(6), cursor="hand2"
        )
        back_btn.pack(side="right", padx=(0, self.s(8)))

        dots_lbl = tk.Label(nav, text="", font=(self.mono_font, 11), bg=SURFACE, fg=ACCENT_WORK)
        dots_lbl.pack(side="left", expand=True)

        wrap_px = ww - self.s(96)

        def render_slide():
            i = state["idx"]
            sl = slides[i]
            eyebrow_lbl.config(text=sl["eyebrow"])
            title_lbl.config(text=sl["title"], fg=sl["accent"])

            for child in body_frame.winfo_children():
                child.destroy()

            if sl["intro"]:
                tk.Label(
                    body_frame, text=sl["intro"], font=(self.ui_font, 10),
                    bg=SURFACE, fg=FG, wraplength=wrap_px, justify="left", anchor="w"
                ).pack(fill="x", pady=(0, self.s(10)))

            for head, desc in sl["bullets"]:
                row = tk.Frame(body_frame, bg=BG, padx=self.s(12), pady=self.s(8))
                row.pack(fill="x", pady=self.s(4))
                tk.Label(
                    row, text=f"●  {head}", font=(self.ui_font, 9, "bold"),
                    bg=BG, fg=sl["accent"], anchor="w"
                ).pack(fill="x")
                tk.Label(
                    row, text=desc, font=(self.ui_font, 9),
                    bg=BG, fg=FG, wraplength=wrap_px - self.s(24), justify="left", anchor="w"
                ).pack(fill="x", pady=(self.s(2), 0))

            if sl["outro"]:
                tk.Label(
                    body_frame, text=sl["outro"], font=(self.ui_font, 9, "italic"),
                    bg=SURFACE, fg=MUTED, wraplength=wrap_px, justify="left", anchor="w"
                ).pack(fill="x", side="bottom", pady=(self.s(8), 0))

            dots = "  ".join("●" if k == i else "○" for k in range(len(slides)))
            dots_lbl.config(text=dots, fg=sl["accent"])

            if i == 0:
                back_btn.pack_forget()
            else:
                back_btn.pack(side="right", padx=(0, self.s(8)))

            if i == len(slides) - 1:
                next_btn.config(text="Start Focusing", bg=sl["accent"], command=finish)
                skip_btn.config(text="")
                skip_btn.config(state="disabled")
            else:
                next_btn.config(text="Next  →", bg=sl["accent"], command=go_next)
                skip_btn.config(text="Skip", state="normal")

        def go_next(_event=None):
            if state["idx"] < len(slides) - 1:
                state["idx"] += 1
                render_slide()
            else:
                finish()

        def go_back(_event=None):
            if state["idx"] > 0:
                state["idx"] -= 1
                render_slide()

        back_btn.config(command=go_back)
        win.bind("<Right>", go_next)
        win.bind("<Return>", go_next)
        win.bind("<Left>", go_back)
        win.bind("<Escape>", lambda e: finish())
        win.protocol("WM_DELETE_WINDOW", finish)

        render_slide()


def main():
    enable_high_dpi()
    root = tk.Tk()
    ThesisPomodoroApp(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        err_text = traceback.format_exc()
        err_path = os.path.join(BASE_DIR, "error_log.txt")
        try:
            with open(err_path, "w", encoding="utf-8") as ef:
                ef.write(err_text)
        except Exception:
            pass
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror(
                "Thesis Pomodoro Error",
                f"Thesis Pomodoro ran into an error and saved details to:\n{err_path}\n\n{err_text[-600:]}",
            )
        except Exception:
            print(err_text, file=sys.stderr)
        sys.exit(1)
