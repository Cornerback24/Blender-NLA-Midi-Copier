from . import midi_data
from . import MidiPropertiesModule
from . import PropertyUtils
from . import BlenderVersionUtil
from .i18n import i18n

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, PointerProperty, CollectionProperty, \
    FloatProperty, StringProperty
from bpy.types import PropertyGroup
from .midi_data import MidiDataType
from .MidiPropertiesModule import MidiPropertyBase, TempoPropertyBase, NoteActionPropertyBase, NoteFilterPropertyBase, \
    NoteFilterGroupPropertyBase


class GraphEditorNoteFilterProperty(PropertyGroup, NoteFilterPropertyBase):
    data_type = MidiDataType.GRAPH_EDITOR


class GraphEditorNoteFilterGroup(PropertyGroup, NoteFilterGroupPropertyBase):
    note_filters: CollectionProperty(type=GraphEditorNoteFilterProperty, name="Note Filters")


def get_all_notes(keyframe_generation_property, context):
    return midi_data.get_midi_data(MidiDataType.GRAPH_EDITOR, context).get_all_notes_list(context)


def get_continuous_controllers(keyframe_generation_property, context):
    return midi_data.get_midi_data(MidiDataType.GRAPH_EDITOR, context).get_cc_data_list(context)


UNIT_TYPES = \
    {
        "NONE": (i18n.get_key(i18n.NONE), i18n.get_key(i18n.NONE), 0, "min_value", "max_value"),
        "ACCELERATION": (i18n.get_key(i18n.ACCELERATION),
                         i18n.get_key(i18n.ACCELERATION), 1, "min_value_acceleration", "max_value_acceleration"),
        "ANGLE": (i18n.get_key(i18n.ANGLE), i18n.get_key(i18n.ANGLE), 2, "min_value_angle", "max_value_angle"),
        "AREA": (i18n.get_key(i18n.AREA), i18n.get_key(i18n.AREA), 3, "min_value_area", "max_value_area"),
        "LENGTH": (i18n.get_key(i18n.DISTANCE_LENGTH), i18n.get_key(i18n.DISTANCE_LENGTH), 4, "min_value_length",
                   "max_value_length"),
        "MASS": (i18n.get_key(i18n.MASS), i18n.get_key(i18n.MASS), 5, "min_value_mass", "max_value_mass"),
        "POWER": (i18n.get_key(i18n.POWER), i18n.get_key(i18n.POWER), 6, "min_value_power", "max_value_power"),
        "TEMPERATURE": (i18n.get_key(i18n.TEMPERATURE),
                        i18n.get_key(i18n.TEMPERATURE), 7, "min_value_temperature", "max_value_temperature"),
        "VELOCITY": ("Velocity", i18n.get_key(i18n.VELOCITY), 8, "min_value_velocity", "max_value_velocity"),
        "VOLUME": ("Volume", i18n.get_key(i18n.VOLUME), 9, "min_value_volume", "max_value_volume")
    }

unit_type_enums = [(key, value[0], value[1], value[2]) for key, value in UNIT_TYPES.items()]

# RNA FloatProperty.unit -> Unit Type. ROTATION is displayed as an angle.
_UNIT_BY_RNA_UNIT = {
    "LENGTH": "LENGTH",
    "AREA": "AREA",
    "VOLUME": "VOLUME",
    "ROTATION": "ANGLE",
    "VELOCITY": "VELOCITY",
    "ACCELERATION": "ACCELERATION",
    "MASS": "MASS",
    "POWER": "POWER",
    "TEMPERATURE": "TEMPERATURE",
}

# Used when unit is NONE, and for custom-property UI subtypes.
_UNIT_BY_SUBTYPE = {
    "ANGLE": "ANGLE",
    "EULER": "ANGLE",
    "DISTANCE": "LENGTH",
    "TRANSLATION": "LENGTH",
    "POWER": "POWER",
    "TEMPERATURE": "TEMPERATURE",
    "VELOCITY": "VELOCITY",
    "ACCELERATION": "ACCELERATION",
    "MASS": "MASS",
}

