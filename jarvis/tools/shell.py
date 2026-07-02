import subprocess
import re
from config import MAX_OUTPUT_CHARS

DANGEROUS_PATTERNS = [
    r"\brm\b",
    r"\bsudo\b",
    r"\bdd\b",
    r"\bmkfs\b",
    r":\(\)\{",          # fork bomb
    r">\s*/dev/",        # redirect to device
    r">\s*/etc/",        # redirect to system files
    r"\bshred\b",
    r"\bmv\b.+/dev/null",
]

def is_dangerous(command: str) -> bool:
    for pattern in DANGEROUS_PATTERNS:
        if re.search(pattern, command):
            return True
    return False

def run_shell(command: str) -> dict:
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        output = result.stdout + result.stderr
        truncated = False
        if len(output) > MAX_OUTPUT_CHARS:
            output = output[:MAX_OUTPUT_CHARS]
            truncated = True
        return {
            "stdout": result.stdout[:MAX_OUTPUT_CHARS] if len(result.stdout) <= MAX_OUTPUT_CHARS else result.stdout[:MAX_OUTPUT_CHARS],
            "stderr": result.stderr,
            "exit_code": result.returncode,
            "output": output,
            "truncated": truncated,
        }
    except subprocess.TimeoutExpired:
        return {"output": "Command timed out after 60 seconds.", "exit_code": -1, "truncated": False}
    except Exception as e:
        return {"output": f"Error: {e}", "exit_code": -1, "truncated": False}
