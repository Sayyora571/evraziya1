# JARVIS — macOS Remote Control via Telegram

Control your Mac from your phone via Telegram, powered by Groq (llama-3.3-70b-versatile).

## What it does

- **Shell**: Run any command, get stdout/stderr back in chat
- **Screenshots**: See your screen from anywhere
- **Files**: Read, move, copy, delete, download URLs, upload via chat
- **Apps & Media**: Open/quit apps, set volume, play/pause/skip

---

## 1. Prerequisites

- macOS 12+ (Ventura or later recommended)
- Python 3.11+
- A Telegram bot token from [@BotFather](https://t.me/BotFather)
- Your Telegram numeric user ID (from [@userinfobot](https://t.me/userinfobot))
- A [Groq API key](https://console.groq.com/)

---

## 2. Install dependencies

```bash
cd jarvis
pip3 install -r requirements.txt
```

---

## 3. Configure `.env`

Copy the example and fill in your values:

```bash
cp .env.example .env
```

Edit `.env`:

```
TELEGRAM_BOT_TOKEN=<your bot token from BotFather>
GROQ_API_KEY=<your Groq key>
ALLOWED_USER_ID=<your numeric Telegram user ID>
```

**Never commit `.env` — it's in `.gitignore`.**

---

## 4. macOS Permissions (required)

### Screen Recording (for screenshots)

1. Open **System Settings → Privacy & Security → Screen Recording**
2. Add **Terminal** (or your Python binary, e.g. `/usr/local/bin/python3`)
3. Toggle it ON
4. Restart JARVIS after granting

### Accessibility (for app/media control)

1. Open **System Settings → Privacy & Security → Accessibility**
2. Add **Terminal** (or your Python binary)
3. Toggle it ON
4. Restart JARVIS after granting

JARVIS prints a reminder about these on startup.

---

## 5. Test locally

```bash
cd jarvis
python3 agent.py
```

Send a message to your bot. Verify:

1. **Auth gate**: message from a different Telegram account → bot ignores it (check terminal log)
2. **Shell**: send `list /tmp` or `what files are in /tmp` → bot runs `ls /tmp` and replies
3. **Screenshot**: send `take a screenshot` → bot sends a photo
4. **File**: send `read the file /etc/hosts` → bot sends it as a document
5. **App**: send `open Safari` → Safari opens on Mac
6. **Volume**: send `set volume to 30` → Mac volume changes
7. **Dangerous command**: send `delete /tmp/test.txt` → bot asks for confirmation; reply `YES` to proceed or anything else to cancel

---

## 6. Sleep prevention

By default macOS sleeps when the lid is closed. JARVIS would die.

**Quick fix** (run manually):

```bash
caffeinate -s python3 agent.py
```

`caffeinate -s` keeps the system awake while the agent is running.

**Permanent fix**: use launchd (see next section) — the plist already wraps the command in `caffeinate -s`.

---

## 7. Auto-start with launchd

### Edit the plist

Open `com.sayyora.jarvis.plist` and replace both `REPLACE_WITH_FULL_PATH_TO` placeholders with the actual absolute path to your `jarvis/` directory. Example:

```xml
<string>/Users/yourname/projects/jarvis/agent.py</string>
...
<string>/Users/yourname/projects/jarvis</string>
```

### Install

```bash
# Copy plist to LaunchAgents
cp com.sayyora.jarvis.plist ~/Library/LaunchAgents/

# Load it (starts immediately + runs at every login)
launchctl load ~/Library/LaunchAgents/com.sayyora.jarvis.plist
```

### Verify

```bash
launchctl list | grep jarvis
# Should show the job with a PID
```

Check logs:

```bash
tail -f /tmp/jarvis.log
tail -f /tmp/jarvis.err
```

### Unload / stop

```bash
launchctl unload ~/Library/LaunchAgents/com.sayyora.jarvis.plist
```

### Test auto-restart

```bash
# Find the PID
launchctl list | grep jarvis

# Kill it
kill <PID>

# Within a few seconds, launchd restarts it
launchctl list | grep jarvis   # new PID appears
```

---

## 8. Sending files to your Mac

1. Send `/savefile /path/on/mac/filename.ext` to the bot
2. Then send the file in Telegram — it will be saved to that path

---

## 9. Commands

| Command | Description |
|---------|-------------|
| `/start` | Confirm bot is alive |
| `/clear` | Clear conversation history |
| `/savefile /path` | Prepare to receive a file upload |

Everything else is natural language — JARVIS figures out what to do.

---

## 10. Test plan

1. **Auth gate**: another account messages bot → silence + log entry
2. **Shell**: `what's in /tmp` → runs `ls /tmp`
3. **Screenshot**: `show me my screen` → photo in chat
4. **File read**: `send me /etc/hosts` → document in chat
5. **App open**: `open Calculator` → Calculator opens
6. **Volume**: `set volume to 50` → volume changes
7. **Dangerous shell confirm**: `delete /tmp/test` or `run rm /tmp/test` → confirmation prompt, `YES` executes, anything else cancels
8. **File upload**: `/savefile ~/Desktop/upload.txt` → send a text file → saved
9. **launchd restart**: `kill <PID>` → process restarts within seconds
10. **Sleep test**: close lid, wait 2 min, open lid → bot still responds (caffeinate held)

---

## Security notes

- Only `ALLOWED_USER_ID` can interact. All other senders are silently dropped and logged.
- Dangerous shell patterns (`rm`, `sudo`, `dd`, `mkfs`, fork bombs, device redirects) require `YES` confirmation.
- File deletion also requires confirmation.
- Bot token = root-level Mac access. Keep `.env` private.
