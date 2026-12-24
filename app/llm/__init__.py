"""Inhaltsanalyse nach Mayring mit einem OpenAI-kompatiblen LLM.

  prompts.py  was an das LLM geht (erste und zweite Kodierung, Reduktion, Antwortschemata)
  answer.py   was zurückkommt (Zitate prüfen, Belege zuordnen, Vergessenes ergänzen)
  client.py   HTTP-Aufrufe und die Schritte code(), summarize() und reduce()
"""
from .client import code, outdated, reduce, summarize
from .prompts import DEFAULT_SYSTEM_PROMPT

__all__ = ["DEFAULT_SYSTEM_PROMPT", "code", "outdated", "reduce", "summarize"]
