"""
One-click Windows installer for Thesis Pomodoro (no PyInstaller needed).
Runs via your existing Python 3 using pythonw.exe (windowless native launch).
"""
import os
import shutil
import subprocess
import sys


def create_shortcut(lnk_path: str, target_exe: str, arguments: str, work_dir: str, icon_path: str):
    """Create a Windows .lnk shortcut using env vars so path quoting never breaks."""
    ps_cmd = (
        "$wsh = New-Object -ComObject WScript.Shell; "
        "$sc = $wsh.CreateShortcut($env:TP_LNK); "
        "$sc.TargetPath = $env:TP_TARGET; "
        "$sc.Arguments = $env:TP_ARGS; "
        "$sc.WorkingDirectory = $env:TP_WORKDIR; "
        "$sc.IconLocation = $env:TP_ICON; "
        "$sc.Description = 'Thesis Pomodoro — Study Timer, Missions & Analytics'; "
        "$sc.Save()"
    )
    env = os.environ.copy()
    env.update({
        "TP_LNK": lnk_path,
        "TP_TARGET": target_exe,
        "TP_ARGS": arguments,
        "TP_WORKDIR": work_dir,
        "TP_ICON": icon_path,
    })
    res = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
        env=env,
        capture_output=True,
        text=True,
    )
    if res.returncode != 0 or not os.path.isfile(lnk_path):
        raise RuntimeError(f"Failed to create shortcut {lnk_path}: {res.stderr.strip()}")


def get_desktop_dir() -> str:
    """Resolve real Desktop folder (works even when OneDrive redirects Desktop)."""
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
        capture_output=True,
        text=True,
    )
    desk = res.stdout.strip()
    if desk and os.path.isdir(desk):
        return desk
    return os.path.join(os.path.expanduser("~"), "Desktop")


def main():
    print("=============================================")
    print("   Thesis Pomodoro - Easy Windows Installer")
    print("=============================================\n")

    src_dir = os.path.dirname(os.path.abspath(__file__))
    py_exe = sys.executable
    pyw_exe = os.path.join(os.path.dirname(py_exe), "pythonw.exe")
    if not os.path.isfile(pyw_exe):
        pyw_exe = py_exe

    print(f"[1/4] Python detected : {py_exe}")
    print(f"      Windowless host : {pyw_exe}")

    # Step 2: Ensure Pillow is installed (optional, for 2x anti-aliased dial + fast wallpaper)
    print("\n[2/4] Checking Pillow (for high-res sweeping dial & wallpapers)...")
    try:
        import PIL  # noqa: F401
        print("      Pillow is already installed.")
    except ImportError:
        print("      Installing Pillow...")
        res = subprocess.run([py_exe, "-m", "pip", "install", "--user", "pillow"])
        if res.returncode == 0:
            print("      Pillow installed successfully.")
        else:
            print("      [Note] Could not install Pillow right now; app will still run with built-in vector dial.")

    # Step 3: Copy app files to %LOCALAPPDATA%\ThesisPomodoro (preserving user logs/planner)
    local_app = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    install_dir = os.path.join(local_app, "ThesisPomodoro")
    os.makedirs(install_dir, exist_ok=True)

    src_pom = os.path.join(src_dir, "pomodoro.py")
    src_ico = os.path.join(src_dir, "app.ico")
    if not os.path.isfile(src_pom):
        print(f"\n[ERROR] Could not find pomodoro.py in {src_dir}")
        sys.exit(1)

    dst_pom = os.path.join(install_dir, "pomodoro.py")
    dst_ico = os.path.join(install_dir, "app.ico")
    shutil.copy2(src_pom, dst_pom)
    if os.path.isfile(src_ico):
        shutil.copy2(src_ico, dst_ico)
    else:
        dst_ico = pyw_exe

    print(f"\n[3/4] Installed app files to:\n      {install_dir}")

    # Step 4: Create verified Desktop & Start Menu shortcuts
    print("\n[4/4] Creating Desktop & Start Menu shortcuts...")
    desktop_lnk = os.path.join(get_desktop_dir(), "Thesis Pomodoro.lnk")
    start_menu_dir = os.path.join(
        os.environ.get("APPDATA", os.path.expanduser("~")),
        "Microsoft", "Windows", "Start Menu", "Programs",
    )
    start_lnk = os.path.join(start_menu_dir, "Thesis Pomodoro.lnk")

    args = f'"{dst_pom}"'
    create_shortcut(desktop_lnk, pyw_exe, args, install_dir, dst_ico)
    if os.path.isdir(start_menu_dir):
        create_shortcut(start_lnk, pyw_exe, args, install_dir, dst_ico)

    print(f"      Desktop shortcut : {desktop_lnk}")
    print(f"      Shortcut target  : {pyw_exe} {args}")
    if os.path.isfile(start_lnk):
        print(f"      Start Menu       : {start_lnk}")

    print("\n=============================================")
    print("   ALL DONE! Launching Thesis Pomodoro...")
    print("=============================================")
    print("Tip: Once open, right-click its icon on your taskbar -> 'Pin to taskbar'.\n")

    subprocess.Popen([pyw_exe, dst_pom], cwd=install_dir)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\n[ERROR] Installation failed: {exc}")
        sys.exit(1)
