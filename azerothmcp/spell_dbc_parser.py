#!/usr/bin/env python3
"""
Spell.dbc Parser for WoW 3.3.5a (WotLK)

This tool parses the binary Spell.dbc file and provides various output formats.

Usage:
    python spell_dbc_parser.py <path_to_spell.dbc> [options]

Options:
    --spell <id>        Get a specific spell by ID
    --search <name>     Search spells by name (case-insensitive)
    --proc-flags <hex>  Find spells with specific proc flags
    --family <id>       Filter by spell family
    --json              Output as JSON
    --csv               Output as CSV
    --limit <n>         Limit results (default: 50)
    --stats             Show DBC statistics
"""

import struct
import argparse
import json
import logging
import sys
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Any, BinaryIO
from pathlib import Path

logger = logging.getLogger(__name__)


# DBC Header structure
DBC_HEADER_FORMAT = '<4sIIII'  # magic, record_count, field_count, record_size, string_block_size
DBC_HEADER_SIZE = 20

# Spell.dbc record format for WotLK 3.3.5a
# Total fields: 234 (some are arrays)
SPELL_RECORD_FORMAT = (
    '<'     # Little-endian
    'I'     # 0: ID
    'I'     # 1: Category
    'I'     # 2: DispelType
    'I'     # 3: Mechanic
    'I'     # 4: Attributes
    'I'     # 5: AttributesEx
    'I'     # 6: AttributesEx2
    'I'     # 7: AttributesEx3
    'I'     # 8: AttributesEx4
    'I'     # 9: AttributesEx5
    'I'     # 10: AttributesEx6
    'I'     # 11: AttributesEx7
    'Q'     # 12-13: ShapeshiftMask (uint64)
    'Q'     # 14-15: ShapeshiftExclude (uint64)
    'I'     # 16: Targets
    'I'     # 17: TargetCreatureType
    'I'     # 18: RequiresSpellFocus
    'I'     # 19: FacingCasterFlags
    'I'     # 20: CasterAuraState
    'I'     # 21: TargetAuraState
    'I'     # 22: ExcludeCasterAuraState
    'I'     # 23: ExcludeTargetAuraState
    'I'     # 24: CasterAuraSpell
    'I'     # 25: TargetAuraSpell
    'I'     # 26: ExcludeCasterAuraSpell
    'I'     # 27: ExcludeTargetAuraSpell
    'I'     # 28: CastingTimeIndex
    'I'     # 29: RecoveryTime
    'I'     # 30: CategoryRecoveryTime
    'I'     # 31: InterruptFlags
    'I'     # 32: AuraInterruptFlags
    'I'     # 33: ChannelInterruptFlags
    'I'     # 34: ProcTypeMask (ProcFlags)
    'I'     # 35: ProcChance
    'I'     # 36: ProcCharges
    'I'     # 37: MaxLevel
    'I'     # 38: BaseLevel
    'I'     # 39: SpellLevel
    'I'     # 40: DurationIndex
    'i'     # 41: PowerType (signed)
    'I'     # 42: ManaCost
    'I'     # 43: ManaCostPerLevel
    'I'     # 44: ManaPerSecond
    'I'     # 45: ManaPerSecondPerLevel
    'I'     # 46: RangeIndex
    'f'     # 47: Speed
    'I'     # 48: ModalNextSpell
    'I'     # 49: CumulativeAura (StackAmount)
    '2I'    # 50-51: Totem[2]
    '8i'    # 52-59: Reagent[8] (signed)
    '8I'    # 60-67: ReagentCount[8]
    'i'     # 68: EquippedItemClass (signed)
    'i'     # 69: EquippedItemSubclass (signed)
    'i'     # 70: EquippedItemInvTypes (signed)
    '3I'    # 71-73: Effect[3]
    '3i'    # 74-76: EffectDieSides[3] (signed)
    '3f'    # 77-79: EffectRealPointsPerLevel[3]
    '3i'    # 80-82: EffectBasePoints[3] (signed)
    '3I'    # 83-85: EffectMechanic[3]
    '3I'    # 86-88: ImplicitTargetA[3]
    '3I'    # 89-91: ImplicitTargetB[3]
    '3I'    # 92-94: EffectRadiusIndex[3]
    '3I'    # 95-97: EffectAura[3]
    '3I'    # 98-100: EffectAuraPeriod[3]
    '3f'    # 101-103: EffectMultipleValue[3]
    '3I'    # 104-106: EffectChainTargets[3]
    '3I'    # 107-109: EffectItemType[3]
    '3i'    # 110-112: EffectMiscValue[3] (signed)
    '3i'    # 113-115: EffectMiscValueB[3] (signed)
    '3I'    # 116-118: EffectTriggerSpell[3]
    '3f'    # 119-121: EffectPointsPerCombo[3]
    '3I'    # 122-124: EffectSpellClassMaskA[3]
    '3I'    # 125-127: EffectSpellClassMaskB[3]
    '3I'    # 128-130: EffectSpellClassMaskC[3]
    '2I'    # 131-132: SpellVisualID[2]
    'I'     # 133: SpellIconID
    'I'     # 134: ActiveIconID
    'I'     # 135: SpellPriority
    '16I'   # 136-151: Name_Lang[16] (string offsets)
    'I'     # 152: Name_Lang_Mask
    '16I'   # 153-168: NameSubtext_Lang[16] (string offsets)
    'I'     # 169: NameSubtext_Lang_Mask
    '16I'   # 170-185: Description_Lang[16] (string offsets)
    'I'     # 186: Description_Lang_Mask
    '16I'   # 187-202: AuraDescription_Lang[16] (string offsets)
    'I'     # 203: AuraDescription_Lang_Mask
    'I'     # 204: ManaCostPct
    'I'     # 205: StartRecoveryCategory
    'I'     # 206: StartRecoveryTime
    'I'     # 207: MaxTargetLevel
    'I'     # 208: SpellClassSet (SpellFamilyName)
    '3I'    # 209-211: SpellClassMask[3] (SpellFamilyFlags)
    'I'     # 212: MaxTargets
    'I'     # 213: DefenseType
    'I'     # 214: PreventionType
    'I'     # 215: StanceBarOrder
    '3f'    # 216-218: EffectChainAmplitude[3]
    'I'     # 219: MinFactionID
    'I'     # 220: MinReputation
    'I'     # 221: RequiredAuraVision
    '2I'    # 222-223: RequiredTotemCategoryID[2]
    'i'     # 224: RequiredAreasID (signed)
    'I'     # 225: SchoolMask
    'I'     # 226: RuneCostID
    'I'     # 227: SpellMissileID
    'i'     # 228: PowerDisplayID (signed)
    '3f'    # 229-231: EffectBonusMultiplier[3]
    'I'     # 232: SpellDescriptionVariableID
    'I'     # 233: SpellDifficultyID
)

