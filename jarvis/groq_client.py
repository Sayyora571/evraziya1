import json
from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL

client = Groq(api_key=GROQ_API_KEY)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "run_shell",
            "description": "Run a shell command on the Mac and return stdout, stderr, and exit code.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "The shell command to execute."},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "take_screenshot",
            "description": "Capture a screenshot of the Mac screen and send it to chat.",
            "parameters": {
                "type": "object",
                "properties": {
                    "display": {"type": "integer", "description": "Display number (1-based). Omit for default."},
                    "region": {"type": "string", "description": "Capture region as 'x,y,width,height'. Omit for full screen."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file from disk and send its contents to chat.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Absolute or ~ path to the file."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "List the contents of a directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Directory path."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "move_file",
            "description": "Move or rename a file or directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "src": {"type": "string"},
                    "dst": {"type": "string"},
                },
                "required": ["src", "dst"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "copy_file",
            "description": "Copy a file or directory.",
            "parameters": {
                "type": "object",
                "properties": {
                    "src": {"type": "string"},
                    "dst": {"type": "string"},
                },
                "required": ["src", "dst"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_file",
            "description": "Delete a file or directory. DANGEROUS — requires user confirmation before executing.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "download_url",
            "description": "Download a URL to a local path on the Mac.",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "dest": {"type": "string", "description": "Local destination path."},
                },
                "required": ["url", "dest"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_app",
            "description": "Open a macOS application by name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_name": {"type": "string", "description": "App name as it appears in /Applications, e.g. 'Safari'."},
                },
                "required": ["app_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "quit_app",
            "description": "Quit a macOS application gracefully.",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_name": {"type": "string"},
                },
                "required": ["app_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_volume",
            "description": "Set the Mac output volume (0–100).",
            "parameters": {
                "type": "object",
                "properties": {
                    "level": {"type": "integer", "description": "Volume level 0-100."},
                },
                "required": ["level"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "media_control",
            "description": "Control media playback: play/pause, next track, or previous track.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["play_pause", "next", "previous"],
                    },
                },
                "required": ["action"],
            },
        },
    },
]

SYSTEM_PROMPT = (
    "You are JARVIS, a personal macOS remote-control assistant. "
    "The user controls their Mac remotely via Telegram. "
    "You have tools to run shell commands, take screenshots, manage files, "
    "and control apps and media. "
    "Always prefer tool calls over guessing. "
    "Be concise in replies. Report tool results clearly. "
    "If a tool fails, explain why and suggest a fix."
)


def run_tool_loop(messages: list) -> tuple[str, list]:
    """
    Run the Groq tool-calling loop.
    Returns (final_text_reply, updated_messages).
    """
    msgs = [{"role": "system", "content": SYSTEM_PROMPT}] + messages

    while True:
        response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=msgs,
            tools=TOOLS,
            tool_choice="auto",
            max_tokens=2048,
        )

        msg = response.choices[0].message
        msgs.append(msg.model_dump(exclude_none=True))

        if not msg.tool_calls:
            return msg.content or "", messages + [{"role": "assistant", "content": msg.content}]

        # Collect tool calls that need execution; return them for agent.py to handle
        return msg.content, (messages, msg.tool_calls, msgs)


def continue_after_tool_results(msgs: list, tool_results: list) -> tuple[str, list]:
    """
    After tool results are appended to msgs, continue the loop.
    tool_results: list of {"tool_call_id": ..., "content": ...}
    """
    for tr in tool_results:
        msgs.append({
            "role": "tool",
            "tool_call_id": tr["tool_call_id"],
            "content": tr["content"],
        })

    while True:
        response = client.chat.completions.create(
            model=GROQ_MODEL,
            messages=msgs,
            tools=TOOLS,
            tool_choice="auto",
            max_tokens=2048,
        )

        msg = response.choices[0].message
        msgs.append(msg.model_dump(exclude_none=True))

        if not msg.tool_calls:
            return msg.content or "", msgs

        return msg.content, (msgs, msg.tool_calls, msgs)
