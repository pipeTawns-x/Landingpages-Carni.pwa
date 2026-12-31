"""The readers that feed AI models: the store asks them to stay out and refuses them by name.

`public/robots.txt` asks (people and search engines are welcome) and Django answers 403 to the ones
that come anyway (DISALLOWED_USER_AGENTS, in CommonMiddleware). A reader that lies about its name
is not caught here: the limit of pages per minute slows it down (ventas/views/productos.py).
"""

import re

AI_READERS = (
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "ClaudeBot",
    "Claude-User",
    "Claude-SearchBot",
    "anthropic-ai",
    "PerplexityBot",
    "Perplexity-User",
    # These two are only names for robots.txt: what they allow is read by Googlebot and Applebot.
    "Google-Extended",
    "Applebot-Extended",
    "meta-externalagent",
    "Amazonbot",
    "Bytespider",
    "CCBot",
    "cohere-ai",
    "Diffbot",
    "DuckAssistBot",
    "MistralAI-User",
)
AI_READERS_PATTERN = re.compile("|".join(map(re.escape, AI_READERS)), re.IGNORECASE)
