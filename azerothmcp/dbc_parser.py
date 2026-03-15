#!/usr/bin/env python3
"""
DBC File Parser for AzerothCore MCP Server

Wraps the standalone SpellDBCParser from ~/azerothcore/tools/dbc_parser/
to provide spell data access for MCP tools.
"""

import sys
import os
from typing import Dict, List, Optional, Any
from functools import lru_cache
from pathlib import Path

from .config import DBC_PATH

# Add the azerothcore tools directory to sys.path so we can import the standalone parser
_AZEROTHCORE_TOOLS = str(Path.home() / "azerothcore" / "tools")
if _AZEROTHCORE_TOOLS not in sys.path:
    sys.path.insert(0, _AZEROTHCORE_TOOLS)

from dbc_parser.spell_dbc_parser import SpellDBCParser, Spell

# Default DBC path from config
DEFAULT_DBC_PATH = str(DBC_PATH)


def _spell_to_dict(spell: Spell) -> Dict[str, Any]:
    """Convert a Spell dataclass to the dict format expected by MCP tools."""
    return {
        "Id": spell.id,
        "Name": spell.name,
        "Rank": spell.rank,
        "Description": spell.description,
        "AuraDescription": spell.aura_description,
        "Category": spell.category,
        "Dispel": spell.dispel_type,
        "Mechanic": spell.mechanic,
        "Attributes": hex(spell.attributes),
        "AttributesEx": hex(spell.attributes_ex),
        "AttributesEx2": hex(spell.attributes_ex2),
        "AttributesEx3": hex(spell.attributes_ex3),
        "AttributesEx4": hex(spell.attributes_ex4),
        "AttributesEx5": hex(spell.attributes_ex5),
        "AttributesEx6": hex(spell.attributes_ex6),
        "AttributesEx7": hex(spell.attributes_ex7),
        "CastingTimeIndex": spell.casting_time_index,
        "RecoveryTime": spell.recovery_time,
        "CategoryRecoveryTime": spell.category_recovery_time,
        "ProcFlags": hex(spell.proc_flags),
        "ProcChance": spell.proc_chance,
        "ProcCharges": spell.proc_charges,
        "MaxLevel": spell.max_level,
        "BaseLevel": spell.base_level,
        "SpellLevel": spell.spell_level,
        "DurationIndex": spell.duration_index,
        "PowerType": spell.power_type,
        "ManaCost": spell.mana_cost,
        "RangeIndex": spell.range_index,
        "Speed": spell.speed,
        "ModalNextSpell": spell.modal_next_spell,
        "StackAmount": spell.stack_amount,
        "Effects": [
            {
                "Effect": e.effect,
                "DieSides": e.die_sides,
                "BasePoints": e.base_points,
                "Mechanic": e.mechanic,
                "TargetA": e.target_a,
                "TargetB": e.target_b,
                "RadiusIndex": e.radius_index,
                "AuraName": e.aura,
                "Amplitude": e.amplitude,
                "MiscValue": e.misc_value,
                "MiscValueB": e.misc_value_b,
                "TriggerSpell": e.trigger_spell,
                "SpellClassMask": [e.class_mask_a, e.class_mask_b, e.class_mask_c],
            }
            for e in spell.effects
        ],
        "SpellFamilyName": spell.spell_family_name,
        "SpellFamilyFlags": spell.spell_family_flags,
        "MaxAffectedTargets": spell.max_targets,
        "DmgClass": spell.defense_type,
        "SchoolMask": spell.school_mask,
    }