# Last data-path component when the animated datablock cannot be resolved.
_PATH_TAIL_UNITS = {
    "location": "LENGTH",
    "delta_location": "LENGTH",
    "dimensions": "LENGTH",
    "rotation_euler": "ANGLE",
    "delta_rotation_euler": "ANGLE",
    "scale": "NONE",
    "delta_scale": "NONE",
    "rotation_quaternion": "NONE",
}


def _unescape_rna_string(body, quote):
    result = []
    index = 0
    while index < len(body):
        if body[index] == "\\" and index + 1 < len(body):
            escaped = body[index + 1]
            if escaped == "\\" or escaped == quote:
                result.append(escaped)
                index += 2
                continue
        result.append(body[index])
        index += 1
    return "".join(result)


def _custom_property_key(token):
    """Return the key from a data-path component such as '[\"Name\"]', or None."""
    if len(token) < 4 or not token.startswith("[") or not token.endswith("]"):
        return None
    inner = token[1:-1].strip()
    if len(inner) < 2 or inner[0] not in "\"'" or inner[-1] != inner[0]:
        return None
    return _unescape_rna_string(inner[1:-1], inner[0])


def _split_data_path(data_path):
    """Split an RNA path into (parent_path, last_component).

    Dots inside brackets or quotes stay with the parent. The last component is a
    property name or a custom-property token such as '["Name"]'. A custom property
    is a bracket that does not follow an identifier, as in 'pose.bones["Bone"]["Prop"]'.
    """
    if not data_path:
        return "", ""
    depth = 0
    in_string = False
    string_quote = ""
    split_at = -1
    custom_at = -1
    index = 0
    while index < len(data_path):
        char = data_path[index]
        if in_string:
            if char == "\\" and index + 1 < len(data_path):
                index += 2
                continue
            if char == string_quote:
                in_string = False
            index += 1
            continue
        if char in "\"'":
            in_string = True
            string_quote = char
            index += 1
            continue
        if char == "[":
            if depth == 0:
                previous = index - 1
                previous_is_identifier = previous >= 0 and (data_path[previous].isalnum() or data_path[previous] == "_")
                # bones["Bone"] is a collection lookup. ["Prop"] is a custom property.
                custom_at = -1 if previous_is_identifier else index
            depth += 1
        elif char == "]" and depth > 0:
            depth -= 1
        elif char == "." and depth == 0:
            split_at = index
            custom_at = -1
        index += 1
    if custom_at >= 0 and depth == 0:
        return data_path[:custom_at], data_path[custom_at:]
    if split_at < 0:
        return "", data_path
    return data_path[:split_at], data_path[split_at + 1:]


def _unit_type_from_rna(prop, array_index):
    """Map an RNA property to a UNIT_TYPES key. The property is known to exist."""
    subtype = getattr(prop, "subtype", "NONE")
    if subtype == "QUATERNION":
        return "NONE"
    # (W, X, Y, Z): W is the angle.
    if subtype == "AXISANGLE":
        return "ANGLE" if array_index == 0 else "NONE"
    unit = getattr(prop, "unit", "NONE")
    mapped = _UNIT_BY_RNA_UNIT.get(unit)
    if mapped is not None:
        return mapped
    return _UNIT_BY_SUBTYPE.get(subtype, "NONE")


def _unit_type_from_custom_property(owner, key):
    if owner is None or not hasattr(owner, "keys") or key not in owner.keys():
        return None
    try:
        ui_data = owner.id_properties_ui(key).as_dict()
    except (TypeError, KeyError, AttributeError, ReferenceError):
        return "NONE"
    return _UNIT_BY_SUBTYPE.get(ui_data.get("subtype", "NONE"), "NONE")


def _unit_type_from_id(id_data, data_path, array_index):
    """Return a UNIT_TYPES key, or None when data_path does not resolve on id_data."""
    if id_data is None or not data_path:
        return None
    parent_path, token = _split_data_path(data_path)
    try:
        if token.startswith("["):
            key = _custom_property_key(token)
            if key is None:
                return None
            owner = id_data if not parent_path else id_data.path_resolve(parent_path)
            return _unit_type_from_custom_property(owner, key)
        if not token:
            return None
        owner = id_data if not parent_path else id_data.path_resolve(parent_path)
        if owner is None or not hasattr(owner, "bl_rna"):
            return None
        prop = owner.bl_rna.properties.get(token)
        if prop is None:
            return None
        return _unit_type_from_rna(prop, array_index)
    except (ValueError, TypeError, AttributeError, KeyError, IndexError, ReferenceError):
        return None


