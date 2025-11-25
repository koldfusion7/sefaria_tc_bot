"""
Telegram Bot for Sefaria API
============================

This script implements a Telegram bot that serves as a friendly interface
to the Sefaria API.  It uses the `python-telegram-bot` library (async
version) and `httpx` to communicate with Sefaria's REST endpoints.  The
bot exposes convenience commands for common tasks—fetching texts, links,
indices, topics, calendars and search results—as well as a generic
`/api` command that can hit *any* Sefaria endpoint supported by the
public API.  An optional API key can be provided via the environment
variable ``SEFARIA_API_KEY`` for authenticated POST requests (needed
only for editing or creating data on Sefaria).

Setup
-----
1. Create a bot via BotFather on Telegram and note the bot token.
2. Install the dependencies in a virtual environment:

   ```bash
   python -m venv venv
   source venv/bin/activate
   pip install python-telegram-bot httpx
   ```

3. Set the environment variables before running the script:

   ```bash
   export TELEGRAM_BOT_TOKEN="<your telegram bot token>"
   # Optional: for POST endpoints requiring authentication
   export SEFARIA_API_KEY="<your sefaria api key>"
   ```

Run
---
Execute the script directly to start polling.  The bot will reply to
commands such as `/text`, `/links`, `/index`, `/topic`, `/topics`,
`/search` and `/api`.  Unrecognized plain text messages will first be
interpreted as a text reference; if that fails, they are treated as a
search query.

"""

import os
import json
import logging
import urllib.parse
from typing import Dict, Optional

import httpx
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# Configure basic logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Base URL for all Sefaria API requests
SEFARIA_BASE = "https://www.sefaria.org/api"

# Base URL for the TorahCalc API.  See https://www.torahcalc.com/api for docs.
TORAHCALC_BASE = "https://www.torahcalc.com/api"

# Telegram token and optional Sefaria API key are read from the environment
TELEGRAM_TOKEN: Optional[str] = os.environ.get("TELEGRAM_BOT_TOKEN")
SEFARIA_API_KEY: Optional[str] = os.environ.get("SEFARIA_API_KEY")

async def torahcalc_request(
    path: str,
    params: Optional[Dict[str, str]] = None,
) -> object:
    """Make a GET request to the TorahCalc API.

    The TorahCalc API exposes a variety of calculators and converters, each
    mapped to a path under the base URL.  This helper wraps an async
    httpx client with a timeout and returns parsed JSON if possible.

    Args:
        path: The endpoint path, e.g. "gematria" or "gematriasearch".
        params: Dictionary of query parameters to include on the request.

    Returns:
        Parsed JSON data from the response, or raw text if JSON parsing fails.

    Raises:
        httpx.HTTPStatusError: Propagated if the response has an error status.
    """
    url = f"{TORAHCALC_BASE}/{path.lstrip('/') }"
    params = params or {}
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        try:
            return resp.json()
        except json.JSONDecodeError:
            return resp.text

async def sefaria_request(
    method: str,
    path: str,
    params: Optional[Dict[str, str]] = None,
    data: Optional[Dict[str, str]] = None,
    require_key: bool = False,
) -> object:
    """Make an HTTP request to the Sefaria API.

    Args:
        method: HTTP method, e.g. "GET" or "POST".
        path: Relative path to the endpoint, e.g. "texts/Genesis.1.1".
        params: Optional query string parameters for GET requests.
        data: Optional form or JSON data for POST requests.
        require_key: When True, include the API key in the request body
                     (for endpoints that require authentication).

    Returns:
        Parsed JSON response if possible, otherwise raw text.

    Raises:
        httpx.HTTPStatusError: If the response status is an error.
    """
    if params is None:
        params = {}

    url = f"{SEFARIA_BASE}/{path.lstrip('/') }"
    method = method.upper()

    # Prepare POST payload when authentication is required
    send_data: Optional[Dict[str, str]] = None
    if require_key:
        if not SEFARIA_API_KEY:
            raise RuntimeError("SEFARIA_API_KEY environment variable not set.")
        payload: Dict[str, str] = {"apikey": SEFARIA_API_KEY}
        if data is not None:
            # Sefaria expects JSON encoded as a string in the 'json' field
            payload["json"] = json.dumps(data, ensure_ascii=False)
        send_data = payload
    else:
        send_data = data

    async with httpx.AsyncClient(timeout=15.0) as client:
        if method == "GET":
            resp = await client.get(url, params=params)
        elif method == "POST":
            # Use form-encoded data for POSTs, per Sefaria's API examples
            resp = await client.post(url, data=send_data, params=params)
        else:
            raise ValueError(f"Unsupported HTTP method: {method}")

        resp.raise_for_status()
        try:
            return resp.json()
        except json.JSONDecodeError:
            return resp.text


