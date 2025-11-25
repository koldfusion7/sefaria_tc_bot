# Sefaria + TorahCalc Telegram Bot

This repository contains a Telegram bot that integrates the [Sefaria API](https://www.sefaria.org/api) and the [TorahCalc API](https://www.torahcalc.com/api).  It uses the `python-telegram-bot` library (async version) and `httpx` to communicate with both services.

## Features

- Retrieve texts from Sefaria with `/text`, `/links`, `/index`, `/topic`, `/topics` and `/search` commands.
- Perform arbitrary Sefaria API calls using `/api`.
- Compute gematria values using `/gematria`, search for words/verses with the same gematria using `/gematriasearch`, and compare two words with `/gematriamatch` via TorahCalc.
- Raw access to any TorahCalc endpoint via `/tcapi`.

## Running locally

1. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

2. Export your bot token (required) and optional Sefaria API key:

   ```bash
   export TELEGRAM_BOT_TOKEN=your-bot-token
   export SEFARIA_API_KEY=optional-sefaria-api-key
   ```

3. Start the bot:

   ```bash
   python bot.py
   ```

## Deploying

The included `Procfile` defines a `worker` process that runs `python bot.py`, which is compatible with platforms like Render, Railway or Fly.io.  When deploying, set the `TELEGRAM_BOT_TOKEN` and `SEFARIA_API_KEY` environment variables in the hosting platform's dashboard.