def _unit_type_from_path_tail(fcurve):
    """Fallback for common transforms when no animated datablock can be resolved."""
    _, token = _split_data_path(getattr(fcurve, "data_path", "") or "")
    if token == "rotation_axis_angle":
        return "ANGLE" if fcurve.array_index == 0 else "NONE"
    return _PATH_TAIL_UNITS.get(token)


def _action_users(action, cache):
    session_uid = action.session_uid
    cached = cache.get(session_uid)
    if cached is not None:
        return cached
    users = []
    user_map = None
    try:
        user_map = bpy.data.user_map(subset=[action])
    except (TypeError, RuntimeError, ReferenceError, AttributeError):
        user_map = None
    if user_map:
        mapped = user_map.get(action)
        # Dict lookup can miss the same Action, so match the key by session_uid.
        if mapped is None:
            for owner, owner_users in user_map.items():
                if getattr(owner, "session_uid", None) == session_uid:
                    mapped = owner_users
                    break
        if mapped:
            users = list(mapped)
    cache[session_uid] = users
    return users


def _index_channelbag(channelbag, slot_map):
    slot = getattr(channelbag, "slot", None)
    curves = getattr(channelbag, "fcurves", None)
    if slot is None or curves is None:
        return
    # An F-Curve is not an ID. This map does not outlive the call, so the curve is a safe key.
    for curve in curves:
        slot_map[curve] = slot


def _index_strip_fcurves(strip, action, slot_map):
    channelbags = getattr(strip, "channelbags", None)
    if channelbags is not None:
        for channelbag in channelbags:
            _index_channelbag(channelbag, slot_map)
        return
    # Older slotted-action builds expose channelbag(slot) without the collection.
    channelbag_fn = getattr(strip, "channelbag", None)
    if channelbag_fn is None:
        return
    for slot in getattr(action, "slots", ()):
        try:
            channelbag = channelbag_fn(slot)
        except (TypeError, RuntimeError, ValueError, ReferenceError):
            channelbag = None
        if channelbag is not None:
            _index_channelbag(channelbag, slot_map)


def _slot_for_fcurve(action, fcurve, cache):
    action_uid = action.session_uid
    slot_map = cache.get(action_uid)
    if slot_map is None:
        slot_map = {}
        for layer in getattr(action, "layers", ()):
            for strip in getattr(layer, "strips", ()):
                try:
                    _index_strip_fcurves(strip, action, slot_map)
                except (TypeError, RuntimeError, ValueError, ReferenceError, AttributeError):
                    continue
        cache[action_uid] = slot_map
    return slot_map.get(fcurve)


def _animated_ids_for_fcurve(fcurve, action_users_cache, fcurve_slot_cache):
    id_data = getattr(fcurve, "id_data", None)
    if id_data is None:
        return []
    # Drivers are stored on the animated datablock. Action F-Curves store the Action.
    if not isinstance(id_data, bpy.types.Action):
        return [id_data]
    if not BlenderVersionUtil.has_slotted_actions():
        return [user for user in _action_users(id_data, action_users_cache)
                if _uses_action(user, id_data, None)]
    slot = _slot_for_fcurve(id_data, fcurve, fcurve_slot_cache)
    if slot is None:
        return []
    return [user for user in _action_users(id_data, action_users_cache)
            if _uses_action(user, id_data, slot)]


def _uses_action(id_data, action, slot):
    animation_data = getattr(id_data, "animation_data", None)
    if animation_data is None or animation_data.action != action:
        return False
    if slot is not None and getattr(animation_data, "action_slot", None) != slot:
        return False
    return True


def _unit_type_for_fcurve(fcurve, action_users_cache, fcurve_slot_cache):
    """Return a UNIT_TYPES key, or None when this curve's unit cannot be resolved.

    "NONE" means the property was resolved and has no supported unit.
    """
    for id_data in _animated_ids_for_fcurve(fcurve, action_users_cache, fcurve_slot_cache):
        unit_type = _unit_type_from_id(id_data, fcurve.data_path, fcurve.array_index)
        if unit_type is not None:
            return unit_type
    return _unit_type_from_path_tail(fcurve)


