import os
import shutil
import subprocess
from config import MAX_OUTPUT_CHARS

def read_file(path: str) -> dict:
    try:
        path = os.path.expanduser(path)
        if not os.path.exists(path):
            return {"content": None, "error": f"File not found: {path}"}
        return {"path": path, "error": None}
    except Exception as e:
        return {"path": None, "error": str(e)}

def list_dir(path: str) -> dict:
    try:
        path = os.path.expanduser(path)
        entries = os.listdir(path)
        entries.sort()
        listing = "\n".join(entries)
        if len(listing) > MAX_OUTPUT_CHARS:
            listing = listing[:MAX_OUTPUT_CHARS] + "\n... (truncated)"
        return {"listing": listing, "error": None}
    except Exception as e:
        return {"listing": None, "error": str(e)}

def move_file(src: str, dst: str) -> dict:
    try:
        src = os.path.expanduser(src)
        dst = os.path.expanduser(dst)
        shutil.move(src, dst)
        return {"success": True, "error": None}
    except Exception as e:
        return {"success": False, "error": str(e)}

def copy_file(src: str, dst: str) -> dict:
    try:
        src = os.path.expanduser(src)
        dst = os.path.expanduser(dst)
        shutil.copy2(src, dst)
        return {"success": True, "error": None}
    except Exception as e:
        return {"success": False, "error": str(e)}

def delete_file(path: str) -> dict:
    try:
        path = os.path.expanduser(path)
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
        return {"success": True, "error": None}
    except Exception as e:
        return {"success": False, "error": str(e)}

def download_url(url: str, dest: str) -> dict:
    try:
        dest = os.path.expanduser(dest)
        result = subprocess.run(
            ["curl", "-L", "-o", dest, url],
            capture_output=True, text=True, timeout=120
        )
        if result.returncode != 0:
            return {"success": False, "error": result.stderr}
        return {"success": True, "path": dest, "error": None}
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "Download timed out"}
    except Exception as e:
        return {"success": False, "error": str(e)}

def save_telegram_file(file_bytes: bytes, dest: str) -> dict:
    try:
        dest = os.path.expanduser(dest)
        os.makedirs(os.path.dirname(dest) if os.path.dirname(dest) else ".", exist_ok=True)
        with open(dest, "wb") as f:
            f.write(file_bytes)
        return {"success": True, "path": dest, "error": None}
    except Exception as e:
        return {"success": False, "error": str(e)}
