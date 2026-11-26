"""Read-only, offline I0 inventory; no capture, ADB daemon or installation."""
import ctypes
import importlib.metadata
import json
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def command(args):
    try:
        result = subprocess.run(args, capture_output=True, timeout=15)
        return {"command": args, "exit_code": result.returncode,
                "stdout": result.stdout.decode("utf-8", errors="replace").strip(),
                "stderr": result.stderr.decode("utf-8", errors="replace").strip()}
    except (OSError, subprocess.TimeoutExpired) as error:
        return {"command": args, "error": str(error)}


def main():
    if sys.platform != "win32":
        raise SystemExit("This inventory targets Windows; no capture is performed.")
    import winreg

    def registry(path, name):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
                return winreg.QueryValueEx(key, name)[0]
        except OSError as error:
            return {"error": str(error)}

    class Memory(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong) for name in
            ("physical", "available", "page", "available_page", "virtual",
             "available_virtual", "extended")]

    memory = Memory()
    memory.length = ctypes.sizeof(memory)
    memory_ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory))
    versions = {}
    for name in ("numpy", "Pillow", "onnxruntime", "opencv-python", "windows-capture", "psutil"):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    tools = {name: shutil.which(name) for name in
             ("git", "python", "rustc", "cargo", "cl", "cmake", "adb", "scrcpy", "ffmpeg")}
    commands = [command([sys.executable, "--version"])]
    for name, args in (("git", ["--version"]), ("cmake", ["--version"]),
                       ("nvidia-smi", ["--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"])):
        executable = shutil.which(name)
        if executable:
            commands.append(command([executable, *args]))
    adb = Path(r"D:\leidian\LDPlayer14\adb.exe")
    if adb.is_file():
        commands.append(command([str(adb), "version"]))  # does not start an ADB server
    result = {
        "schema_version": 1, "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "kind": "environment_inventory", "platform": platform.platform(),
        "cpu": registry(r"HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString"),
        "physical_memory_bytes": memory.physical if memory_ok else None,
        "disk_D": shutil.disk_usage("D:\\")._asdict(), "tools_on_path": tools,
        "installed_distribution_versions": versions, "commands": commands,
        "limits": ["No game pixels or private emulator files read", "No network or installation",
                   "PATH absence does not prove uninstalled", "RAM speed and GUI capture not verified"]}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