def _consensus_unit_type(fcurves):
    """Shared unit of the resolved curves, "NONE" when they disagree, or None if none resolve."""
    action_users_cache = {}
    fcurve_slot_cache = {}
    units = []
    for fcurve in fcurves:
        unit_type = _unit_type_for_fcurve(fcurve, action_users_cache, fcurve_slot_cache)
        if unit_type is not None:
            units.append(unit_type)
    if not units:
        return None
    first = units[0]
    if all(unit_type == first for unit_type in units):
        return first
    return "NONE"


def _fcurve_selection_key(fcurves):
    """Fingerprint of the selected curves so a unit sync runs only when the selection changes.

    F-Curves are not ID datablocks: they have no session_uid, and data_path plus
    array_index is shared by curves in different slots of one action. The memory
    address is the identity that tells those curves apart without walking every
    channelbag on each panel redraw. It is stored only as a change detector. The
    curve is never looked up from it. Undo reallocates the curve, so the next
    redraw treats the selection as new and detects the unit again.
    """
    parts = [f"{fcurve.as_pointer()}:{fcurve.array_index}:{fcurve.data_path}" for fcurve in fcurves]
    parts.sort()
    return "\n".join(parts)


# (scene session_uid, selection key, detected unit or None) waiting to be written outside of draw.
_pending_unit_type_sync = None
_unit_type_sync_retries = 0
_UNIT_TYPE_SYNC_RETRY_SECONDS = 0.01


def _apply_unit_type_sync(keyframe_generator, selection_key, detected):
    if selection_key == keyframe_generator.unit_type_synced_selection:
        return
    # Record the selection before writing unit_type so a redraw does not sync again.
    keyframe_generator.unit_type_synced_selection = selection_key
    if detected is not None and keyframe_generator.unit_type != detected:
        keyframe_generator.unit_type = detected


def sync_unit_type_from_fcurves(keyframe_generator, fcurves):
    """Set unit_type from the selected F-Curves when that selection changes.

    An empty selection leaves the current unit type alone. A manual change sticks
    until a different set of F-Curves is selected. The caller must be allowed to
    write ID properties (an operator, not a panel draw).
    """
    if not fcurves:
        return
    selection_key = _fcurve_selection_key(fcurves)
    if selection_key == keyframe_generator.unit_type_synced_selection:
        return
    _apply_unit_type_sync(keyframe_generator, selection_key, _consensus_unit_type(fcurves))


def _graph_editor_keyframe_generator(scene):
    try:
        generators = (scene.nla_midi_copier_main_property_group.graph_editor_midi_data_property
                      .note_action_property.keyframe_generators)
    except AttributeError:
        return None
    if len(generators) == 0:
        return None
    return generators[0]


def _scene_from_session_uid(session_uid):
    """The timer must not keep a Scene. session_uid is the id for this Blender session."""
    for scene in bpy.data.scenes:
        if scene.session_uid == session_uid:
            return scene
    return None


def _tag_graph_editor_redraw():
    window_manager = getattr(bpy.context, "window_manager", None)
    if window_manager is None:
        return
    for window in window_manager.windows:
        screen = window.screen
        if screen is None:
            continue
        for area in screen.areas:
            if area.type == 'GRAPH_EDITOR':
                area.tag_redraw()


def schedule_unit_type_sync(scene, fcurves):
    """Queue a unit-type update from panel draw. This only reads ID properties."""
    global _pending_unit_type_sync, _unit_type_sync_retries
    if not fcurves or scene is None:
        return
    keyframe_generator = _graph_editor_keyframe_generator(scene)
    if keyframe_generator is None:
        return
    # create a key unique to the currently selected set of F-Curves
    selection_key = _fcurve_selection_key(fcurves)
    if selection_key == keyframe_generator.unit_type_synced_selection:
        return
    _pending_unit_type_sync = (scene.session_uid, selection_key, _consensus_unit_type(fcurves))
    _unit_type_sync_retries = 0
    if not bpy.app.timers.is_registered(apply_scheduled_unit_type_sync):
        bpy.app.timers.register(apply_scheduled_unit_type_sync, first_interval=0)


