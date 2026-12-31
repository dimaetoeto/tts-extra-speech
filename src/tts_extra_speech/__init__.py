"""Finds speech in a synthesised recording that is not in its script."""
from .check import SpeechCheckError, analyse
from .words import norm_words

__all__ = ["SpeechCheckError", "analyse", "norm_words"]
__version__ = "0.1.0"
