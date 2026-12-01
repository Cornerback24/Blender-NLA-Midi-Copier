from typing import Optional

from .midi_analysis.MidiData import MidiData
from .midi_analysis.MidiEvents import ControllerEvent
from .midi_analysis.Util import Util

from .i18n import i18n
from . import PitchUtils
from . import PropertyUtils
from . import CollectionUtils

import bpy

from . import BlenderVersionUtil
from .CCDataModule import CCData

# Maps NoteActionProperty.id_type to the data for that ID type.
#
# Key: the enum identifier stored on note_action_property.id_type. The dropdown
# value displayed in the UI is the same string, because id_type items are built as
# (key, key, key, icon, number).
#
# Value:
#   [0] attribute for the NoteActionProperty for this type.
#       Used with getattr/setattr. 
#       For example "light_probe" means the property is accessed at
#       note_action_property.light_probe.
#   [1] Stored type token.
#       Used by helper methods to determine object type and action slot target id type.
#   [2] icon to use
#   [3] enum number stored in the blend file. Do not renumber existing entries.
ID_PROPERTIES_DICTIONARY = {"Armature": ("armature", "ARMATURE", "ARMATURE_DATA", 0),
                            "Brush": ("brush", "BRUSH", "BRUSH_DATA", 18),
                            # "Action": ("action", "ACTION),
                            "Camera": ("camera", "CAMERA", "CAMERA_DATA", 1),
                            # "Cache File": ("cachefile", "CACHEFILE"),
                            "Collection": ("collection", "COLLECTION", "OUTLINER_COLLECTION", 19),
                            "Curve": ("curve", "CURVE", "CURVE_DATA", 2),
                            # "Font": ("font", "FONT"),
                            "Grease Pencil": ("greasepencil", "GREASEPENCIL", "GREASEPENCIL", 3),
                            "Image": ("image", "IMAGE", "IMAGE_DATA", 20),
                            "Key": ("key", "KEY", "SHAPEKEY_DATA", 4),
                            "Lattice": ("lattice", "LATTICE", "LATTICE_DATA", 5),
                            # "Library": ("library", "LIBRARY"),
                            "Light": ("light", "LIGHT", "LIGHT", 6),
                            "Light Probe": ("light_probe", "LIGHT_PROBE", "LIGHTPROBE_CUBEMAP", 7),
                            # "Linestyle": ("linestyle", "LINESTYLE"),
                            "Mask": ("mask", "MASK", "MOD_MASK", 8),
                            "Material": ("material", "MATERIAL", "MATERIAL", 9),
                            "Metaball": ("meta", "META", "META_DATA", 10),
                            "Mesh": ("mesh", "MESH", "MESH_DATA", 11),
                            "Movie Clip": ("movieclip", "MOVIECLIP", "TRACKER", 12),
                            "Node Tree": ("nodetree", "NODETREE", "NODETREE", 26),
                            "Object": ("object", "OBJECT", "OBJECT_DATA", 13),
                            "Paintcurve": ("paintcurve", "PAINTCURVE", "CURVE_BEZCURVE", 21),
                            "Palette": ("palette", "PALETTE", "RESTRICT_COLOR_ON", 22),
                            "Particle": ("particle_settings", "PARTICLE", "PARTICLES", 27),
                            "Scene": ("scene", "SCENE", "SCENE_DATA", 14),
                            "Sound": ("sound", "SOUND", "SOUND", 23),
                            "Speaker": ("speaker", "SPEAKER", "SPEAKER", 15),
                            "Text": ("text", "TEXT", "TEXT", 24),
                            "Texture": ("texture", "TEXTURE", "TEXTURE", 16),
                            "Volume": ("volume", "VOLUME", "VOLUME_DATA", 17),
                            # "Window Manager": ("windowmanager", "WINDOWMANAGER"),
                            # "Workspace": ("workspace", "WORKSPACE"),
                            "World": ("world", "WORLD", "WORLD_DATA", 25)}

OBJECT_ID_TYPES = {
    "ARMATURE",
    "CAMERA",
    "CURVE",
    "FONT",
    "GREASEPENCIL",
    "LATTICE",
    "LIGHT",
    "LIGHT_PROBE",
    "MESH",
    "META",
    "OBJECT",
    "SPEAKER",
    "VOLUME"
}

