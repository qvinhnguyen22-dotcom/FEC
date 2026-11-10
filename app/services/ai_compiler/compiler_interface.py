# -*- coding: utf-8 -*-
"""Base interface for Semantic AI Compiler (F06)."""

from abc import ABC, abstractmethod
from typing import Optional
from app.schemas.ai import CompiledDirectiveData


class BaseSemanticCompiler(ABC):
    """Abstract interface for natural language compilation into optimization directives."""

    @abstractmethod
    def compile_directive(
        self,
        user_command: str,
        scenario_id: Optional[str] = None,
        actor_role: str = "ROLE_DISPATCHER",
    ) -> CompiledDirectiveData:
        """Compile a Vietnamese natural language command into structured directive data."""
        pass