def format_json_for_telegram(obj: object, max_chars: int = 3500) -> str:
    """Pretty-print JSON for Telegram while truncating long outputs.

    Args:
        obj: Parsed JSON or Python object.
        max_chars: Maximum characters to include in the output.

    Returns:
        A string formatted for Telegram with backticks for code formatting.
    """
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    if len(text) > max_chars:
        text = text[: max_chars - 40] + "\n...[truncated]"
    return f"```json\n{text}\n```"

# --------------------------------------------------------------------------
# Command handlers
# --------------------------------------------------------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send a welcome message with usage examples."""
    msg = (
        "Shalom! I am your Sefaria Telegram bot.\n\n"
        "Examples:\n"
        "/text Genesis 1:1\n"
        "/links Exodus 1:12\n"
        "/index Mishneh Torah\n"
        "/topic shabbat\n"
        "/search shofar\n"
        "/gematria תורה\n"
        "/gematriasearch תורה\n"
        "/gematriamatch תורה משנה\n\n"
        "Power users:\n"
        "/api GET texts/Genesis.1.1 context=0 commentary=0\n"
        "/tcapi gematria text=תורה\n"
        "You can hit any Sefaria endpoint via the /api command and any TorahCalc endpoint via /tcapi."
    )
    await update.message.reply_text(msg)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send a help message describing available commands."""
    msg = (
        "Available commands:\n"
        "/start – Show intro and examples\n"
        "/help – Show this help message\n"
        "/text <ref> – Get a text by Sefaria ref (e.g. 'Berakhot 2a:1')\n"
        "/links <ref> – Get commentaries/links on a ref\n"
        "/index <title> – Get index metadata for a text\n"
        "/topic <slug|name> – Get info about a topic\n"
        "/topics – List the first topics\n"
        "/search <query> – Use Sefaria search\n"
        "/api <METHOD> <path> [key=value ...] – Raw access to any Sefaria endpoint\n"
        "/gematria <hebrew text> – Calculate gematria via TorahCalc\n"
        "/gematriasearch <hebrew text|value> – Find words/verses with the same gematria\n"
        "/gematriamatch <word1> <word2> – Find matching gematria methods for two words\n"
        "/tcapi <path> [key=value ...] – Raw access to any TorahCalc API endpoint\n\n"
        "You can also send a text reference directly and I'll try to fetch it."
    )
    await update.message.reply_text(msg)

async def text_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /text command to fetch a text from Sefaria."""
    if not context.args:
        await update.message.reply_text("Usage: /text Genesis 1:1")
        return

    ref = " ".join(context.args).strip()
    encoded_ref = urllib.parse.quote(ref, safe=":/._")

    try:
        data = await sefaria_request(
            "GET", f"texts/{encoded_ref}", params={"context": 0, "commentary": 0}
        )
    except Exception as e:
        logger.exception("Error in /text")
        await update.message.reply_text(f"Error talking to Sefaria: {e}")
        return

    if isinstance(data, dict) and data.get("error"):
        await update.message.reply_text(f"Sefaria error: {data['error']}")
        return

    he = data.get("he")
    en = data.get("text")
    ref_norm = data.get("ref", ref)

    def _first_segment(value):
        if isinstance(value, list):
            return value[0] if value else ""
        return value or ""

    he_seg = _first_segment(he)
    en_seg = _first_segment(en)

    msg = f"{ref_norm}\n\nHE:\n{he_seg}\n\nEN:\n{en_seg}"
    if len(msg) > 3900:
        msg = msg[:3900] + "\n...[truncated]"
    await update.message.reply_text(msg)

