"""
This stage is responsible for processing the G++ Kompendium to create a
deterministic mapping between Zielobjekte and their applicable controls.
"""
import json
import logging
import os
from typing import Dict, Any, List, Optional, Tuple

from config import app_config
from constants import GPP_KOMPENDIUM_JSON_PATH, GPP_CATALOG_PIN_SHA256, ZIELOBJEKTKATEGORIEN_CSV_PATH, ZIELOBJEKT_CONTROLS_JSON_PATH
from utils.data_loader import load_json_file, save_json_file, load_zielobjekte_csv, zielobjekt_row_name
from utils.file_utils import json_mapping_is_populated
from utils.oscal_utils import control_label

logger = logging.getLogger(__name__)

# Methodik-Praktiken (BSI-Standard 300-1 / BSI-Methodik-Grundschutz-plus-plus)
# und Risikomanagement (RISK) haben per Definition keine Zielobjektkategorien:
# alle ihre Controls — auch SOLLTE wie VRB.6.2, VRB.7.1, GC.3.1.2, PERF.2.1 —
# gehoeren in das Methodik-Profil und nicht in optionale Praktik-Prozesse.
# Seit SdT 6d4a2b8 ist RISK im Risikomanagement-Katalog in RRM/RBU/RBT/RUDK aufgeteilt.
METHODIK_PRACTICE_PREFIXES = frozenset({"GC", "STM", "UMS", "VRB", "PERF", "RISK", "RRM", "RBU", "RBT", "RUDK"})
METHODIK_CONTROL_CLASSES = frozenset({
    "BSI-Methodik-Grundschutz-plus-plus",
    "BSI-Anforderungen-zum-Risikomanagement",
})


def _find_prop_value(props_list: List[Dict[str, Any]], prop_name: str) -> Optional[str]:
    """
    Safely finds a value for a given property name in a list of property dictionaries.
    """
    if not isinstance(props_list, list):
        return None
    for prop in props_list:
        if isinstance(prop, dict) and prop.get("name") == prop_name:
            return prop.get("value")
    return None


def _process_control(control: Dict[str, Any]) -> Optional[Tuple[List[str], str, Dict[str, Any]]]:
    """
    Extracts key details, UUID, and a simplified representation of a control.
    Returns a tuple containing a list of keys (target_object_categories or special categories), UUID, and the simplified control.
    """
    uuid = _find_prop_value(control.get("props", []), "alt-identifier")
    if not uuid:
        control_id = control.get('id', 'N/A')
        logger.debug(f"Control '{control_id}' is missing 'alt-identifier' property. Skipping.")
        return None

    target_obj_val = None
    prose = ""
    modal_verb = None
    parts = control.get("parts", [])
    if isinstance(parts, list):
        for part in parts:
            if not isinstance(part, dict):
                continue
            # Attempt to find target object categories in the properties of the part
            found_target = _find_prop_value(part.get("props", []), "target_object_categories")
            if found_target and not target_obj_val:
                target_obj_val = found_target

            if part.get("name") == "statement":
                prose = part.get("prose", "")
                modal_verb = _find_prop_value(part.get("props", []), "modal_verb")

    if target_obj_val:
        keys = [k.strip() for k in target_obj_val.split(',')]
    else:
        # The practice prefix comes from the readable label (`GC.1.1`); since SdT 6d4a2b8
        # the control id is `_<uuid>` and carries no prefix.
        label = control_label(control)
        prefix = label.split('.')[0] if '.' in label else "GENERAL"
        control_class = control.get("class", "")
        if (
            modal_verb == "MUSS"
            or prefix in METHODIK_PRACTICE_PREFIXES
            or control_class in METHODIK_CONTROL_CLASSES
        ):
            keys = ["Methodik"]
        else:
            keys = [f"{prefix}_prozesse"]

    simplified_control = {
        "id": control.get("id"),
        "class": control.get("class"),
        "title": control.get("title"),
        "prose": prose,
    }

    return keys, uuid, simplified_control


def _traverse_and_extract_controls(
    node: Dict[str, Any],
    target_controls: Dict[str, Any]
) -> None:
    """
    Recursively traverses the JSON structure to find and process all control objects,
    mapping them to their applicable target objects or special categories (Methodik/prozesse).
    """
    if "controls" in node and isinstance(node["controls"], list):
        for control in node["controls"]:
            if not isinstance(control, dict):
                continue

            processed_data = _process_control(control)
            if processed_data:
                keys, uuid, simplified_control = processed_data
                for key in keys:
                    target_controls.setdefault(key, {})
                    target_controls[key][uuid] = simplified_control

            # Recursively process nested controls
            _traverse_and_extract_controls(control, target_controls)

    if "groups" in node and isinstance(node["groups"], list):
        for group in node["groups"]:
            if isinstance(group, dict):
                _traverse_and_extract_controls(group, target_controls)


def _create_target_controls_map() -> Dict[str, Any]:
    """
    Loads the G++ Kompendium and flattens it into a target-controls-map.
    """
    logger.info(f"Loading G++ Kompendium from {GPP_KOMPENDIUM_JSON_PATH}...")
    data = load_json_file(GPP_KOMPENDIUM_JSON_PATH, expected_sha256=GPP_CATALOG_PIN_SHA256)
    if not data or 'catalog' not in data:
        logger.error("G++ Kompendium is empty or missing 'catalog' key.")
        return {}

    logger.info("Starting recursive extraction of controls...")
    target_controls: Dict[str, Any] = {}
    _traverse_and_extract_controls(data['catalog'], target_controls)

    total_mappings = sum(len(controls) for controls in target_controls.values())
    logger.info(f"Extraction complete. Found {total_mappings} mappings across all targets/categories.")

    return target_controls


