"""Inhaltsanalyse nach Mayring mit einem OpenAI-kompatiblen LLM.

  prompts.py  was an das LLM geht (Themen, zweite Kodierung, Reduktion, Antwortschemata)
  themes.py   induktive Themen der ersten Iteration fortschreiben
  answer.py   was zurückkommt (Zitate prüfen, Belege zuordnen, Vergessenes ergänzen)
  client.py   HTTP-Aufrufe und die Schritte find_themes(), code(), summarize() und reduce()
"""
from .client import BadAnswer, code, find_themes, reduce, summarize
from .prompts import DEFAULT_SYSTEM_PROMPT
from .themes import evidence

__all__ = ["BadAnswer", "DEFAULT_SYSTEM_PROMPT", "code", "evidence", "find_themes", "reduce", "summarize"]
