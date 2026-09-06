# Telegram Message Automation Client

A personal Telegram automation client built with Python and [Telethon](https://docs.telethon.dev/).

The application connects to a Telegram user account, listens for incoming messages from a configured target user, processes supported message and media types, and forwards them to a configured destination chat.

## Features

- Telegram user authentication via API credentials
- Environment-based configuration (`.env`)
- User ID-based message filtering
- Text, photo, video, sticker, voice, audio, GIF, and document handling
- Fallback handler for unsupported media types
- Automatic Telegram reconnection
- Active health monitoring with disconnect/reconnect detection
- Connection state notifications to destination chat
- Graceful shutdown with cleanup
- Startup self-test (account, target user, destination chat, send permission)
- Structured logging with console and rotating file output
- Health/status commands from the destination chat
- Controlled dialog reset test: detect TARGET dialog PRESENT → ABSENT, reopen the private chat, send a configured sticker, and notify the destination

## Architecture

```text
main.py
  |
  +-- telegram_client.py      (Telethon client setup)
  +-- config.py               (env-based configuration)
  +-- startup_check.py        (account/user/chat validation)
  +-- message_handler.py      (message routing and forwarding)
  +-- connection_notifications.py  (connect/reconnect messages)
  +-- health.py               (background connectivity monitor)
  +-- health_status.py        (health/status command handling)
  +-- dialog_reset.py         (target dialog PRESENT → ABSENT test)
  +-- shutdown.py             (graceful disconnect)
  +-- logger.py               (logging setup)

Message flow:

  Telegram
      |
      v
  Telethon Client
      |
      v
  Incoming Message
      |
      v
  Target User Filter (by user ID)
      |
      v
  Message Handler
      +---- Text       --> send_message
      +---- Photo      --> send_file
      +---- Video      --> send_file
      +---- Sticker    --> send_file
      +---- Voice      --> send_file
      +---- Audio      --> send_file
      +---- GIF        --> send_file
      +---- Document   --> send_file
      +---- Other      --> send_message (type notification)
      |
      v
  Destination Chat

Background:
  Health Monitor --[5s interval]--> get_me() check
      +-- Detects disconnection
      +-- Detects recovery
      +-- Sends reconnection notification with downtime

  Dialog Reset Monitor --[60s interval]--> iter_dialogs()
      +-- Requires confirmed PRESENT, then consecutive ABSENT polls
      +-- Ignores API/network failures (does not treat them as deletion)
      +-- Resolves TARGET_USER_ID, send_file() sticker to Account A
      +-- Notifies DESTINATION_CHAT_ID
      +-- Stays disarmed until the dialog is PRESENT again
```

## Project Structure

```text
telegram-message-archive/
|
+-- .env                    (private - credentials)
+-- .env.example            (template - safe to commit)
+-- .gitignore
+-- README.md
+-- requirements.txt
|
+-- main.py                 (entry point)
+-- config.py               (loads and validates .env)
+-- telegram_client.py      (Telethon client configuration)
+-- message_handler.py      (message routing and forwarding)
+-- connection_notifications.py  (connection/reconnection alerts)
+-- health.py               (background health monitor)
+-- health_status.py        (health/status command handling)
+-- dialog_reset.py         (dialog disappearance test monitor)
+-- startup_check.py        (pre-flight validation)
+-- shutdown.py             (graceful shutdown)
+-- logger.py               (logging configuration)
+-- test_health_status.py   (health/status command tests)
+-- test_dialog_reset.py    (dialog reset detector tests)
|
+-- logs/
|   +-- app.log             (rotating, 5MB x 3 backups)
|
+-- .env                    (not committed)
+-- telegram_archive.session (not committed)
```

## Requirements

- Python 3.10+
- A Telegram account
- Telegram API ID and API hash

## Telegram API Setup

1. Go to [https://my.telegram.org](https://my.telegram.org)
2. Log in with your Telegram phone number
3. Navigate to **API development tools**
4. Create a new application
5. Copy the **App api_id** and **App api_hash**

Do not share these credentials. See the [Telethon documentation](https://docs.telethon.dev/en/stable/concepts/authentication.html) for details.

## Installation

```bash
git clone <repository-url>
cd telegram-message-archive
python -m venv .venv
```

Activate the virtual environment:

```bash
# Windows
.venv\Scripts\activate

# Linux / macOS
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

## Configuration

Copy the example environment file:

```bash
copy .env.example .env
```

Edit `.env` with your values:

```env
TELEGRAM_API_ID=your_api_id
TELEGRAM_API_HASH=your_api_hash
TARGET_USER_ID=your_target_user_id
DESTINATION_CHAT_ID=your_destination_chat_id

DIALOG_RESET_STICKER_SET=gogoli_pack_4
DIALOG_RESET_STICKER_INDICES=0,1,2,5,10
# DIALOG_RESET_STICKER_INDEX=0
```

| Variable | Description |
|---|---|
| `TELEGRAM_API_ID` | Your Telegram API ID from my.telegram.org |
| `TELEGRAM_API_HASH` | Your Telegram API hash from my.telegram.org |
| `TARGET_USER_ID` | Telegram user ID of the messages to monitor (canonical target) |
| `DESTINATION_CHAT_ID` | Chat ID where messages are forwarded |
| `DIALOG_MONITOR_INTERVAL` | Seconds between dialog scans (default `60`) |
| `DIALOG_MONITOR_TIMEOUT` | Seconds before a dialog scan is treated as a failed poll (default `15`) |
| `DIALOG_ABSENT_CONFIRMATIONS` | Consecutive successful ABSENT polls required before action (default `2`) |
| `DIALOG_RESET_STICKER_SET` | Preferred sticker source: sticker pack short name (from the pack URL, `t.me/addstickers/<short_name>`) |
| `DIALOG_RESET_STICKER_INDICES` | Comma-separated zero-based Telegram sticker-set document indices. One index is chosen at random for each confirmed dialog reset. Takes precedence over `DIALOG_RESET_STICKER_INDEX`. |
| `DIALOG_RESET_STICKER_INDEX` | Backward-compatible single sticker index (default `0` = first sticker). Used only when `DIALOG_RESET_STICKER_INDICES` is unset. |

## Running

```bash
python main.py
```

On first run, Telethon will prompt for your phone number and authentication code. A session file (`telegram_archive.session`) is created to persist the login.

Expected startup output:

```text
===================================
Telegram Message Listener
===================================
Status: Starting
Automatic reconnection: Enabled
Health monitoring: Enabled
===================================
Running startup checks...
Account check passed: <your name>
Target user check passed: <target name>
Destination check passed: <destination name>
Destination send test passed.
===================================
All startup checks passed.
===================================
Connecting to Telegram...
Connected to Telegram
Message listener started.
Waiting for messages...
Health monitor started.
Dialog reset monitor started.
```

## Supported Media

| Type | Behavior |
|---|---|
| Text | Forwards text content |
| Photo | Forwards image with caption |
| Video | Forwards video with caption |
| Sticker | Forwards sticker file |
| Voice | Forwards voice message |
| Audio | Forwards audio with caption |
| GIF | Forwards GIF with caption |
| Document | Forwards file with name |
| Other | Sends media type notification |

## Health/Status Commands

The destination chat can send commands to check the listener's health. Only the configured `DESTINATION_CHAT_ID` is authorized to use these commands.

| Command | Description |
|---|---|
| `health` | Quick health summary |
| `status` | Detailed status with metrics |
| `uptime` | Application uptime only |

### Example: `health`

```text
🟢 HEALTHY
Telegram: Connected
Listener: Running
Health Monitor: Running
Uptime: 3h 27m 14s
```

### Example: `status`

```text
📊 Telegram Listener Status

🟢 Service: Running
🟢 Telegram: Connected
🟢 Health Monitor: Running
⏱ Uptime: 3h 27m 14s
📨 Messages processed: 42
🔄 Reconnects: 3
```

### Example: `uptime`

```text
⏱ Uptime: 3h 27m 14s
```

Commands are case-insensitive. Messages from any other chat or user are ignored for these commands.

## Controlled Dialog Reset Test

This is a controlled test among accounts you own:

- Account A = `TARGET_USER_ID` (test sender)
- Account B = this listener (persistent Telethon session)
- Account C = `DESTINATION_CHAT_ID`

When Account A deletes the private conversation for both sides, the chat may disappear from Account B's dialog list. The listener detects a confirmed **PRESENT → ABSENT** transition, then:

1. Ignores temporary `iter_dialogs()` / network / API failures (those never count as deletion).
2. Resolves `TARGET_USER_ID` again with `get_entity()` on the existing session.
3. Reopens the private conversation by sending a configured sticker with `send_file()`.
4. Notifies Account C.

The monitor shares the existing Telethon client and event loop. It does not create a second client or session. Message forwarding and health monitoring are unchanged.

### Sticker configuration

Indices start at **0** and follow Telegram's sticker-set **document order** (first sticker in the pack = `0`, second = `1`, and so on). Do not use the visual grid row/column numbers from the Telegram UI.

Preferred (real Telegram sticker, Telethon 1.44):

1. Open the sticker pack in Telegram and copy the short name from `https://t.me/addstickers/<short_name>`.
2. Set `DIALOG_RESET_STICKER_SET=<short_name>`.
3. Set one or more document indices. For multiple stickers, use:

```env
DIALOG_RESET_STICKER_SET=gogoli_pack_4
DIALOG_RESET_STICKER_INDICES=0,1,2,5,10
```

Each confirmed PRESENT → ABSENT event randomly selects **exactly one** index from that list and sends that sticker. The same sticker may be selected again on a later event; randomness does not guarantee uniqueness across events. Invalid indices (including values past the pack size) raise a clear error instead of silently picking a different sticker.

`DIALOG_RESET_STICKER_INDICES` takes precedence over the single-index setting. `DIALOG_RESET_STICKER_INDEX` remains supported for backward compatibility:

```env
DIALOG_RESET_STICKER_INDEX=0
```

If `DIALOG_RESET_STICKER_INDICES` is unset, the listener uses `DIALOG_RESET_STICKER_INDEX` (default `0` = first sticker).

Account B must be able to access that sticker set (installed, or a public pack).

If `DIALOG_RESET_STICKER_SET` is not configured, the disappearance is still detected and Account C is notified, but the sticker send is reported as failed.

### Example notification to Account C

```text
⚠️ TEST DIALOG RESET

Target: @example
Previous state: Present
Current state: Absent
Conversation reopened: ✅
Sticker sent: ✅
Time: 20:15:32
```

### Debouncing

- The detector must first observe the target dialog as **PRESENT**.
- Then it must observe **ABSENT** for `DIALOG_ABSENT_CONFIRMATIONS` consecutive successful polls (default 2, about two minutes at the default 60s interval).
- Failed polls reset the absence streak and never fire.
- After a trigger, no further sticker is sent until the dialog is observed as **PRESENT** again.

## Reliability

### Automatic Reconnection

Telethon is configured with `auto_reconnect=True`, `connection_retries=None`, and `retry_delay=5` for persistent reconnection.

### Health Monitoring

A background task checks Telegram connectivity every 5 seconds using `client.get_me()` with a 3-second timeout. When a disconnection is detected, the monitor tracks downtime and sends a reconnection notification (with duration) once connectivity is restored.

### Dialog Reset Monitoring

A second background task on the same client scans dialogs with `iter_dialogs()` every 60 seconds by default. This is the same Telegram API as `get_dialogs()`, but pagination-safe and it can stop early when `TARGET_USER_ID` is found. Archived chats are included, so archiving the target is not treated as deletion. A disconnected client or a timed-out/failed poll is treated as unknown, not absent.

### Startup Self-Test

Before the listener starts, the application validates:

- Authenticated account is accessible
- Target user can be resolved
- Destination chat can be resolved
- A test message can be sent to the destination

If any check fails, the application exits with a clear error message.

### Graceful Shutdown

Press `Ctrl+C` to trigger a clean shutdown:

1. Health monitor task is cancelled and awaited
2. Dialog reset monitor task is cancelled and awaited
3. Shutdown notification is sent to destination (if connected)
4. Telegram client is disconnected
5. Application exits without pending tasks or tracebacks

### Log Rotation

Logs are written to `logs/app.log` with automatic rotation at 5MB and 3 backup files. UTF-8 encoding ensures proper handling of all character sets.

## Logging

Application logs are written to:

```text
logs/app.log
```

The log format is:

```text
YYYY-MM-DD HH:MM:SS | LEVEL | message
```

Logs are rotated when they reach 5 MB, with up to 3 backup files retained.

## Tests

```bash
python -m pytest test_health_status.py test_dialog_reset.py
```

## Security

Never commit or share:

- `.env` (contains API credentials)
- `*.session` files (Telegram authentication)
- API hash
- Login codes
- Telegram account passwords

The Telegram session file provides full authenticated access to the account and must be treated as a secret.

## Limitations

- Processes messages from a single target user only
- Requires a running Python process (no daemon/service mode)
- No database or message persistence
- Media forwarded as-is; no transcoding or compression
- Session file must be created interactively on first run
- Dialog reset detection is polling-based; Telethon has no reliable push event for private dialog removal
- Delete-for-me vs delete-for-everyone cannot be distinguished from the dialog list
- A deleted Telegram account often remains in the dialog list as "Deleted Account" and will not fire ABSENT
- Blocking a user usually leaves the dialog in the list
- `get_entity(TARGET_USER_ID)` after disappearance depends on the session entity cache (populated at startup and by prior messages)

## License

This project is for personal use.