def _defer_unit_type_sync():
    """Run again soon. A newer selection replaces this pending value instead of queueing another timer."""
    if _pending_unit_type_sync is None:
        return None
    return _UNIT_TYPE_SYNC_RETRY_SECONDS


def apply_scheduled_unit_type_sync():
    """Write the unit type queued by schedule_unit_type_sync. Runs outside panel draw."""
    global _pending_unit_type_sync, _unit_type_sync_retries
    pending = _pending_unit_type_sync
    if pending is None:
        return None
    scene_session_uid, selection_key, detected = pending
    scene = _scene_from_session_uid(scene_session_uid)
    keyframe_generator = None if scene is None else _graph_editor_keyframe_generator(scene)
    if keyframe_generator is None:
        if _pending_unit_type_sync == pending:
            _pending_unit_type_sync = None
            return None
        return _defer_unit_type_sync()
    try:
        _apply_unit_type_sync(keyframe_generator, selection_key, detected)
    except AttributeError as error:
        # check if this is a context where writing properties is not allowed
        if "not allowed" not in str(error):
            raise
        if _pending_unit_type_sync != pending:
            _unit_type_sync_retries = 0
            return _defer_unit_type_sync()
        if _unit_type_sync_retries < 1:
            _unit_type_sync_retries += 1
            return _UNIT_TYPE_SYNC_RETRY_SECONDS
        _pending_unit_type_sync = None
        return None
    if _pending_unit_type_sync != pending:
        # A newer selection was queued while this write ran.
        return _defer_unit_type_sync()
    _pending_unit_type_sync = None
    # ensure the graph editor redraws to show the new unit type
    _tag_graph_editor_redraw()
    return None


def unregister_unit_type_sync_timer():
    global _pending_unit_type_sync, _unit_type_sync_retries
    if bpy.app.timers.is_registered(apply_scheduled_unit_type_sync):
        bpy.app.timers.unregister(apply_scheduled_unit_type_sync)
    _pending_unit_type_sync = None
    _unit_type_sync_retries = 0


def min_float_property(subtype='NONE', unit='NONE'):
    return FloatProperty(name=i18n.get_key(i18n.MIN),
                         description=i18n.get_key(i18n.MINIMUM_KEYFRAME_VALUE_TO_GENERATE),
                         default=0, subtype=subtype, unit=unit)


def max_float_property(subtype='NONE', unit='NONE'):
    return FloatProperty(name=i18n.get_key(i18n.MAX),
                         description=i18n.get_key(i18n.MAXIMUM_KEYFRAME_VALUE_TO_GENERATE),
                         default=1, subtype=subtype, unit=unit)


NOTE_PROPERTIES = [("Pitch", i18n.get_key(i18n.PITCH), i18n.get_key(i18n.PITCH), 0),
                   ("Length", i18n.get_key(i18n.LENGTH_FRAMES), i18n.get_key(i18n.NOTE_LENGTH_IN_FRAMES), 1),
                   ("Velocity", i18n.get_key(i18n.VELOCITY), i18n.get_key(i18n.VELOCITY), 2)]

PROPERTY_TYPES = [("note", i18n.get_key(i18n.NOTE_PROPERTY), i18n.get_key(i18n.NOTE_PROPERTY), 0),
                  ("cc_data", i18n.get_key(i18n.CC_DATA), i18n.get_key(i18n.CC_DATA), 1)]

OVERLAP_OPTIONS = [("REPLACE", i18n.get_key(i18n.REPLACE), i18n.get_key(i18n.REPLACE_KEYFRAME_DESCRIPTION), 0),
                   ("SKIP", i18n.get_key(i18n.SKIP), i18n.get_key(i18n.SKIP_KEYFRAME_DESCRIPTION), 1),
                   ("PREVIOUS_FRAME", i18n.get_key(i18n.PREVIOUS_FRAME),
                    i18n.get_key(i18n.PREVIOUS_FRAME_DESCRIPTION), 2),
                   ("NEXT_FRAME", i18n.get_key(i18n.NEXT_FRAME), i18n.get_key(i18n.NEXT_FRAME_DESCRIPTION), 3)]