async def links_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /links command to fetch link data for a reference."""
    if not context.args:
        await update.message.reply_text("Usage: /links Exodus 1:12")
        return

    ref = " ".join(context.args).strip()
    encoded_ref = urllib.parse.quote(ref, safe=":/._")
    try:
        data = await sefaria_request("GET", f"links/{encoded_ref}")
    except Exception as e:
        logger.exception("Error in /links")
        await update.message.reply_text(f"Error talking to Sefaria: {e}")
        return

    if isinstance(data, dict) and data.get("error"):
        await update.message.reply_text(f"Sefaria error: {data['error']}")
        return

    if not data:
        await update.message.reply_text("No links found.")
        return

    lines = []
    for link in data[:5]:
        category = link.get("category", "")
        commentator = link.get("commentator", "")
        source_ref = link.get("sourceRef", "")
        text_en = link.get("text", "")
        lines.append(f"*{category}* – {commentator}\n{source_ref}\n{text_en}\n")

    msg = "\n".join(lines)
    if len(msg) > 3900:
        msg = msg[:3900] + "\n...[truncated]"
    await update.message.reply_markdown(msg)

async def index_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /index command to fetch index metadata."""
    if not context.args:
        await update.message.reply_text("Usage: /index Mishneh Torah")
        return
    title = " ".join(context.args).strip()
    encoded_title = urllib.parse.quote(title, safe=":_.")
    try:
        data = await sefaria_request("GET", f"v2/raw/index/{encoded_title}")
    except Exception as e:
        logger.exception("Error in /index")
        await update.message.reply_text(f"Error talking to Sefaria: {e}")
        return
    if isinstance(data, dict) and data.get("error"):
        await update.message.reply_text(f"Sefaria error: {data['error']}")
        return
    await update.message.reply_markdown(format_json_for_telegram(data))

async def topics_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /topics to list a handful of topic slugs."""
    try:
        data = await sefaria_request("GET", "topics")
    except Exception as e:
        logger.exception("Error in /topics")
        await update.message.reply_text(f"Error talking to Sefaria: {e}")
        return

    if isinstance(data, dict) and data.get("error"):
        await update.message.reply_text(f"Sefaria error: {data['error']}")
        return

    topics = data if isinstance(data, list) else []
    names = [t.get("slug") or t.get("title") for t in topics[:20]]
    names = [n for n in names if n]
    if not names:
        await update.message.reply_text("No topics found.")
        return
    msg = "First topics:\n" + "\n".join(f"- {n}" for n in names)
    await update.message.reply_text(msg)

async def topic_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /topic command to fetch data for a specific topic slug."""
    if not context.args:
        await update.message.reply_text("Usage: /topic shabbat")
        return
    slug = context.args[0].strip()
    encoded_slug = urllib.parse.quote(slug, safe=":")
    try:
        data = await sefaria_request("GET", f"v2/topics/{encoded_slug}")
    except Exception as e:
        logger.exception("Error in /topic")
        await update.message.reply_text(f"Error talking to Sefaria: {e}")
        return
    if isinstance(data, dict) and data.get("error"):
        await update.message.reply_text(f"Sefaria error: {data['error']}")
        return
    await update.message.reply_markdown(format_json_for_telegram(data))

