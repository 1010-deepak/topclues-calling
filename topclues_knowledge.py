"""Compatibility shim: canonical TopClues knowledge lives in bridge/topclues_knowledge.py."""

from bridge.topclues_knowledge import COMPANY, TERMS, build_knowledge_block

__all__ = ["COMPANY", "TERMS", "build_knowledge_block"]
