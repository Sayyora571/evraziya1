import subprocess
import os

SCREENSHOT_PATH = "/tmp/jarvis_shot.png"

def take_screenshot(display: int = None, region: str = None) -> dict:
    """
    Capture screen. region format: "x,y,width,height"
    Returns {"path": ..., "error": ...}
    """
    cmd = ["screencapture", "-x"]

    if display is not None:
        cmd += ["-D", str(display)]

    if region:
        try:
            x, y, w, h = [int(v.strip()) for v in region.split(",")]
            cmd += ["-R", f"{x},{y},{w},{h}"]
        except ValueError:
            return {"path": None, "error": f"Invalid region format '{region}'. Use: x,y,width,height"}

    cmd.append(SCREENSHOT_PATH)

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        if result.returncode != 0:
            return {"path": None, "error": result.stderr or "screencapture failed"}
        if not os.path.exists(SCREENSHOT_PATH):
            return {"path": None, "error": "Screenshot file not created. Check Screen Recording permission."}
        return {"path": SCREENSHOT_PATH, "error": None}
    except subprocess.TimeoutExpired:
        return {"path": None, "error": "Screenshot timed out"}
    except Exception as e:
        return {"path": None, "error": str(e)}

def print_permission_instructions():
    print(
        "\n[JARVIS] Screen Recording permission required:\n"
        "  System Settings > Privacy & Security > Screen Recording\n"
        "  Add: Terminal (or the Python binary you are using)\n"
        "  Then restart this process.\n"
    )