def _get_parent_names_recursive(
    zielobjekt_uuid: str,
    zielobjekte_raw_map: Dict[str, Any],
    visited: set
) -> List[str]:
    """
    Recursively collects the names of all parent Zielobjekte.
    """
    if zielobjekt_uuid in visited:
        logger.warning(f"Circular dependency detected for UUID: {zielobjekt_uuid}. Stopping recursion.")
        return []
    visited.add(zielobjekt_uuid)

    parent_names = []
    zielobjekt_data = zielobjekte_raw_map.get(zielobjekt_uuid)

    if not zielobjekt_data:
        return []

    parent_uuid = zielobjekt_data.get("ChildOfUUID")
    if parent_uuid and parent_uuid in zielobjekte_raw_map:
        parent_name = zielobjekte_raw_map[parent_uuid].get("Zielobjekt")
        if parent_name:
            parent_names.append(parent_name)
        parent_names.extend(_get_parent_names_recursive(parent_uuid, zielobjekte_raw_map, visited))

    return parent_names


def _create_zielobjekt_map() -> Dict[str, Any]:
    """
    Creates a map of all Zielobjekte with their names and parent names.
    """
    logger.info(f"Loading Zielobjekte from {ZIELOBJEKTKATEGORIEN_CSV_PATH}...")
    zielobjekte_data = load_zielobjekte_csv(ZIELOBJEKTKATEGORIEN_CSV_PATH)
    if not zielobjekte_data:
        logger.error("No data loaded from Zielobjekte CSV.")
        return {}

    # C.3: Create a raw map for easy lookup by UUID. Rows without a usable name are
    # skipped (zielobjekt_row_name handles the BSI's column rename).
    zielobjekte_raw_map = {
        z["UUID"].strip(): {
            "Zielobjekt": zielobjekt_row_name(z),
            "ChildOfUUID": z.get("ChildOfUUID")
        }
        for z in zielobjekte_data if "UUID" in z and zielobjekt_row_name(z)
    }

    # C.4: Recursively get all parent names for each Zielobjekt
    zielobjekt_map_with_parents = {}
    for uuid, data in zielobjekte_raw_map.items():
        own_name = data["Zielobjekt"]
        parent_names = _get_parent_names_recursive(uuid, zielobjekte_raw_map, set())

        zielobjekt_map_with_parents[uuid] = {
            "name": own_name,
            "all_applicable_names": [own_name] + parent_names
        }
    logger.info(f"Created zielobjekt-map with {len(zielobjekt_map_with_parents)} entries.")
    return zielobjekt_map_with_parents


def run_stage_gpp():
    """Main function for the stage_gpp."""
    logger.info("Starting stage_gpp...")

    # Idempotency: skip only if a VALID, non-empty map already exists. An empty/corrupt file
    # must be regenerated (same failure mode as the ED23 per-Baustein regression).
    if (
        json_mapping_is_populated(ZIELOBJEKT_CONTROLS_JSON_PATH, "zielobjekt_controls_map")
        and not app_config.overwrite_temp_files
    ):
        logger.info(
            f"Output file already exists at {ZIELOBJEKT_CONTROLS_JSON_PATH} and "
            "OVERWRITE_TEMP_FILES is false. Skipping stage_gpp."
        )
        return

    # C.2: Flatten the GPP Kompendium into a target-controls-map
    target_controls_map = _create_target_controls_map()
    if not target_controls_map:
        logger.error("Failed to create target-controls-map. Aborting stage_gpp.")
        return

    # C.3 & C.4: Create the zielobjekt-map with parent inheritance
    zielobjekt_map = _create_zielobjekt_map()
    if not zielobjekt_map:
        logger.error("Failed to create zielobjekt-map. Aborting stage_gpp.")
        return

    # C.5: Match controls from target-controls-map to the zielobjekt-map
    logger.info("Matching controls to Zielobjekte...")
    final_zielobjekt_controls_map = {}
    for uuid, data in zielobjekt_map.items():
        applicable_controls = set()
        for name in data["all_applicable_names"]:
            if name in target_controls_map:
                # The controls are nested under their UUIDs, so we extract the 'id' from each.
                for control_data in target_controls_map[name].values():
                    if 'id' in control_data:
                        applicable_controls.add(control_data['id'])

        final_zielobjekt_controls_map[uuid] = sorted(list(applicable_controls))

    # Add special categories (Methodik, prozesse) that are not linked to Zielobjekte CSV
    for key, controls in target_controls_map.items():
        if key == "Methodik" or key.endswith("prozesse"):
            isms_ids = {control['id'] for control in controls.values() if 'id' in control}
            final_zielobjekt_controls_map[key] = sorted(list(isms_ids))

    # C.6: Store the final map
    output_data = {"zielobjekt_controls_map": final_zielobjekt_controls_map}
    logger.info(f"Saving the final Zielobjekt-controls map to {ZIELOBJEKT_CONTROLS_JSON_PATH}...")
    save_json_file(output_data, ZIELOBJEKT_CONTROLS_JSON_PATH)

    logger.info(f"Stage_gpp finished. Processed {len(final_zielobjekt_controls_map)} Zielobjekte.")