ON_NOTE_OVERLAP = [("include", i18n.get_key(i18n.INCLUDE),
                    i18n.get_key(i18n.NOTE_OVERLAP_INCLUDE_KEYFRAME_DESCRIPTION), 0),
                   ("skip", i18n.get_key(i18n.SKIP), i18n.get_key(i18n.NOTE_OVERLAP_SKIP_KEYFRAME_DESCRIPTION), 1)]

TRANSITION_PLACEMENT = [
    ("start", i18n.get_key(i18n.START), i18n.get_key(i18n.GRAPH_EDITOR_TRANSITION_START_DESCRIPTION), 0),
    ("end", i18n.get_key(i18n.END), i18n.get_key(i18n.GRAPH_EDITOR_TRANSITION_END_DESCRIPTION), 1)]


class GraphEditorKeyframeGenerationProperty(PropertyGroup):
    property_type: EnumProperty(items=PROPERTY_TYPES, name=i18n.get_key(i18n.PROPERTY_TYPE), default="note")
    note_property: EnumProperty(items=NOTE_PROPERTIES, name=i18n.get_key(i18n.NOTE_PROPERTY), default="Pitch")
    cc_type: EnumProperty(items=get_continuous_controllers, name=i18n.get_key(i18n.CC_TYPE))
    non_negative_min: FloatProperty(name=i18n.get_key(i18n.MAP_TO_MIN),
                                    description=i18n.get_key(i18n.MAP_TO_MIN_KEYFRAME_DESCRIPTION), min=0.0)
    non_negative_max: FloatProperty(name=i18n.get_key(i18n.MAP_TO_MAX),
                                    description=i18n.get_key(i18n.MAP_TO_MAX_KEYFRAME_DESCRIPTION), min=0.0,
                                    default=1.0)
    int_0_to_127_min: IntProperty(name=i18n.get_key(i18n.MAP_TO_MIN),
                                  description=i18n.get_key(i18n.MAP_TO_MIN_KEYFRAME_DESCRIPTION),
                                  min=0, max=127)
    int_0_to_127_max: IntProperty(name=i18n.get_key(i18n.MAP_TO_MAX),
                                  description=i18n.get_key(i18n.MAP_TO_MAX_KEYFRAME_DESCRIPTION), min=0, max=127,
                                  default=127)
    pitch_min: PropertyUtils.note_property(i18n.get_key(i18n.MIN_NOTE), i18n.get_key(i18n.LOWEST_NOTE), get_all_notes,
                                           "pitch_min", "pitch_min_search_string")
    pitch_min_search_string: PropertyUtils.note_search_property("pitch_min", "pitch_min_search_string", get_all_notes)
    pitch_max: PropertyUtils.note_property(i18n.get_key(i18n.MAX_NOTE), i18n.get_key(i18n.HIGHEST_NOTE), get_all_notes,
                                           "pitch_max", "pitch_max_search_string", 127)
    pitch_max_search_string: PropertyUtils.note_search_property("pitch_max", "pitch_max_search_string", get_all_notes)
    min_value: min_float_property()
    max_value: max_float_property()
    min_value_acceleration: min_float_property(unit='ACCELERATION')
    max_value_acceleration: max_float_property(unit='ACCELERATION')
    min_value_angle: min_float_property(subtype='ANGLE')
    max_value_angle: max_float_property(subtype='ANGLE')
    min_value_area: min_float_property(unit='AREA')
    max_value_area: max_float_property(unit='AREA')
    min_value_length: min_float_property(unit='LENGTH')
    max_value_length: max_float_property(unit='LENGTH')
    min_value_mass: min_float_property(unit='MASS')
    max_value_mass: max_float_property(unit='MASS')
    min_value_power: min_float_property(unit='POWER')
    max_value_power: max_float_property(unit='POWER')
    min_value_temperature: min_float_property(subtype='TEMPERATURE')
    max_value_temperature: max_float_property(subtype='TEMPERATURE')
    min_value_velocity: min_float_property(unit='VELOCITY')
    max_value_velocity: max_float_property(unit='VELOCITY')
    min_value_volume: min_float_property(unit='VOLUME')
    max_value_volume: max_float_property(unit='VOLUME')
    unit_type: EnumProperty(items=unit_type_enums, name=i18n.get_key(i18n.UNIT_TYPE), default="NONE")
    # Fingerprint of the F-Curve selection last synced. See _fcurve_selection_key.
    unit_type_synced_selection: StringProperty(options={'HIDDEN'}, default="")
    on_keyframe_overlap: EnumProperty(items=OVERLAP_OPTIONS, name=i18n.get_key(i18n.KEYFRAME_OVERLAP),
                                      description=i18n.get_key(i18n.KEYFRAME_OVERLAP_HANDLING_MODE))
    # keyframe placement properties
    keyframe_placement_note_start: BoolProperty(name=i18n.get_key(i18n.NOTE_START),
                                                description=i18n.get_key(i18n.NOTE_START),
                                                default=True)
    keyframe_placement_note_end: BoolProperty(name=i18n.get_key(i18n.NOTE_END),
                                              description=i18n.get_key(i18n.NOTE_END),
                                              default=False)
    keyframe_placement_cc_data_change: BoolProperty(name=i18n.get_key(i18n.ON_CC_CHANGE),
                                                    description=i18n.get_key(i18n.ON_CC_CHANGE),
                                                    default=False)

    on_note_overlap: EnumProperty(name=i18n.get_key(i18n.NOTE_OVERLAP), items=ON_NOTE_OVERLAP)
    limit_transition_length: BoolProperty(
        name=i18n.get_key(i18n.LIMIT_TRANSITION_LENGTH), default=False,
        description=i18n.get_key(i18n.GRAPH_EDITOR_LIMIT_TRANSITION_DESCRIPTION))
    transition_limit_frames: IntProperty(name=i18n.get_key(i18n.TRANSITION_LENGTH_FRAMES),
                                         description=i18n.get_key(i18n.GRAPH_EDITOR_TRANSITION_LENGTH_DESCRIPTION),
                                         default=10,
                                         min=1)
    transition_offset_frames: IntProperty(name=i18n.get_key(i18n.get_key(i18n.TRANSITION_OFFSET_FRAMES)),
                                          description=i18n.get_key(i18n.TRANSITION_OFFSET_FRAMES_DESCRIPTION),
                                          default=0,
                                          min=0)
    transition_placement: EnumProperty(items=TRANSITION_PLACEMENT, name=i18n.get_key(i18n.PLACEMENT),
                                       description=i18n.get_key(i18n.TRANSITION_PLACEMENT))
    scale_filter_type: EnumProperty(items=MidiPropertiesModule.scale_filter_options,
                                    name=i18n.get_key(i18n.FILTER_BY_SCALE),
                                    description=i18n.get_key(i18n.FILTER_BY_SCALE))
    scale_filter_scale: EnumProperty(items=MidiPropertiesModule.get_scale_options, name=i18n.get_key(i18n.SCALE),
                                     description=i18n.get_key(i18n.MAJOR_SCALE))
    only_notes_in_selected_track: BoolProperty(name=i18n.get_key(i18n.ONLY_NOTES_IN_SELECTED_TRACK),
                                               description=i18n.get_key(
                                                   i18n.ONLY_KEYFRAME_NOTES_IN_SELECTED_TRACK_DESCRIPTION),
                                               default=False)
    data_type = MidiDataType.GRAPH_EDITOR


class GraphEditorNoteActionProperty(PropertyGroup, NoteActionPropertyBase):
    data_type = MidiDataType.GRAPH_EDITOR
    note_filter_groups: CollectionProperty(type=GraphEditorNoteFilterGroup,
                                           name=i18n.get_key(i18n.ONLY_KEYFRAME_NOTES_IN_SELECTED_TRACK_DESCRIPTION))
    keyframe_generators: CollectionProperty(type=GraphEditorKeyframeGenerationProperty)
    delete_existing_keyframes: BoolProperty(name=i18n.get_key(i18n.DELETE_EXISTING_KEYFRAMES),
                                            description=i18n.get_key(i18n.DELETE_EXISTING_KEYFRAMES))


class GraphEditorTempoPropertyGroup(PropertyGroup, TempoPropertyBase):
    data_type = MidiDataType.GRAPH_EDITOR


class GraphEditorMidiPropertyGroup(MidiPropertyBase, PropertyGroup):
    data_type = MidiDataType.GRAPH_EDITOR
    note_action_property: PointerProperty(type=GraphEditorNoteActionProperty)
    tempo_settings: PointerProperty(type=GraphEditorTempoPropertyGroup)
