"""
Body Slider Outfitter - Internationalization (i18n) module

Responsibilities:
- Scan available languages from language/ directory.
- Provide TranslationProxy to access translated strings via T[key].
- Persist current language preference in config.json.
"""

import json
import os
from typing import Any, Dict, Optional


DEFAULT_LANG = "en"


def _load_language_file(path: str) -> Dict[str, Any]:
    """
    Load a language JSON file; returns empty dict on failure.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def scan_available_languages(root_dir: str) -> Dict[str, Dict[str, Any]]:
    """
    Scan 'language/' directory under root_dir for JSON language files.
    All translatable strings must be defined in language/*.json.
    Returns dict: {lang_code: {key: value, ...}, ...}
    """
    lang_dir = os.path.join(root_dir, "language")
    languages: Dict[str, Dict[str, Any]] = {}

    # Load English (en.json) as the base; other languages merge on top of it.
    en_path = os.path.join(lang_dir, "en.json")
    base: Dict[str, Any] = _load_language_file(en_path) if os.path.isfile(en_path) else {}
    languages[DEFAULT_LANG] = base

    if not os.path.isdir(lang_dir):
        return languages

    for fname in os.listdir(lang_dir):
        if not fname.lower().endswith(".json"):
            continue
        code = fname.lower().replace(".json", "")
        if code == DEFAULT_LANG:
            continue  # already loaded
        path = os.path.join(lang_dir, fname)
        data = _load_language_file(path)
        if data:
            # Merge: english base + language-specific overrides
            merged = dict(base)
            merged.update(data)
            languages[code] = merged

    return languages


class TranslationProxy:
    """
    Provides translation access via T[key] and T.get(key, fallback).
    Mirrors Body Slider Pro behavior.
    """

    def __init__(self, languages: Dict[str, Dict[str, Any]], current_lang: str):
        self.languages = languages
        self.current_lang = current_lang or DEFAULT_LANG
        if self.current_lang not in self.languages:
            self.current_lang = DEFAULT_LANG

    def _texts(self) -> Dict[str, Any]:
        return self.languages.get(self.current_lang, self.languages.get(DEFAULT_LANG, {}))

    def __getitem__(self, key: str) -> str:
        texts = self._texts()
        value = texts.get(key)
        if value is None:
            # Fallback to key itself if missing
            return key
        return str(value)

    def get(self, key: str, fallback: str = "", **kwargs) -> str:
        """
        Get translated string with optional parameter substitution.
        
        Args:
            key: Translation key.
            fallback: Fallback string if key not found.
            **kwargs: Key-value pairs to substitute into the translation string.
                     e.g., T.get("confirm_delete_char", "...", name="damiane")
                     will replace '{name}' with "damiane".
        """
        try:
            text = self[key]
        except Exception:
            text = fallback
        
        if kwargs:
            try:
                text = text.format(**kwargs)
            except (KeyError, IndexError, ValueError):
                # If formatting fails, return as-is
                pass
        
        return text


class LanguageConfig:
    """
    Manages current language using a centralized ConfigManager.
    Delegates actual file I/O to core.config_manager.ConfigManager.

    - If a ConfigManager instance is provided, use it (avoids cache conflicts).
    - Otherwise, fall back to creating its own (for standalone usage).
    """

    def __init__(self, root_dir: str, config_manager=None):
        from .config_manager import ConfigManager
        if config_manager is not None:
            self.config = config_manager
        else:
            self.config = ConfigManager(root_dir)

    def load_current_lang(self, languages: Dict[str, Dict[str, Any]]) -> str:
        lang = self.config.load_lang()
        # Ensure it is a non-empty string and actually available
        if (
            isinstance(lang, str)
            and lang.strip() != ""
            and lang in languages
        ):
            return lang
        # Fallback: if config lang is invalid or missing, use English
        return DEFAULT_LANG

    def save_current_lang(self, lang: str):
        self.config.save_lang(lang)