def note_action_property_field_name(midi_data_id_type: str) -> str:
    return ID_PROPERTIES_DICTIONARY[midi_data_id_type][0]

def __stored_id_type_token(midi_data_id_type: str) -> str:
    """The object type token used to loook up object type and action slot target id type.
    Callers should not call this method directly. Use object_type_string()
    or action_id_type() instead.
    """
    return ID_PROPERTIES_DICTIONARY[midi_data_id_type][1]

def object_type_string(midi_data_id_type: str) -> str:
    """Object.type for an object-data id type.

    Matches stored_id_type_token() except Grease Pencil, whose object type is
    GPENCIL before 4.3 and GREASEPENCIL after. Action checks use action_id_type()
    (Action.id_root or ActionSlot.target_id_type), not this value.
    """
    if midi_data_id_type == "Grease Pencil":
        return BlenderVersionUtil.grease_pencil_object_type_string()
    return __stored_id_type_token(midi_data_id_type)

def id_type_icon(midi_data_id_type: str) -> str:
    return ID_PROPERTIES_DICTIONARY[midi_data_id_type][2]

def id_type_enum_number(midi_data_id_type: str) -> int:
    return ID_PROPERTIES_DICTIONARY[midi_data_id_type][3]

def id_type_is_object(midi_data_id_type: str):
    """
    :param midi_data_id_type: the id_type (as defined in NoteActionProperty)
    :return: True if the type corresponds to a Blender Object or a Blender Object.data type

    Matches the dictionary token in OBJECT_ID_TYPES, not Object.type.
    """
    return __stored_id_type_token(midi_data_id_type) in OBJECT_ID_TYPES


def action_id_type(midi_data_id_type: str) -> str:
    """Identifier compared with Action.id_root and ActionSlot.target_id_type.

    Grease Pencil actions use grease_pencil_action_id_type(). Grease Pencil
    objects use grease_pencil_object_type_string().
    """
    if midi_data_id_type == "Grease Pencil":
        return BlenderVersionUtil.grease_pencil_action_id_type()
    return __stored_id_type_token(midi_data_id_type)


def can_resolve_data_from_selected_objects(midi_data_id_type: str):
    """
    :param midi_data_id_type: the id_type (as defined in NoteActionProperty)
    :return: True if the type corresponds to a data type that can be resolved for each object
     given the scene's selected objects.(For example, True for mesh since an object's mesh can be found using
     object.data.)
    """
    return id_type_is_object(midi_data_id_type) or midi_data_id_type == "Material" or midi_data_id_type == "Key"


def path_is_relative(path: str):
    return path.startswith("//")


# "None" is deprecated, replaced with Skip overlap option
BLEND_MODES = [("REPLACE", i18n.get_key(i18n.REPLACE), i18n.get_key(i18n.REPLACE), 1),
               ("COMBINE", i18n.get_key(i18n.COMBINE), i18n.get_key(i18n.COMBINE), 2),
               ("ADD", i18n.get_key(i18n.ADD), i18n.get_key(i18n.ADD), 3),
               ("SUBTRACT", i18n.get_key(i18n.SUBTRACT), i18n.get_key(i18n.SUBTRACT), 4),
               ("MULTIPLY", i18n.get_key(i18n.MULTIPLY), i18n.get_key(i18n.MULTIPLY), 5)]


class MidiDataUtil:
    @staticmethod
    def get_unique_name(name, name_list):
        """
        :param name: name to make unique
        :param name_list: list of names to deconfict with
        :return: the first value of name, name2, name3 that is not in the list
        """
        # null characters in strings can prevent the enum property from working
        name = name.strip('\x00')
        if len(name) == 0:
            name = "Track"
        if name not in name_list:
            return name
        else:
            number = 2
            unique_name = name + " (" + str(number) + ")"
            while unique_name in name_list:
                number += 1
                unique_name = name + " (" + str(number) + ")"
            return unique_name

    @staticmethod
    def get_notes(track_id: str, loaded_midi_data):
        """
        :param track_id: name of the track to get the notes from
        :param loaded_midi_data: LoadedMidiData instance
        :return: list of all of the notes from the loaded midi file matching the track, sorted by time
        """

        track = loaded_midi_data.tracks_dict[track_id]

        notes = [x for x in track.notes]

        notes.sort()
        return notes

    @staticmethod
    def get_cc_data(track_id: str, loaded_midi_data, context, frame_offset: int):
        track = loaded_midi_data.tracks_dict[track_id]
        return CCData(track, context.scene.render.fps, frame_offset)