# Spell Family Names
SPELL_FAMILY_NAMES = {
    0: 'SPELLFAMILY_GENERIC',
    3: 'SPELLFAMILY_MAGE',
    4: 'SPELLFAMILY_WARRIOR',
    5: 'SPELLFAMILY_WARLOCK',
    6: 'SPELLFAMILY_PRIEST',
    7: 'SPELLFAMILY_DRUID',
    8: 'SPELLFAMILY_ROGUE',
    9: 'SPELLFAMILY_HUNTER',
    10: 'SPELLFAMILY_PALADIN',
    11: 'SPELLFAMILY_SHAMAN',
    13: 'SPELLFAMILY_POTION',
    15: 'SPELLFAMILY_DEATHKNIGHT',
    17: 'SPELLFAMILY_PET',
}

# Proc Flags
PROC_FLAGS = {
    0x00000001: 'PROC_FLAG_KILLED',
    0x00000002: 'PROC_FLAG_KILL',
    0x00000004: 'PROC_FLAG_DONE_MELEE_AUTO_ATTACK',
    0x00000008: 'PROC_FLAG_TAKEN_MELEE_AUTO_ATTACK',
    0x00000010: 'PROC_FLAG_DONE_SPELL_MELEE_DMG_CLASS',
    0x00000020: 'PROC_FLAG_TAKEN_SPELL_MELEE_DMG_CLASS',
    0x00000040: 'PROC_FLAG_DONE_RANGED_AUTO_ATTACK',
    0x00000080: 'PROC_FLAG_TAKEN_RANGED_AUTO_ATTACK',
    0x00000100: 'PROC_FLAG_DONE_SPELL_RANGED_DMG_CLASS',
    0x00000200: 'PROC_FLAG_TAKEN_SPELL_RANGED_DMG_CLASS',
    0x00000400: 'PROC_FLAG_DONE_SPELL_NONE_DMG_CLASS_POS',
    0x00000800: 'PROC_FLAG_TAKEN_SPELL_NONE_DMG_CLASS_POS',
    0x00001000: 'PROC_FLAG_DONE_SPELL_NONE_DMG_CLASS_NEG',
    0x00002000: 'PROC_FLAG_TAKEN_SPELL_NONE_DMG_CLASS_NEG',
    0x00004000: 'PROC_FLAG_DONE_SPELL_MAGIC_DMG_CLASS_POS',
    0x00008000: 'PROC_FLAG_TAKEN_SPELL_MAGIC_DMG_CLASS_POS',
    0x00010000: 'PROC_FLAG_DONE_SPELL_MAGIC_DMG_CLASS_NEG',
    0x00020000: 'PROC_FLAG_TAKEN_SPELL_MAGIC_DMG_CLASS_NEG',
    0x00040000: 'PROC_FLAG_DONE_PERIODIC',
    0x00080000: 'PROC_FLAG_TAKEN_PERIODIC',
    0x00100000: 'PROC_FLAG_TAKEN_DAMAGE',
    0x00200000: 'PROC_FLAG_DONE_TRAP_ACTIVATION',
    0x00400000: 'PROC_FLAG_DONE_MAINHAND_ATTACK',
    0x00800000: 'PROC_FLAG_DONE_OFFHAND_ATTACK',
    0x01000000: 'PROC_FLAG_DEATH',
}