async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /search command to perform a search via Sefaria."""
    if not context.args:
        await update.message.reply_text("Usage: /search shofar")
        return
    query = " ".join(context.args).strip()
    try:
        data = await sefaria_request("POST", "search-wrapper", data={"query": query, "size": 5})
    except Exception as e:
        logger.exception("Error in /search")
        await update.message.reply_text(f"Error talking to Sefaria: {e}")
        return
    await update.message.reply_markdown(format_json_for_telegram(data))

async def api_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /api command to make arbitrary API calls to Sefaria."""
    if len(context.args) < 2:
        await update.message.reply_text(
            "Usage:\n"
            "/api GET texts/Genesis.1.1 context=0 commentary=0\n"
            "/api POST search-wrapper query=shofar size=10"
        )
        return
    method = context.args[0].upper()
    path = context.args[1]
    params: Dict[str, str] = {}
    form: Dict[str, str] = {}
    for arg in context.args[2:]:
        if "=" in arg:
            k, v = arg.split("=", 1)
            if method == "GET":
                params[k] = v
            else:
                form[k] = v
    try:
        if method == "GET":
            data = await sefaria_request(method, path, params=params)
        else:
            data = await sefaria_request(method, path, params=params, data=form)
    except Exception as e:
        logger.exception("Error in /api")
        await update.message.reply_text(f"Error talking to Sefaria: {e}")
        return
    await update.message.reply_markdown(format_json_for_telegram(data))

async def plain_message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle plain text messages by trying to interpret them as references."""
    if not update.message or not update.message.text:
        return
    text = update.message.text.strip()
    encoded_ref = urllib.parse.quote(text, safe=":/._")
    try:
        data = await sefaria_request(
            "GET", f"texts/{encoded_ref}", params={"context": 0, "commentary": 0}
        )
        if isinstance(data, dict) and not data.get("error"):
            he = data.get("he")
            en = data.get("text")
            ref_norm = data.get("ref", text)
            def _first_segment(value):
                if isinstance(value, list):
                    return value[0] if value else ""
                return value or ""
            he_seg = _first_segment(he)
            en_seg = _first_segment(en)
            msg = f"{ref_norm}\n\nHE:\n{he_seg}\n\nEN:\n{en_seg}"
            if len(msg) > 3900:
                msg = msg[:3900] + "\n...[truncated]"
            await update.message.reply_text(msg)
            return
    except Exception:
        pass
    try:
        data = await sefaria_request(
            "POST", "search-wrapper", data={"query": text, "size": 5}
        )
    except Exception as e:
        logger.exception("Error in plain message search fallback")
        await update.message.reply_text(
            f"I could not interpret that as a ref, and search failed: {e}"
        )
        return
    msg = "I treated that as a search query.\n" + format_json_for_telegram(data)
    await update.message.reply_markdown(msg)

# --------------------------------------------------------------------------
# TorahCalc command handlers
# --------------------------------------------------------------------------

async def gematria_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /gematria command to calculate gematria via TorahCalc.

    Usage: /gematria <hebrew text>
    Calculates gematria values for the given Hebrew word or phrase using
    multiple methods.  Results are returned as a pretty-printed JSON map.
    """
    if not context.args:
        await update.message.reply_text("Usage: /gematria תורה")
        return
    heb_text = " ".join(context.args).strip()
    try:
        data = await torahcalc_request("gematria", params={"text": heb_text})
    except Exception as e:
        logger.exception("Error in /gematria")
        await update.message.reply_text(f"Error talking to TorahCalc: {e}")
        return
    if isinstance(data, dict):
        if not data.get("success", True):
            err = data.get("data", {}).get("error") or data.get("error") or "Unknown error"
            await update.message.reply_text(f"TorahCalc error: {err}")
            return
        payload = data.get("data", data)
    else:
        payload = data
    await update.message.reply_markdown(format_json_for_telegram(payload))