class SpellDBC:
    """Wrapper around SpellDBCParser that provides the API expected by MCP tools."""

    def __init__(self, filepath: str = None):
        if filepath is None:
            filepath = os.path.join(DEFAULT_DBC_PATH, "Spell.dbc")
        self.filepath = filepath
        self._parser: Optional[SpellDBCParser] = None

    def load(self) -> None:
        """Load and parse the DBC file."""
        if self._parser is not None:
            return
        self._parser = SpellDBCParser(self.filepath)
        self._parser.parse()

    def _ensure_loaded(self) -> SpellDBCParser:
        if self._parser is None:
            self.load()
        return self._parser

    @property
    def spells(self) -> Dict[int, Spell]:
        return self._ensure_loaded().spells

    def get(self, spell_id: int) -> Optional[Spell]:
        """Get a raw Spell object by ID."""
        return self._ensure_loaded().get_spell(spell_id)

    def get_spell(self, spell_id: int) -> Optional[Dict[str, Any]]:
        """Get a spell by ID as a formatted dict."""
        spell = self.get(spell_id)
        if not spell:
            return None
        return _spell_to_dict(spell)

    def search_by_name(self, name: str, limit: int = 50) -> List[Dict[str, Any]]:
        """Search spells by name."""
        return [_spell_to_dict(s) for s in self._ensure_loaded().search_by_name(name, limit)]

    def search_by_family(self, family_name: int, limit: int = 100) -> List[Dict[str, Any]]:
        """Search spells by SpellFamilyName."""
        return [_spell_to_dict(s) for s in self._ensure_loaded().find_by_family(family_name, limit)]

    def find_by_proc_flags(self, flags: int, limit: int = 50) -> List[Dict[str, Any]]:
        """Find spells with specific proc flag bits set."""
        return [_spell_to_dict(s) for s in self._ensure_loaded().find_by_proc_flags(flags, limit)]

    def find_by_attribute(self, attr_index: int, mask: int, limit: int = 50) -> List[Dict[str, Any]]:
        """Find spells with specific attribute bits set."""
        return [_spell_to_dict(s) for s in self._ensure_loaded().find_by_attribute(attr_index, mask, limit)]

    def find_by_spell_family_mask(self, masks: List[int], family: int = None,
                                   school_mask: int = None, limit: int = 50) -> List[Dict[str, Any]]:
        """Find spells whose SpellFamilyFlags overlap with given masks."""
        return [_spell_to_dict(s) for s in self._ensure_loaded().find_by_spell_family_mask(
            masks, family=family, school_mask=school_mask, limit=limit)]

    def find_by_aura_type(self, aura_type: int, limit: int = 50) -> List[Dict[str, Any]]:
        """Find spells that have an effect with the given aura type."""
        return [_spell_to_dict(s) for s in self._ensure_loaded().find_by_aura_type(aura_type, limit)]

    def get_proc_info(self, spell_id: int) -> Optional[Dict[str, Any]]:
        """Get proc-related information for a spell."""
        spell = self.get(spell_id)
        if not spell:
            return None

        return {
            "Id": spell.id,
            "Name": spell.name,
            "ProcFlags": hex(spell.proc_flags),
            "ProcChance": spell.proc_chance,
            "ProcCharges": spell.proc_charges,
            "SpellFamilyName": spell.spell_family_name,
            "SpellFamilyFlags": [hex(f) for f in spell.spell_family_flags],
            "SchoolMask": spell.school_mask,
            "Attributes": hex(spell.attributes),
            "AttributesEx": hex(spell.attributes_ex),
            "AttributesEx2": hex(spell.attributes_ex2),
            "AttributesEx3": hex(spell.attributes_ex3),
        }

    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about the parsed DBC."""
        return self._ensure_loaded().get_stats()


# Singleton instance with caching
_spell_dbc_instance: Optional[SpellDBC] = None


def get_spell_dbc() -> SpellDBC:
    """Get the singleton SpellDBC instance."""
    global _spell_dbc_instance
    if _spell_dbc_instance is None:
        _spell_dbc_instance = SpellDBC()
        _spell_dbc_instance.load()
    return _spell_dbc_instance


@lru_cache(maxsize=1000)
def lookup_spell(spell_id: int) -> Optional[Dict[str, Any]]:
    """Cached spell lookup by ID."""
    dbc = get_spell_dbc()
    return dbc.get_spell(spell_id)


@lru_cache(maxsize=1000)
def get_spell_name_from_dbc(spell_id: int) -> str:
    """Get just the spell name from DBC."""
    dbc = get_spell_dbc()
    spell = dbc.get(spell_id)
    if spell:
        return spell.name
    return f"Unknown Spell {spell_id}"