# School Mask
SCHOOL_MASK = {
    0x01: 'PHYSICAL',
    0x02: 'HOLY',
    0x04: 'FIRE',
    0x08: 'NATURE',
    0x10: 'FROST',
    0x20: 'SHADOW',
    0x40: 'ARCANE',
}


@dataclass
class SpellEffect:
    """Represents a single spell effect."""
    index: int
    effect: int
    die_sides: int
    base_points: int
    mechanic: int
    target_a: int
    target_b: int
    radius_index: int
    aura: int
    amplitude: int
    chain_targets: int
    item_type: int
    misc_value: int
    misc_value_b: int
    trigger_spell: int
    points_per_combo: float
    class_mask_a: int
    class_mask_b: int
    class_mask_c: int
    chain_amplitude: float
    bonus_multiplier: float


@dataclass
class Spell:
    """Represents a parsed spell from Spell.dbc."""
    id: int
    name: str
    rank: str
    description: str
    aura_description: str
    category: int
    dispel_type: int
    mechanic: int
    attributes: int
    attributes_ex: int
    attributes_ex2: int
    attributes_ex3: int
    attributes_ex4: int
    attributes_ex5: int
    attributes_ex6: int
    attributes_ex7: int
    shapeshift_mask: int
    shapeshift_exclude: int
    targets: int
    target_creature_type: int
    requires_spell_focus: int
    facing_caster_flags: int
    caster_aura_state: int
    target_aura_state: int
    exclude_caster_aura_state: int
    exclude_target_aura_state: int
    caster_aura_spell: int
    target_aura_spell: int
    exclude_caster_aura_spell: int
    exclude_target_aura_spell: int
    casting_time_index: int
    recovery_time: int
    category_recovery_time: int
    interrupt_flags: int
    aura_interrupt_flags: int
    channel_interrupt_flags: int
    proc_flags: int
    proc_chance: int
    proc_charges: int
    max_level: int
    base_level: int
    spell_level: int
    duration_index: int
    power_type: int
    mana_cost: int
    mana_cost_per_level: int
    mana_per_second: int
    mana_per_second_per_level: int
    range_index: int
    speed: float
    modal_next_spell: int
    stack_amount: int
    totem: List[int]
    reagent: List[int]
    reagent_count: List[int]
    equipped_item_class: int
    equipped_item_subclass: int
    equipped_item_inv_types: int
    effects: List[SpellEffect]
    spell_visual_id: List[int]
    spell_icon_id: int
    active_icon_id: int
    spell_priority: int
    mana_cost_pct: int
    start_recovery_category: int
    start_recovery_time: int
    max_target_level: int
    spell_family_name: int
    spell_family_flags: List[int]
    max_targets: int
    defense_type: int
    prevention_type: int
    stance_bar_order: int
    min_faction_id: int
    min_reputation: int
    required_aura_vision: int
    required_totem_category: List[int]
    required_areas_id: int
    school_mask: int
    rune_cost_id: int
    spell_missile_id: int
    power_display_id: int
    spell_description_variable_id: int
    spell_difficulty_id: int

    def get_proc_flags_names(self) -> List[str]:
        """Decode proc flags into human-readable names."""
        names = []
        for flag, name in PROC_FLAGS.items():
            if self.proc_flags & flag:
                names.append(name)
        return names

    def get_school_names(self) -> List[str]:
        """Decode school mask into human-readable names."""
        names = []
        for flag, name in SCHOOL_MASK.items():
            if self.school_mask & flag:
                names.append(name)
        return names

    def get_family_name(self) -> str:
        """Get the spell family name."""
        return SPELL_FAMILY_NAMES.get(self.spell_family_name, f'UNKNOWN_{self.spell_family_name}')

    def to_dict(self, compact: bool = False) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        if compact:
            return {
                'id': self.id,
                'name': self.name,
                'rank': self.rank,
                'spell_family': self.get_family_name(),
                'school_mask': hex(self.school_mask),
                'schools': self.get_school_names(),
                'proc_flags': hex(self.proc_flags),
                'proc_flags_decoded': self.get_proc_flags_names(),
                'proc_chance': self.proc_chance,
                'proc_charges': self.proc_charges,
                'effects': [
                    {
                        'index': e.index,
                        'effect': e.effect,
                        'aura': e.aura,
                        'trigger_spell': e.trigger_spell,
                        'base_points': e.base_points,
                    }
                    for e in self.effects if e.effect != 0
                ]
            }
        else:
            result = asdict(self)
            result['proc_flags_decoded'] = self.get_proc_flags_names()
            result['school_names'] = self.get_school_names()
            result['spell_family_str'] = self.get_family_name()
            return result


