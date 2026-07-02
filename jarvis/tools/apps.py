import subprocess

def open_app(app_name: str) -> dict:
    try:
        result = subprocess.run(["open", "-a", app_name], capture_output=True, text=True, timeout=10)
        if result.returncode != 0:
            return {"success": False, "error": result.stderr}
        return {"success": True, "error": None}
    except Exception as e:
        return {"success": False, "error": str(e)}

def quit_app(app_name: str) -> dict:
    script = f'quit app "{app_name}"'
    return _osascript(script)

def set_volume(level: int) -> dict:
    level = max(0, min(100, level))
    script = f"set volume output volume {level}"
    return _osascript(script)

def media_play_pause() -> dict:
    return _osascript('tell application "System Events" to key code 49 using {command down}')

def media_next() -> dict:
    return _key_code(124)  # right arrow -> next track via media key simulation

def media_previous() -> dict:
    return _key_code(123)

def _osascript(script: str) -> dict:
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode != 0:
            return {"success": False, "error": result.stderr.strip()}
        return {"success": True, "output": result.stdout.strip(), "error": None}
    except Exception as e:
        return {"success": False, "error": str(e)}

def _key_code(code: int) -> dict:
    script = f'tell application "System Events" to key code {code}'
    return _osascript(script)

def media_control(action: str) -> dict:
    """action: play_pause | next | previous"""
    # Use NowPlaying CLI if available, fall back to osascript key codes
    actions = {
        "play_pause": lambda: _osascript(
            'tell application "System Events" to keystroke "" using {}'
        ),
        "next": lambda: _osascript(
            'tell application "System Events" to key code 124 using {command down}'
        ),
        "previous": lambda: _osascript(
            'tell application "System Events" to key code 123 using {command down}'
        ),
    }
    if action not in actions:
        return {"success": False, "error": f"Unknown action: {action}. Use play_pause, next, or previous."}
    return actions[action]()

def print_permission_instructions():
    print(
        "\n[JARVIS] Accessibility permission required for app/media control:\n"
        "  System Settings > Privacy & Security > Accessibility\n"
        "  Add: Terminal (or the Python binary you are using)\n"
        "  Then restart this process.\n"
    )