class LoadedMidiData:
    def __init__(self, get_midi_data_property_from_scene, midi_data_type: int):
        """
        :param get_midi_data_property: function to get this property from the context
        """
        self.midi_data = None  # the MidiData object representing the midi file
        self.midi_data_type = midi_data_type
        # api documentation says that references to the values returned by callbacks need to be kept around to
        # prevent issues
        self.track_list = []  # list of tracks in the midi file
        self.tracks_dict = {}  # map track name to midi track
        self.notes_list = []  # list of notes for the selected midi track
        self.cc_data_list = []  # list of continuous controllers for the selected midi track
        self.all_notes = []  # enum property list of all notes (0 to 127), enum key is note id
        self.all_notes_for_pitch_filter = []  # enum property list of all notes (0 to 127), enum key is note id
        self.instruments_list = []  # list of defined instruments
        self.instrument_notes_list = []  # list of notes for the selected instrument
        self.instrument_notes_list2 = []  # list of notes for the selected instruments, used for copy to instrument
        # action
        self.instrument_note_actions_list = []  # list of actions for the selected note of the selected instrument
        # id zero is for the main action in the midi panel (not on an instrument)
        self.note_action_property_id_counter = 1  # used to create a unique id for each note action property
        self.action_slots_dict = {}  # key is note action unique id integer, value is list of action slot names
        self.all_notes_list = []  # list of all notes (midi pitches 0 to 127)
        self.notes_list_dict = {}  # key is track id String, value is list of note properties (where enum property id
        # is note id)
        # key is track id String, value is list of cc data properties (where enum property id is cc number)
        self.cc_data_list_dict = {}
        self.current_midi_filename = None  # name of the loaded midi file
        self.middle_c_id = None  # note id being used for middle c
        self.display_flats = None  # whether note names are displayed with flats instead of sharps
        # (middle c, display flats) when the tracks were updated last
        self.note_display_on_last_tracks_update = None
        # (middle c, display flats) when the list of all notes was updated last
        self.note_display_on_last_all_notes_update = None
        # True while note-name properties are being created, so their update callback does not rebuild tracks
        self.skip_note_name_update = False
        self.get_midi_data_property_from_scene = get_midi_data_property_from_scene
        self.ms_per_tick = None  # ms per tick, used if not using file tempo
        self.use_file_tempo = True  # whether to use the file tempo or the tempo property

    def get_midi_data_property(self, context=None, scene=None):
        """
        :param context: context for the midi data property lookup
        :param scene: scene for the midi data property lookup, only used if context is None
        :return: midi data property
        """
        return self.get_midi_data_property_from_scene(
            context.scene) if context is not None else self.get_midi_data_property_from_scene(scene)

    def update_midi_file(self, midi_filename: Optional[str], force_update: bool, context=None, scene=None,
                         called_on_script_reload: bool = False):
        """
        Updates the current midi file
        :param force_update: if true will reload the midi file even if it has the same name
        :param midi_filename: path to the midi file
        :param context: the context to get the scene from (used if no scene provided)
        :param scene: the scene
        :param called_on_script_reload: If False, update properties such as the file's tempo information to be
        displayed in the midi settings panel. Updating properties is not allowed in the context if this is called
        because of a script reload.
        """
        if midi_filename is None:
            self.midi_data = None
            return
        elif midi_filename == self.current_midi_filename and not force_update:
            return
        self.current_midi_filename = midi_filename
        absolute_path = bpy.path.abspath(midi_filename) if path_is_relative(midi_filename) else midi_filename
        self.midi_data = MidiData(absolute_path)
        midi_data_property = self.get_midi_data_property(context=context, scene=scene)
        if not called_on_script_reload:
            if self.midi_data.is_ticks_per_beat:
                # need to access properties with dictionary style because they are read-only
                midi_data_property.tempo_settings["file_beats_per_minute"] = \
                    60000 / self.midi_data.ms_per_beat
                midi_data_property.tempo_settings[
                    "file_ticks_per_beat"] = self.midi_data.ticks_per_beat
            else:
                # midi file is in frames per second instead of beats per minute
                # for simplicity, display values in ticks per second using one beat per second
                # (most midi files will be in beats per minute, not frames per second)
                midi_data_property.tempo_settings["file_beats_per_minute"] = 60
                midi_data_property.tempo_settings[
                    "file_ticks_per_beat"] = self.midi_data.ticks_per_second

        # reloading track names involves updating properties which is not allowed in context if called on script reload
        self.__create_track_list(context=context, scene=scene, reload_names_from_file=(not called_on_script_reload))
        if not called_on_script_reload:
            # call update track list function to update selected note
            if not (midi_data_property.selected_midi_track in [x[0] for x in self.track_list]):
                if len(self.track_list) > 0:
                    midi_data_property.selected_midi_track = self.track_list[0][0]
        self.update_tempo(context=context, scene=scene)

    def update_tempo(self, context=None, scene=None):
        tempo_property = self.get_midi_data_property(context=context, scene=scene).tempo_settings
        self.use_file_tempo = tempo_property.use_file_tempo
        ticks_per_beat = tempo_property.file_ticks_per_beat if tempo_property.use_file_ticks_per_beat \
            else tempo_property.ticks_per_beat
        beats_per_minute = tempo_property.beats_per_minute
        if ticks_per_beat > 0 and beats_per_minute > 0:
            self.ms_per_tick = 60000 / (ticks_per_beat * beats_per_minute)

    def __create_track_list(self, context=None, scene=None, reload_names_from_file: bool = False):
        def __displayed_track_name(track_name_overrides, name):
            track_name_override = track_name_overrides[name] if name in track_name_overrides else name
            return track_name_override if len(track_name_override.strip()) > 0 else name

        self.notes_list_dict = {}
        tracks = []
        self.track_list = []
        middle_c_id, use_flats = self.__note_display_settings(context=context, scene=scene)
        self.note_display_on_last_tracks_update = (middle_c_id, use_flats)
        displayed_track_names = self.get_midi_data_property(context=context, scene=scene).midi_track_properties
        existing_track_name_overrides = {x.midi_track_name: x.displayed_track_name for x in
                                         displayed_track_names}
        existing_note_name_overrides = {
            track_property.midi_track_name: {
                item.note_pitch: item.displayed_note_name for item in track_property.note_name_properties
            }
            for track_property in displayed_track_names
        }
        track_note_pitches = {}
        for track in self.midi_data.tracks:
            if len(track.notes) > 0:
                track_name = MidiDataUtil.get_unique_name(track.name, tracks)
                notes_pitches_set = {note.pitch for note in track.notes}
                note_pitches_ordered = sorted(notes_pitches_set)
                track_note_pitches[track_name] = note_pitches_ordered
                cc_numbers = sorted(
                    {event.controller_type for event in track.events if isinstance(event, ControllerEvent)})
                self.cc_data_list_dict[track_name] = [(str(cc_number),
                                                       str(cc_number) + ": " + Util.controller_string(cc_number),
                                                       Util.controller_string(cc_number),
                                                       cc_number) for cc_number in cc_numbers]
                tracks.append(track_name)
                self.tracks_dict[track_name] = track
        tracks.sort()

        if reload_names_from_file:
            # create track name properties to match the midi file, keep any existing that match
            displayed_track_names.clear()
            for track in tracks:
                midi_track_property = displayed_track_names.add()
                midi_track_property.midi_track_name = track
                midi_track_property.midi_data_type = self.midi_data_type
                if track in existing_track_name_overrides:
                    midi_track_property.displayed_track_name = existing_track_name_overrides[track]

        self.track_list = [(x, __displayed_track_name(existing_track_name_overrides, x), x, tracks.index(x)) for x in
                           tracks]
        self.track_list.sort(key=lambda x: x[1].lower())
        # Assigning displayed_track_name above rebuilds this list before the saved note names are copied back.
        # Restore names after that, then build the note dropdowns from the restored properties.
        self.__sync_note_name_properties(displayed_track_names, track_note_pitches, existing_note_name_overrides,
                                         restore_saved_names=reload_names_from_file)
        self.notes_list_dict = {}
        for track_name, note_pitches_ordered in track_note_pitches.items():
            note_name_overrides = self.get_note_name_overrides(track_name, context=context, scene=scene)
            self.notes_list_dict[track_name] = [
                (PitchUtils.note_id_from_pitch(pitch),
                 self.get_displayed_note_label(pitch, middle_c_id, use_flats, note_name_overrides),
                 self.get_displayed_note_description(pitch, middle_c_id, use_flats, note_name_overrides),
                 pitch)
                for pitch in note_pitches_ordered]

    def __sync_note_name_properties(self, displayed_track_names, track_note_pitches, existing_note_name_overrides,
                                    restore_saved_names: bool):
        """
        Ensure each track has an editable name entry for every pitch on that track.
        Saved custom names are applied to new entries. On a file reload they are also copied onto entries that a
        nested track-list rebuild already created.
        """
        previous_skip = self.skip_note_name_update
        self.skip_note_name_update = True
        try:
            for track_property in displayed_track_names:
                pitches = track_note_pitches.get(track_property.midi_track_name, [])
                saved_names = existing_note_name_overrides.get(track_property.midi_track_name, {})
                existing_notes = {item.note_pitch: item for item in track_property.note_name_properties}
                for pitch in pitches:
                    saved_name = saved_names.get(pitch, "")
                    note_property = existing_notes.get(pitch)
                    if note_property is None:
                        note_property = track_property.note_name_properties.add()
                        note_property.note_pitch = pitch
                        note_property.midi_data_type = self.midi_data_type
                        if saved_name:
                            note_property.displayed_note_name = saved_name
                    elif restore_saved_names and note_property.displayed_note_name != saved_name:
                        note_property.displayed_note_name = saved_name
        finally:
            self.skip_note_name_update = previous_skip

    def get_note_name_overrides(self, track_name: str, context=None, scene=None):
        if not track_name:
            return {}
        midi_property = self.get_midi_data_property(context=context, scene=scene)
        for track_property in midi_property.midi_track_properties:
            if track_property.midi_track_name == track_name:
                return {item.note_pitch: item.displayed_note_name.strip()
                        for item in track_property.note_name_properties
                        if item.displayed_note_name.strip()}
        return {}

    def get_displayed_note_label(self, pitch: int, middle_c_id: str, use_flats: bool, overrides=None) -> str:
        default_name = PitchUtils.note_display_from_pitch(pitch, middle_c_id, use_flats)
        overrides = overrides or {}
        custom_name = overrides.get(pitch, "")
        return i18n.concat(default_name, i18n.parenthetical(custom_name)) if custom_name else default_name

    def get_displayed_note_description(self, pitch: int, middle_c_id: str, use_flats: bool, overrides=None) -> str:
        description = PitchUtils.note_description_from_pitch(pitch, middle_c_id, use_flats)
        overrides = overrides or {}
        custom_name = overrides.get(pitch, "")
        if custom_name:
            return i18n.concat(description, i18n.parenthetical(custom_name))
        return description

    def update_note_names(self, context):
        if self.skip_note_name_update:
            return
        self.__create_track_list(context=context)

    def get_displayed_track_name(self, track_name: str) -> str:
        for track_enum in self.track_list:
            if track_name == track_enum[0]:
                return track_enum[1]
        return track_name

    # noinspection PyUnusedLocal
    def get_tracks_list(self, property_self, context):
        """
        :return: list of tracks in the current midi file
        """
        if self.midi_data is None:
            # if midi_data is None here, it is probably because scripts were reloaded in blender
            # (on_load is not called in that case, so need to read in the midi file here)
            self.update_midi_file(self.get_midi_data_property(context).midi_file, False, context=context,
                                  called_on_script_reload=True)
            self.__create_track_list(context=context)
        elif self.note_display_on_last_tracks_update != self.__note_display_settings(context):
            # middle c or accidentals changed, update display
            self.__create_track_list(context=context)
        return self.track_list

    def update_track_names(self, context):
        self.__create_track_list(context=context)

    def get_notes_list(self, context):
        """
        :return: list of notes for the current selected track
        """
        track_id = self.get_midi_data_property(context).selected_midi_track
        self.notes_list = self.notes_list_dict.get(track_id, [])
        return self.notes_list

    def get_cc_data_list(self, context):
        """
        :return: list of defined cc data enum properties for the selected track
        """
        track_id = self.get_midi_data_property(context).selected_midi_track
        self.cc_data_list = self.cc_data_list_dict.get(track_id, [])
        return self.cc_data_list

    def get_track_id(self, context):
        """
        :return: the name of the selected track
        """
        return self.get_midi_data_property(context).selected_midi_track

    def get_note_id(self, context) -> str:
        """
        :return: the name of the selected note (such as "C4")
        """
        return self.get_midi_data_property(context).selected_note

    def selected_note_action_property(self, context):
        return self.get_midi_data_property(context).note_action_property

    def get_instruments(self, midi_data_property, context):
        """
        :return: The list of instruments for the selected_instrument_id EnumProperty
        """
        CollectionUtils.populate_collection_id_enum_properties(
            self.instruments_list, midi_data_property.instruments, i18n.get_key(i18n.NO_INSTRUMENT_SELECTED))
        return self.instruments_list

    def get_instrument_notes(self, instrument_property, store_and_return_list, context=None):
        """
        :param instrument_property the property for the instrument to get the notes from
        :param store_and_return_list lambda that stores the notes to a field in this LoadedMidiData instance
        and returns the stored list
        :param context: context used to read note display settings when they have not been cached yet
        :return: list of notes for the instrument's selected_note_id EnumProperty (where enum property id is note pitch)
        """
        new_notes_list = []
        if instrument_property is None:
            return store_and_return_list(self, new_notes_list)

        middle_c_id, use_flats = self.__note_display_settings(context)
        note_name_overrides = self.get_note_name_overrides(instrument_property.selected_midi_track, context=context)
        instrument_notes_action_dictionary = {}
        for x in instrument_property.notes:
            instrument_notes_action_dictionary[x.note_id] = x.actions
        for pitch in range(128):
            note_display = PitchUtils.note_display_from_pitch(pitch, middle_c_id, use_flats)
            append_to_note = ""
            append_to_description = ""
            if pitch in instrument_notes_action_dictionary:
                actions_for_note = instrument_notes_action_dictionary.get(pitch)
                action_count_for_note = len(actions_for_note)
                note_display += " (" + str(action_count_for_note) + ")"
                if LoadedMidiData.__instrument_filters_may_not_match_pitch(actions_for_note, pitch):
                    append_to_note = " *"
                    append_to_description = "\n* " + i18n.get_text(i18n.FILTERS_MAY_PATH_DIFFERENT_PITCHES)
                if LoadedMidiData.__contains_incomplete_action(actions_for_note):
                    append_to_note = append_to_note + " !"
                    append_to_description = append_to_description + "\n! " + i18n.get_key(
                        i18n.ACTIONS_MISSING_OBJECT_OR_ACTION)
            note_label = note_display + append_to_note
            custom_name = note_name_overrides.get(pitch, "")
            if custom_name:
                note_label = i18n.concat(note_label, i18n.parenthetical(custom_name))
            note_description = PitchUtils.note_description_from_pitch(pitch, middle_c_id, use_flats)
            if custom_name:
                note_description = i18n.concat(note_description, i18n.parenthetical(custom_name))
            new_notes_list.append((str(pitch), note_label, note_description + append_to_description, pitch))

        return store_and_return_list(self, new_notes_list)

    def get_all_notes_list(self, context=None):
        """
        :param context: context used to read note display settings when they have not been cached yet
        :return: a list of notes to select (all pitches 0  to 127)
        """
        self.all_notes_list = []
        middle_c_id, use_flats = self.__note_display_settings(context)
        for pitch in range(128):
            note_display = PitchUtils.note_display_from_pitch(pitch, middle_c_id, use_flats)
            note_description = PitchUtils.note_description_from_pitch(pitch, middle_c_id, use_flats)
            self.all_notes_list.append((str(pitch), note_display, note_description, pitch))

        return self.all_notes_list

    def store_notes_list_one(self, notes_list):
        self.instrument_notes_list = notes_list
        return self.instrument_notes_list

    def store_notes_list_two(self, notes_list):
        self.instrument_notes_list2 = notes_list
        return self.instrument_notes_list2

    @staticmethod
    def __instrument_filters_may_not_match_pitch(actions, pitch: int) -> bool:
        for action in actions:
            if action.add_filters:
                if LoadedMidiData.__filters_may_not_match_pitch(action, pitch):
                    return True
        return False

    @staticmethod
    def __filters_may_not_match_pitch(action, pitch: int) -> bool:
        for filter_group in action.note_filter_groups:
            pitch_filters = [note_filter for note_filter in filter_group.note_filters if
                             note_filter.filter_type == "note_pitch_filter"]
            if len(pitch_filters) > 0:
                final_filter = pitch_filters[-1]
                #  check if the last applied pitch filter is equal to selected note
                if not (final_filter.comparison_operator == "equal_to" and (
                        PitchUtils.note_id_is_selected_note(final_filter.note_pitch) or
                        PitchUtils.note_pitch_from_id(final_filter.note_pitch) == pitch)):
                    return True
                # last applied pitch filter is equal to selected note, check if any previous filters filter selected
                # note out
                for pitch_filter in pitch_filters:
                    if PitchUtils.note_id_is_selected_note(final_filter.note_pitch):
                        filter_pitch = pitch
                    else:
                        filter_pitch = PitchUtils.note_pitch_from_id(pitch_filter.note_pitch)
                    if not PropertyUtils.compare(pitch_filter.comparison_operator, pitch, filter_pitch):
                        return True
            elif filter_group.all_pitches:
                return True
        return False

    @staticmethod
    def __contains_incomplete_action(actions):
        for action in actions:
            if action.action is None:
                return True
            animated_object_property = note_action_property_field_name(action.id_type)
            animated_object = getattr(action, animated_object_property)
            if animated_object is None:
                return True
        return False

    def get_all_notes_for_pitch_filter(self, context):
        """
        :param context the context
        :return: list of all notes (pitches 0 - 127) as enum properties (where enum property id is note id)
        """
        display_settings = self.__note_display_settings(context)
        if display_settings != self.note_display_on_last_all_notes_update:
            self.all_notes = []
            self.all_notes_for_pitch_filter = []
            self.note_display_on_last_all_notes_update = display_settings
            middle_c_id, use_flats = display_settings
            for pitch in range(128):
                note_display = PitchUtils.note_display_from_pitch(pitch, middle_c_id, use_flats)
                note_description = PitchUtils.note_description_from_pitch(pitch, middle_c_id, use_flats)
                note_enum = (PitchUtils.note_id_from_pitch(pitch), note_display, note_description)
                self.all_notes.append(note_enum)
                self.all_notes_for_pitch_filter.append(note_enum)
            self.all_notes_for_pitch_filter.append(("selected", i18n.get_key(i18n.SELECTED),
                                                    i18n.get_key(i18n.SELECTED_NOTE_FILTER_ENUM_DESCRIPTION)))
        return self.all_notes_for_pitch_filter

    def get_middle_c_id(self, context=None, scene=None):
        """
        :param context: context to get the midi data property from
        :param scene: scene to get the midi data property from, only used if context is None
        :return: middle c note id
        """
        if self.middle_c_id is None:
            self.middle_c_id = self.get_midi_data_property(context=context, scene=scene).middle_c_note
        return self.middle_c_id

    def     get_display_flats(self, context=None, scene=None) -> bool:
        """
        :param context: context to get the midi data property from
        :param scene: scene to get the midi data property from, only used if context is None
        :return: True when note names should be displayed with flats
        """
        if self.display_flats is None:
            self.display_flats = self.get_midi_data_property(context=context, scene=scene).note_accidentals == "flats"
        return self.display_flats

    def __note_display_settings(self, context=None, scene=None):
        """
        :return: (middle c note id, display flats) used to build note names
        """
        return self.get_middle_c_id(context=context, scene=scene), self.get_display_flats(context=context, scene=scene)

    def selected_instrument(self, context):
        """
        :param context: the context
        :return: the selected instrument (None if no instrument is selected)
        """
        return CollectionUtils.get_selected_object(self.get_midi_data_property(context).selected_instrument_id,
                                                   self.get_midi_data_property(context).instruments)

    def selected_instrument_for_copy_to_id(self, context):
        """
        :param context: the context
        :return: the instrument to copy the action to (None if no instrument selected)
        """
        return CollectionUtils.get_selected_object(
            self.get_midi_data_property(context).copy_to_instrument_selected_instrument,
            self.get_midi_data_property(context).instruments)

    def remove_action_slots_list_for_note_action_property(self, note_action_property):
        self.action_slots_dict.pop(note_action_property.unique_id_integer, None)

    def set_note_action_property_ids(self, scene):
        """
        Gives each note action property a unique id so that it can be referenced
        when storing the list of action slots for the dynamic action slot enum

        :param scene: scene to update
        """
        midi_data_property = self.get_midi_data_property_from_scene(scene)
        midi_data_property.note_action_property.unique_id_integer = 0
        for instrument in midi_data_property.instruments:
            for instrument_note in instrument.notes:
                for note_action_property in instrument_note.actions:
                    note_action_property.unique_id_integer = self.next_note_action_property_id()

    def next_note_action_property_id(self):
        self.note_action_property_id_counter += 1
        return self.note_action_property_id_counter - 1

    def matching_action_slots(self, note_action_property):
        slot_id_type = action_id_type(note_action_property.id_type)
        action = note_action_property.action
        if action is not None:
            return [slot for slot in action.slots if slot.target_id_type == slot_id_type]
        else:
            return []

    def get_slot_enums_for_action(self, note_action_property):
        slot_enums = [(slot.name_display, slot.name_display, slot.name_display) for slot in
                      self.matching_action_slots(note_action_property)]
        # keep a reference to list dynamic enum to prevent crashing
        self.action_slots_dict[note_action_property.unique_id_integer] = slot_enums
        return slot_enums