class SpellDBCParser:
    """Parser for Spell.dbc files."""

    def __init__(self, filepath: str):
        self.filepath = Path(filepath)
        self.record_count = 0
        self.field_count = 0
        self.record_size = 0
        self.string_block_size = 0
        self.string_block: bytes = b''
        self.spells: Dict[int, Spell] = {}
        self._raw_records: List[tuple] = []

    def _read_string(self, offset: int) -> str:
        """Read a null-terminated string from the string block."""
        if offset == 0 or offset >= len(self.string_block):
            return ''
        end = self.string_block.find(b'\x00', offset)
        if end == -1:
            end = len(self.string_block)
        return self.string_block[offset:end].decode('utf-8', errors='replace')

    def parse(self) -> None:
        """Parse the DBC file."""
        with open(self.filepath, 'rb') as f:
            # Read header
            header_data = f.read(DBC_HEADER_SIZE)
            magic, self.record_count, self.field_count, self.record_size, self.string_block_size = \
                struct.unpack(DBC_HEADER_FORMAT, header_data)

            if magic != b'WDBC':
                raise ValueError(f"Invalid DBC magic: {magic}")

            logger.info(f"Parsing {self.filepath.name}: {self.record_count} records, {self.record_size} bytes/record")

            # Calculate expected record size
            expected_size = struct.calcsize(SPELL_RECORD_FORMAT)
            if self.record_size != expected_size:
                logger.warning(f"Expected record size {expected_size}, got {self.record_size}")

            # Read all records
            records_data = f.read(self.record_count * self.record_size)

            # Read string block
            self.string_block = f.read(self.string_block_size)

            # Parse each record
            for i in range(self.record_count):
                offset = i * self.record_size
                record_data = records_data[offset:offset + self.record_size]

                try:
                    record = struct.unpack(SPELL_RECORD_FORMAT, record_data[:expected_size])
                    spell = self._parse_record(record)
                    self.spells[spell.id] = spell
                except struct.error as e:
                    logger.error(f"Error parsing record {i}: {e}")
                    continue

            logger.info(f"Successfully parsed {len(self.spells)} spells")

    def _parse_record(self, record: tuple) -> Spell:
        """Parse a single record tuple into a Spell object."""
        idx = 0

        def get(count=1):
            nonlocal idx
            if count == 1:
                val = record[idx]
                idx += 1
                return val
            else:
                val = record[idx:idx + count]
                idx += count
                return list(val)

        spell_id = get()
        category = get()
        dispel_type = get()
        mechanic = get()
        attributes = get()
        attributes_ex = get()
        attributes_ex2 = get()
        attributes_ex3 = get()
        attributes_ex4 = get()
        attributes_ex5 = get()
        attributes_ex6 = get()
        attributes_ex7 = get()
        shapeshift_mask = get()
        shapeshift_exclude = get()
        targets = get()
        target_creature_type = get()
        requires_spell_focus = get()
        facing_caster_flags = get()
        caster_aura_state = get()
        target_aura_state = get()
        exclude_caster_aura_state = get()
        exclude_target_aura_state = get()
        caster_aura_spell = get()
        target_aura_spell = get()
        exclude_caster_aura_spell = get()
        exclude_target_aura_spell = get()
        casting_time_index = get()
        recovery_time = get()
        category_recovery_time = get()
        interrupt_flags = get()
        aura_interrupt_flags = get()
        channel_interrupt_flags = get()
        proc_flags = get()
        proc_chance = get()
        proc_charges = get()
        max_level = get()
        base_level = get()
        spell_level = get()
        duration_index = get()
        power_type = get()
        mana_cost = get()
        mana_cost_per_level = get()
        mana_per_second = get()
        mana_per_second_per_level = get()
        range_index = get()
        speed = get()
        modal_next_spell = get()
        stack_amount = get()
        totem = get(2)
        reagent = get(8)
        reagent_count = get(8)
        equipped_item_class = get()
        equipped_item_subclass = get()
        equipped_item_inv_types = get()

        # Effects (3 each)
        effect = get(3)
        effect_die_sides = get(3)
        effect_real_points_per_level = get(3)
        effect_base_points = get(3)
        effect_mechanic = get(3)
        implicit_target_a = get(3)
        implicit_target_b = get(3)
        effect_radius_index = get(3)
        effect_aura = get(3)
        effect_aura_period = get(3)
        effect_multiple_value = get(3)
        effect_chain_targets = get(3)
        effect_item_type = get(3)
        effect_misc_value = get(3)
        effect_misc_value_b = get(3)
        effect_trigger_spell = get(3)
        effect_points_per_combo = get(3)
        effect_class_mask_a = get(3)
        effect_class_mask_b = get(3)
        effect_class_mask_c = get(3)

        spell_visual_id = get(2)
        spell_icon_id = get()
        active_icon_id = get()
        spell_priority = get()

        # Name strings (16 locales + mask)
        name_offsets = get(16)
        name_mask = get()

        # Rank strings (16 locales + mask)
        rank_offsets = get(16)
        rank_mask = get()

        # Description strings (16 locales + mask)
        description_offsets = get(16)
        description_mask = get()

        # Aura description strings (16 locales + mask)
        aura_description_offsets = get(16)
        aura_description_mask = get()

        mana_cost_pct = get()
        start_recovery_category = get()
        start_recovery_time = get()
        max_target_level = get()
        spell_family_name = get()
        spell_family_flags = get(3)
        max_targets = get()
        defense_type = get()
        prevention_type = get()
        stance_bar_order = get()
        effect_chain_amplitude = get(3)
        min_faction_id = get()
        min_reputation = get()
        required_aura_vision = get()
        required_totem_category = get(2)
        required_areas_id = get()
        school_mask = get()
        rune_cost_id = get()
        spell_missile_id = get()
        power_display_id = get()
        effect_bonus_multiplier = get(3)
        spell_description_variable_id = get()
        spell_difficulty_id = get()

        # Get strings (use enUS - index 0)
        name = self._read_string(name_offsets[0])
        rank = self._read_string(rank_offsets[0])
        description = self._read_string(description_offsets[0])
        aura_description = self._read_string(aura_description_offsets[0])

        # Build effects list
        effects = []
        for i in range(3):
            effects.append(SpellEffect(
                index=i,
                effect=effect[i],
                die_sides=effect_die_sides[i],
                base_points=effect_base_points[i],
                mechanic=effect_mechanic[i],
                target_a=implicit_target_a[i],
                target_b=implicit_target_b[i],
                radius_index=effect_radius_index[i],
                aura=effect_aura[i],
                amplitude=effect_aura_period[i],
                chain_targets=effect_chain_targets[i],
                item_type=effect_item_type[i],
                misc_value=effect_misc_value[i],
                misc_value_b=effect_misc_value_b[i],
                trigger_spell=effect_trigger_spell[i],
                points_per_combo=effect_points_per_combo[i],
                class_mask_a=effect_class_mask_a[i],
                class_mask_b=effect_class_mask_b[i],
                class_mask_c=effect_class_mask_c[i],
                chain_amplitude=effect_chain_amplitude[i],
                bonus_multiplier=effect_bonus_multiplier[i],
            ))

        return Spell(
            id=spell_id,
            name=name,
            rank=rank,
            description=description,
            aura_description=aura_description,
            category=category,
            dispel_type=dispel_type,
            mechanic=mechanic,
            attributes=attributes,
            attributes_ex=attributes_ex,
            attributes_ex2=attributes_ex2,
            attributes_ex3=attributes_ex3,
            attributes_ex4=attributes_ex4,
            attributes_ex5=attributes_ex5,
            attributes_ex6=attributes_ex6,
            attributes_ex7=attributes_ex7,
            shapeshift_mask=shapeshift_mask,
            shapeshift_exclude=shapeshift_exclude,
            targets=targets,
            target_creature_type=target_creature_type,
            requires_spell_focus=requires_spell_focus,
            facing_caster_flags=facing_caster_flags,
            caster_aura_state=caster_aura_state,
            target_aura_state=target_aura_state,
            exclude_caster_aura_state=exclude_caster_aura_state,
            exclude_target_aura_state=exclude_target_aura_state,
            caster_aura_spell=caster_aura_spell,
            target_aura_spell=target_aura_spell,
            exclude_caster_aura_spell=exclude_caster_aura_spell,
            exclude_target_aura_spell=exclude_target_aura_spell,
            casting_time_index=casting_time_index,
            recovery_time=recovery_time,
            category_recovery_time=category_recovery_time,
            interrupt_flags=interrupt_flags,
            aura_interrupt_flags=aura_interrupt_flags,
            channel_interrupt_flags=channel_interrupt_flags,
            proc_flags=proc_flags,
            proc_chance=proc_chance,
            proc_charges=proc_charges,
            max_level=max_level,
            base_level=base_level,
            spell_level=spell_level,
            duration_index=duration_index,
            power_type=power_type,
            mana_cost=mana_cost,
            mana_cost_per_level=mana_cost_per_level,
            mana_per_second=mana_per_second,
            mana_per_second_per_level=mana_per_second_per_level,
            range_index=range_index,
            speed=speed,
            modal_next_spell=modal_next_spell,
            stack_amount=stack_amount,
            totem=totem,
            reagent=reagent,
            reagent_count=reagent_count,
            equipped_item_class=equipped_item_class,
            equipped_item_subclass=equipped_item_subclass,
            equipped_item_inv_types=equipped_item_inv_types,
            effects=effects,
            spell_visual_id=spell_visual_id,
            spell_icon_id=spell_icon_id,
            active_icon_id=active_icon_id,
            spell_priority=spell_priority,
            mana_cost_pct=mana_cost_pct,
            start_recovery_category=start_recovery_category,
            start_recovery_time=start_recovery_time,
            max_target_level=max_target_level,
            spell_family_name=spell_family_name,
            spell_family_flags=spell_family_flags,
            max_targets=max_targets,
            defense_type=defense_type,
            prevention_type=prevention_type,
            stance_bar_order=stance_bar_order,
            min_faction_id=min_faction_id,
            min_reputation=min_reputation,
            required_aura_vision=required_aura_vision,
            required_totem_category=required_totem_category,
            required_areas_id=required_areas_id,
            school_mask=school_mask,
            rune_cost_id=rune_cost_id,
            spell_missile_id=spell_missile_id,
            power_display_id=power_display_id,
            spell_description_variable_id=spell_description_variable_id,
            spell_difficulty_id=spell_difficulty_id,
        )

    def get_spell(self, spell_id: int) -> Optional[Spell]:
        """Get a spell by ID."""
        return self.spells.get(spell_id)

    def search_by_name(self, pattern: str, limit: int = 50) -> List[Spell]:
        """Search spells by name (case-insensitive)."""
        pattern_lower = pattern.lower()
        results = []
        for spell in self.spells.values():
            if pattern_lower in spell.name.lower():
                results.append(spell)
                if len(results) >= limit:
                    break
        return results

    def find_by_proc_flags(self, flags: int, limit: int = 50) -> List[Spell]:
        """Find spells with specific proc flags set."""
        results = []
        for spell in self.spells.values():
            if spell.proc_flags & flags:
                results.append(spell)
                if len(results) >= limit:
                    break
        return results

    def find_by_family(self, family: int, limit: int = 50) -> List[Spell]:
        """Find spells by spell family."""
        results = []
        for spell in self.spells.values():
            if spell.spell_family_name == family:
                results.append(spell)
                if len(results) >= limit:
                    break
        return results

    def find_by_attribute(self, attr_index: int, mask: int, limit: int = 50) -> List[Spell]:
        """Find spells with specific attribute bits set.

        Args:
            attr_index: 0=Attributes, 1=AttributesEx, 2=Ex2, ..., 7=Ex7
            mask: Bitmask to match (spell must have all bits set)
            limit: Maximum results to return
        """
        attr_fields = [
            'attributes', 'attributes_ex', 'attributes_ex2',
            'attributes_ex3', 'attributes_ex4', 'attributes_ex5',
            'attributes_ex6', 'attributes_ex7',
        ]
        if attr_index < 0 or attr_index >= len(attr_fields):
            raise ValueError(f"attr_index must be 0-7, got {attr_index}")
        field_name = attr_fields[attr_index]
        results = []
        for spell in self.spells.values():
            val = getattr(spell, field_name)
            if (val & mask) == mask:
                results.append(spell)
                if len(results) >= limit:
                    break
        return results

    def find_by_spell_family_mask(self, masks: List[int], family: Optional[int] = None,
                                   school_mask: Optional[int] = None, limit: int = 50) -> List[Spell]:
        """Find spells whose SpellFamilyFlags overlap with the given masks.

        Args:
            masks: List of 3 mask values [mask0, mask1, mask2] to match against SpellFamilyFlags
            family: Optional spell family ID to filter by
            school_mask: Optional school mask - spell must have at least one matching school
            limit: Maximum results to return
        """
        results = []
        for spell in self.spells.values():
            # Filter by family if specified
            if family is not None and spell.spell_family_name != family:
                continue

            # Filter by school mask if specified
            if school_mask is not None and not (spell.school_mask & school_mask):
                continue

            # Check if spell family flags overlap with any of the masks
            flags = spell.spell_family_flags
            if len(flags) < 3:
                flags = flags + [0] * (3 - len(flags))

            matches = False
            for i in range(3):
                if masks[i] and (flags[i] & masks[i]):
                    matches = True
                    break

            if matches:
                results.append(spell)
                if len(results) >= limit:
                    break

        return results

    def find_by_aura_type(self, aura_type: int, limit: int = 50) -> List[Spell]:
        """Find spells that have an effect with the given aura type."""
        results = []
        for spell in self.spells.values():
            for effect in spell.effects:
                if effect.aura == aura_type:
                    results.append(spell)
                    break
            if len(results) >= limit:
                break
        return results

    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about the parsed DBC."""
        family_counts = {}
        proc_counts = {}
        spells_with_procs = 0

        for spell in self.spells.values():
            # Count by family
            family_name = spell.get_family_name()
            family_counts[family_name] = family_counts.get(family_name, 0) + 1

            # Count proc flags
            if spell.proc_flags:
                spells_with_procs += 1
                for flag, name in PROC_FLAGS.items():
                    if spell.proc_flags & flag:
                        proc_counts[name] = proc_counts.get(name, 0) + 1

        return {
            'total_spells': len(self.spells),
            'spells_with_proc_flags': spells_with_procs,
            'spells_by_family': dict(sorted(family_counts.items(), key=lambda x: -x[1])),
            'proc_flag_usage': dict(sorted(proc_counts.items(), key=lambda x: -x[1])),
        }


def main():
    parser = argparse.ArgumentParser(description='Parse Spell.dbc files for WoW 3.3.5a')
    parser.add_argument('dbc_file', help='Path to Spell.dbc file')
    parser.add_argument('--spell', type=int, help='Get a specific spell by ID')
    parser.add_argument('--search', type=str, help='Search spells by name')
    parser.add_argument('--proc-flags', type=str, help='Find spells with proc flags (hex, e.g., 0x40000)')
    parser.add_argument('--family', type=int, help='Filter by spell family ID')
    parser.add_argument('--attribute', type=str,
                        help='Filter by attribute bitmask: N:0xMASK where N=0-7 '
                             '(0=Attributes, 1=Ex, 2=Ex2, ..., 7=Ex7). '
                             'E.g., 3:0x80000 for SPELL_ATTR3_INSTANT_TARGET_PROCS')
    parser.add_argument('--spell-family-mask', type=str, help='Filter by SpellFamilyFlags mask (comma-separated hex, e.g., 0x67,0x3800002,0x0)')
    parser.add_argument('--school-mask', type=str, help='Filter by school mask (hex, e.g., 0x48 for Arcane+Nature)')
    parser.add_argument('--aura-type', type=int, help='Find spells with a specific effect aura type (e.g., 109 for ADD_TARGET_TRIGGER)')
    parser.add_argument('--json', action='store_true', help='Output as JSON')
    parser.add_argument('--compact', action='store_true', help='Compact output (fewer fields)')
    parser.add_argument('--names-only', action='store_true', help='Show unique spell names only (combines ranks)')
    parser.add_argument('--limit', type=int, default=50, help='Limit results')
    parser.add_argument('--stats', action='store_true', help='Show DBC statistics')

    args = parser.parse_args()

    # Parse the DBC file
    dbc = SpellDBCParser(args.dbc_file)
    dbc.parse()

    results = []

    if args.stats:
        stats = dbc.get_stats()
        if args.json:
            print(json.dumps(stats, indent=2))
        else:
            print(f"\n=== DBC Statistics ===")
            print(f"Total spells: {stats['total_spells']}")
            print(f"Spells with proc flags: {stats['spells_with_proc_flags']}")
            print(f"\nSpells by family:")
            for family, count in stats['spells_by_family'].items():
                print(f"  {family}: {count}")
            print(f"\nProc flag usage:")
            for flag, count in stats['proc_flag_usage'].items():
                print(f"  {flag}: {count}")
        return

    if args.spell:
        spell = dbc.get_spell(args.spell)
        if spell:
            results = [spell]
        else:
            print(f"Spell {args.spell} not found")
            return

    elif args.search:
        results = dbc.search_by_name(args.search, args.limit)

    elif args.proc_flags:
        flags = int(args.proc_flags, 16) if args.proc_flags.startswith('0x') else int(args.proc_flags)
        results = dbc.find_by_proc_flags(flags, args.limit)

    elif args.attribute:
        parts = args.attribute.split(':')
        if len(parts) != 2:
            print("Error: --attribute format is N:0xMASK (e.g., 3:0x80000)")
            return
        attr_index = int(parts[0])
        mask_str = parts[1].strip()
        mask = int(mask_str, 16) if mask_str.startswith('0x') else int(mask_str)
        results = dbc.find_by_attribute(attr_index, mask, args.limit)

    elif args.spell_family_mask:
        # Parse mask values (comma-separated hex)
        mask_strs = args.spell_family_mask.split(',')
        masks = []
        for m in mask_strs:
            m = m.strip()
            masks.append(int(m, 16) if m.startswith('0x') else int(m))
        # Pad to 3 values
        while len(masks) < 3:
            masks.append(0)

        # Parse school mask if provided
        school_mask = None
        if args.school_mask:
            sm = args.school_mask.strip()
            school_mask = int(sm, 16) if sm.startswith('0x') else int(sm)

        results = dbc.find_by_spell_family_mask(masks, family=args.family,
                                                 school_mask=school_mask, limit=args.limit)

    elif args.aura_type is not None:
        results = dbc.find_by_aura_type(args.aura_type, args.limit)

    elif args.family is not None:
        results = dbc.find_by_family(args.family, args.limit)

    else:
        # Default: show first N spells
        results = list(dbc.spells.values())[:args.limit]

    # Output results
    if args.json:
        output = [spell.to_dict(compact=args.compact) for spell in results]
        print(json.dumps(output, indent=2))
    elif args.names_only:
        # Collect unique names with their info
        seen_names = {}
        for spell in results:
            if spell.name not in seen_names:
                seen_names[spell.name] = spell

        # Sort by name
        for name in sorted(seen_names.keys()):
            spell = seen_names[name]
            schools = ', '.join(spell.get_school_names()) or 'None'
            flags = f"[{hex(spell.spell_family_flags[0])}, {hex(spell.spell_family_flags[1])}, {hex(spell.spell_family_flags[2])}]"
            print(f"{name} ({schools}) - {flags}")

        print(f"\n--- Found {len(seen_names)} unique spell(s) ---")
    else:
        for spell in results:
            print(f"\n{'='*60}")
            print(f"[{spell.id}] {spell.name}" + (f" ({spell.rank})" if spell.rank else ""))
            print(f"  Family: {spell.get_family_name()}")
            print(f"  SpellFamilyFlags: [{hex(spell.spell_family_flags[0])}, {hex(spell.spell_family_flags[1])}, {hex(spell.spell_family_flags[2])}]")
            print(f"  School: {', '.join(spell.get_school_names()) or 'None'} ({hex(spell.school_mask)})")
            if spell.proc_flags:
                print(f"  Proc Flags: {hex(spell.proc_flags)}")
                for flag_name in spell.get_proc_flags_names():
                    print(f"    - {flag_name}")
                print(f"  Proc Chance: {spell.proc_chance}%")
                if spell.proc_charges:
                    print(f"  Proc Charges: {spell.proc_charges}")
            if not args.compact:
                for effect in spell.effects:
                    if effect.effect:
                        print(f"  Effect {effect.index}: type={effect.effect}, aura={effect.aura}, "
                              f"base={effect.base_points}, trigger={effect.trigger_spell}")

        print(f"\n--- Found {len(results)} spell(s) ---")


if __name__ == '__main__':
    main()
