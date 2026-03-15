#!/usr/bin/env python3
"""DBC Tools for AzerothCore MCP Server"""

import json
from typing import Optional

from ..dbc_parser import get_spell_dbc, lookup_spell, get_spell_name_from_dbc
from ..data.proc_types import (
    decode_proc_flags, decode_school_mask, get_spell_family_name,
    SPELL_FAMILY_NAMES
)


def register_dbc_tools(mcp):
    """Register DBC-related tools with the MCP server."""

    @mcp.tool()
    def get_spell_from_dbc(spell_id: int) -> str:
        """Get spell data from Spell.dbc file."""
        try:
            spell = lookup_spell(spell_id)
            if not spell:
                return json.dumps({"error": f"Spell {spell_id} not found in Spell.dbc"})

            proc_flags = int(spell.get("ProcFlags", "0x0"), 16) if isinstance(spell.get("ProcFlags"), str) else spell.get("ProcFlags", 0)
            spell["_decoded_ProcFlags"] = decode_proc_flags(proc_flags)
            spell["_decoded_SchoolMask"] = decode_school_mask(spell.get("SchoolMask", 0))
            spell["_SpellFamilyNameStr"] = get_spell_family_name(spell.get("SpellFamilyName", 0))

            return json.dumps(spell, indent=2, default=str)

        except FileNotFoundError:
            return json.dumps({"error": "Spell.dbc file not found", "hint": "Expected at ~/azerothcore/data/dbc/Spell.dbc"})
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def search_spells_dbc(
        name: Optional[str] = None,
        spell_family: Optional[int] = None,
        has_proc_flags: bool = False,
        limit: int = 50
    ) -> str:
        """Search Spell.dbc by name, family, or proc configuration."""
        try:
            dbc = get_spell_dbc()
            results = []

            if name:
                results = dbc.search_by_name(name, limit)
            elif spell_family is not None:
                results = dbc.search_by_family(spell_family, limit)
            elif has_proc_flags:
                results = dbc.find_by_proc_flags(0xFFFFFFFF, limit)
            else:
                return json.dumps({
                    "error": "Provide at least one search parameter",
                    "usage": {
                        "name": "Search by spell name (partial match)",
                        "spell_family": "Search by SpellFamilyName (3=Mage, 4=Warrior, etc.)",
                        "has_proc_flags": "Find spells with proc configuration"
                    },
                    "spell_families": {k: v["name"] for k, v in SPELL_FAMILY_NAMES.items()}
                })

            compact = [{
                "Id": s["Id"], "Name": s["Name"], "Rank": s.get("Rank", ""),
                "Family": get_spell_family_name(s.get("SpellFamilyName", 0)),
                "ProcFlags": s.get("ProcFlags", "0x0"),
                "ProcChance": s.get("ProcChance", 0),
            } for s in results]

            return json.dumps({"count": len(compact), "spells": compact}, indent=2)

        except FileNotFoundError:
            return json.dumps({"error": "Spell.dbc file not found", "hint": "Expected at ~/azerothcore/data/dbc/Spell.dbc"})
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def get_spell_dbc_proc_info(spell_id: int) -> str:
        """Get proc-related data from Spell.dbc for a spell."""
        try:
            dbc = get_spell_dbc()
            proc_info = dbc.get_proc_info(spell_id)
            if not proc_info:
                return json.dumps({"error": f"Spell {spell_id} not found in Spell.dbc"})

            proc_flags_val = int(proc_info["ProcFlags"], 16)
            proc_info["_decoded_ProcFlags"] = decode_proc_flags(proc_flags_val)
            proc_info["_SpellFamilyNameStr"] = get_spell_family_name(proc_info.get("SpellFamilyName", 0))

            return json.dumps(proc_info, indent=2)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def get_spell_name_dbc(spell_id: int) -> str:
        """Get just the spell name from Spell.dbc."""
        try:
            name = get_spell_name_from_dbc(spell_id)
            return json.dumps({"spell_id": spell_id, "name": name})
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def batch_lookup_spell_names_dbc(spell_ids: str) -> str:
        """Batch lookup spell names from Spell.dbc (comma-separated IDs)."""
        try:
            ids = [int(x.strip()) for x in spell_ids.split(",") if x.strip().isdigit()]
            if not ids:
                return json.dumps({"error": "No valid spell IDs provided"})
            results = {}
            for spell_id in ids[:100]:
                results[spell_id] = get_spell_name_from_dbc(spell_id)
            return json.dumps(results, indent=2)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def compare_spell_dbc_vs_proc(spell_id: int) -> str:
        """Compare DBC proc data with spell_proc table configuration."""
        try:
            from ..db import execute_query

            dbc = get_spell_dbc()
            dbc_spell = dbc.get(spell_id)

            proc_data = execute_query(
                "SELECT * FROM spell_proc WHERE SpellId = %s", "world", (spell_id,))

            result = {
                "spell_id": spell_id,
                "name": dbc_spell.name if dbc_spell else "Not in DBC"
            }

            if dbc_spell:
                result["dbc"] = {
                    "ProcFlags": hex(dbc_spell.proc_flags),
                    "ProcChance": dbc_spell.proc_chance,
                    "ProcCharges": dbc_spell.proc_charges,
                    "SpellFamilyName": dbc_spell.spell_family_name,
                    "SpellFamilyFlags": [hex(f) for f in dbc_spell.spell_family_flags],
                }
            else:
                result["dbc"] = None

            if proc_data:
                row = proc_data[0]
                result["spell_proc"] = {
                    "ProcFlags": hex(row.get("ProcFlags", 0)),
                    "Chance": row.get("Chance", 0),
                    "ProcsPerMinute": row.get("ProcsPerMinute", 0),
                    "Charges": row.get("Charges", 0),
                    "Cooldown": row.get("Cooldown", 0),
                    "SpellFamilyName": row.get("SpellFamilyName", 0),
                    "SpellFamilyMask": [
                        hex(row.get("SpellFamilyMask0", 0)),
                        hex(row.get("SpellFamilyMask1", 0)),
                        hex(row.get("SpellFamilyMask2", 0)),
                    ],
                    "SpellTypeMask": hex(row.get("SpellTypeMask", 0)),
                    "SpellPhaseMask": hex(row.get("SpellPhaseMask", 0)),
                    "HitMask": hex(row.get("HitMask", 0)),
                    "AttributesMask": hex(row.get("AttributesMask", 0)),
                }
                result["using"] = "spell_proc (overrides DBC)"
            else:
                result["spell_proc"] = None
                result["using"] = "DBC defaults"

            if dbc_spell and proc_data:
                proc_flags = proc_data[0].get("ProcFlags", 0)
                if proc_flags != 0 and dbc_spell.proc_flags != proc_flags:
                    result["_note"] = "spell_proc ProcFlags differ from DBC - spell_proc values are used"

            return json.dumps(result, indent=2, default=str)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def get_dbc_stats() -> str:
        """Get statistics about the loaded Spell.dbc."""
        try:
            dbc = get_spell_dbc()
            stats = dbc.get_stats()
            stats["file"] = dbc.filepath
            return json.dumps(stats, indent=2)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def search_spells_by_proc_flags(flags: str, limit: int = 50) -> str:
        """Search Spell.dbc for spells with specific proc flag bits set. flags: hex (e.g. '0x40000')."""
        try:
            dbc = get_spell_dbc()
            flags_int = int(flags, 16) if flags.startswith('0x') else int(flags)
            results = dbc.find_by_proc_flags(flags_int, limit)

            compact = [{
                "Id": s["Id"], "Name": s["Name"], "Rank": s.get("Rank", ""),
                "ProcFlags": s.get("ProcFlags", "0x0"),
                "ProcChance": s.get("ProcChance", 0),
                "ProcCharges": s.get("ProcCharges", 0),
            } for s in results]

            return json.dumps({"count": len(compact), "spells": compact}, indent=2)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def search_spells_by_attribute(attr_index: int, mask: str, limit: int = 50) -> str:
        """Search Spell.dbc for spells with specific attribute bits. attr_index: 0=Attributes, 1=Ex, ..., 7=Ex7. mask: hex bitmask."""
        try:
            dbc = get_spell_dbc()
            mask_int = int(mask, 16) if mask.startswith('0x') else int(mask)
            results = dbc.find_by_attribute(attr_index, mask_int, limit)

            attr_names = [
                "Attributes", "AttributesEx", "AttributesEx2", "AttributesEx3",
                "AttributesEx4", "AttributesEx5", "AttributesEx6", "AttributesEx7",
            ]
            attr_field = attr_names[attr_index] if 0 <= attr_index < 8 else "Unknown"

            compact = [{
                "Id": s["Id"], "Name": s["Name"], "Rank": s.get("Rank", ""),
                attr_field: s.get(attr_field, "0x0"),
            } for s in results]

            return json.dumps({"count": len(compact), "attr_field": attr_field, "mask": mask, "spells": compact}, indent=2)
        except (ValueError, Exception) as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def search_spells_by_family_mask(masks: str, family: Optional[int] = None,
                                      school_mask: Optional[str] = None, limit: int = 50) -> str:
        """Search Spell.dbc for spells matching SpellFamilyFlags. masks: comma-separated hex (e.g. '0x67,0x3800002,0x0'). family: optional SpellFamilyName. school_mask: optional hex."""
        try:
            dbc = get_spell_dbc()

            mask_list = []
            for m in masks.split(','):
                m = m.strip()
                mask_list.append(int(m, 16) if m.startswith('0x') else int(m))
            while len(mask_list) < 3:
                mask_list.append(0)

            school_mask_int = None
            if school_mask:
                school_mask_int = int(school_mask, 16) if school_mask.startswith('0x') else int(school_mask)

            results = dbc.find_by_spell_family_mask(mask_list, family=family,
                                                     school_mask=school_mask_int, limit=limit)

            compact = [{
                "Id": s["Id"], "Name": s["Name"], "Rank": s.get("Rank", ""),
                "Family": get_spell_family_name(s.get("SpellFamilyName", 0)),
                "SpellFamilyFlags": s.get("SpellFamilyFlags"),
                "SchoolMask": s.get("SchoolMask"),
            } for s in results]

            return json.dumps({"count": len(compact), "spells": compact}, indent=2)
        except Exception as e:
            return json.dumps({"error": str(e)})

    @mcp.tool()
    def search_spells_by_aura_type(aura_type: int, limit: int = 50) -> str:
        """Search Spell.dbc for spells with a specific effect aura type (e.g. 42 for SPELL_AURA_PROC_TRIGGER_SPELL)."""
        try:
            dbc = get_spell_dbc()
            results = dbc.find_by_aura_type(aura_type, limit)

            compact = []
            for s in results:
                effects = [i for i, e in enumerate(s.get("Effects", [])) if e.get("AuraName") == aura_type]
                compact.append({
                    "Id": s["Id"], "Name": s["Name"], "Rank": s.get("Rank", ""),
                    "matching_effects": effects,
                })

            return json.dumps({"count": len(compact), "aura_type": aura_type, "spells": compact}, indent=2)
        except Exception as e:
            return json.dumps({"error": str(e)})