async def gematriasearch_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /gematriasearch to find words/verses with matching gematria values.

    Usage:
      /gematriasearch <text> – search for words/verses with same gematria as text
      /gematriasearch value=<number> – search by gematria value directly
    """
    if not context.args:
        await update.message.reply_text(
            "Usage: /gematriasearch תורה OR /gematriasearch value=611"
        )
        return
    params: Dict[str, str] = {}
    if len(context.args) == 1 and "=" not in context.args[0]:
        params["text"] = context.args[0]
    else:
        for arg in context.args:
            if "=" in arg:
                k, v = arg.split("=", 1)
                params[k] = v
    try:
        data = await torahcalc_request("gematriasearch", params=params)
    except Exception as e:
        logger.exception("Error in /gematriasearch")
        await update.message.reply_text(f"Error talking to TorahCalc: {e}")
        return
    if isinstance(data, dict) and not data.get("success", True):
        err = data.get("data", {}).get("error") or data.get("error") or "Unknown error"
        await update.message.reply_text(f"TorahCalc error: {err}")
        return
    payload = data.get("data", data) if isinstance(data, dict) else data
    await update.message.reply_markdown(format_json_for_telegram(payload))

async def gematriamatch_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /gematriamatch to compare two words for matching gematria methods.

    Usage: /gematriamatch <word1> <word2>
    """
    if len(context.args) < 2:
        await update.message.reply_text("Usage: /gematriamatch תורה משנה")
        return
    word1 = context.args[0]
    word2 = context.args[1]
    params = {"word1": word1, "word2": word2}
    try:
        data = await torahcalc_request("gematriamatch", params=params)
    except Exception as e:
        logger.exception("Error in /gematriamatch")
        await update.message.reply_text(f"Error talking to TorahCalc: {e}")
        return
    if isinstance(data, dict) and not data.get("success", True):
        err = data.get("data", {}).get("error") or data.get("error") or "Unknown error"
        await update.message.reply_text(f"TorahCalc error: {err}")
        return
    payload = data.get("data", data) if isinstance(data, dict) else data
    await update.message.reply_markdown(format_json_for_telegram(payload))

async def tcapi_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /tcapi to perform raw GET requests against the TorahCalc API.

    Usage: /tcapi <path> [key=value ...]
    Example: /tcapi gematria text=תורה
    """
    if not context.args:
        await update.message.reply_text(
            "Usage: /tcapi gematria text=תורה OR /tcapi omer/gregorian month=4 day=12 year=2025"
        )
        return
    path = context.args[0]
    params: Dict[str, str] = {}
    for arg in context.args[1:]:
        if "=" in arg:
            k, v = arg.split("=", 1)
            params[k] = v
    try:
        data = await torahcalc_request(path, params=params)
    except Exception as e:
        logger.exception("Error in /tcapi")
        await update.message.reply_text(f"Error talking to TorahCalc: {e}")
        return
    if isinstance(data, dict) and not data.get("success", True):
        err = data.get("data", {}).get("error") or data.get("error") or "Unknown error"
        await update.message.reply_text(f"TorahCalc error: {err}")
        return
    payload = data.get("data", data) if isinstance(data, dict) else data
    await update.message.reply_markdown(format_json_for_telegram(payload))

def main() -> None:
    """Entry point to run the Telegram bot."""
    if not TELEGRAM_TOKEN:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN environment variable not set. "
            "Please set it to your bot's API token."
        )
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("text", text_command))
    application.add_handler(CommandHandler("links", links_command))
    application.add_handler(CommandHandler("index", index_command))
    application.add_handler(CommandHandler("topics", topics_command))
    application.add_handler(CommandHandler("topic", topic_command))
    application.add_handler(CommandHandler("search", search_command))
    application.add_handler(CommandHandler("api", api_command))
    # TorahCalc handlers
    application.add_handler(CommandHandler("gematria", gematria_command))
    application.add_handler(CommandHandler("gematriasearch", gematriasearch_command))
    application.add_handler(CommandHandler("gematriamatch", gematriamatch_command))
    application.add_handler(CommandHandler("tcapi", tcapi_command))
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, plain_message_handler)
    )
    application.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