# Effectively an Enum. Doesn't extend Enum because if scripts are reloaded,
# existing values would not match the reloaded class.
class MidiDataType:
    NLA = 1
    DOPESHEET = 2
    GRAPH_EDITOR = 3

    @staticmethod
    def values():
        return [MidiDataType.NLA, MidiDataType.DOPESHEET, MidiDataType.GRAPH_EDITOR]


# map of maps: {scene id: {midi data type: midi data}}
loaded_midi_data_by_scene_id = {}


def create_loaded_midi_data(midi_data_type: int):
    if midi_data_type == MidiDataType.NLA:
        return LoadedMidiData(
            lambda scene: scene.nla_midi_copier_main_property_group.nla_editor_midi_data_property,
            MidiDataType.NLA)
    elif midi_data_type == MidiDataType.DOPESHEET:
        return LoadedMidiData(
            lambda scene: scene.nla_midi_copier_main_property_group.dope_sheet_midi_data_property,
            MidiDataType.DOPESHEET)
    elif midi_data_type == MidiDataType.GRAPH_EDITOR:
        return LoadedMidiData(
            lambda scene: scene.nla_midi_copier_main_property_group.graph_editor_midi_data_property,
            MidiDataType.GRAPH_EDITOR)


def get_midi_data_for_scene(midi_data_type: int, scene) -> LoadedMidiData:
    return (loaded_midi_data_by_scene_id.setdefault(scene.session_uid, {})
            .setdefault(midi_data_type, create_loaded_midi_data(midi_data_type)))


def get_midi_data(midi_data_type: int, context) -> LoadedMidiData:
    return get_midi_data_for_scene(midi_data_type, context.scene)


def get_midi_data_property(midi_data_type: int, context):
    return get_midi_data(midi_data_type, context).get_midi_data_property(context)
