from . import midi_data
from .i18n import i18n

import bpy
import traceback


def load_midi_file(operator, context, data_type: int, filepath: str):
    loaded_midi_data = midi_data.get_midi_data(data_type, context)
    midi_data_property = midi_data.get_midi_data_property(data_type, context)
    # need to set with array notation because the property is defined to be read-only
    midi_data_property["midi_file"] = filepath
    try:
        loaded_midi_data.update_midi_file(filepath, True, context=context)
    except Exception as e:
        # noinspection PyArgumentList,PyUnresolvedReferences
        operator.report({"WARNING"}, i18n.concat(i18n.get_text(i18n.COULD_NOT_LOAD_MIDI_FILE), str(e)))
        print(traceback.format_exc())
        midi_data_property["midi_file"] = ""
        loaded_midi_data.update_midi_file(None, False, context=context)


class NLA_MIDI_COPIER_OT_copy_midi_file_data(bpy.types.Operator):
    """
    Operator to load midi file data form another view
    (load the midi file from the NLA editor into the graph editor, for example)
    """

    bl_idname = "ops.copy_midi_file_data"
    bl_label = i18n.get_key(i18n.COPY_MIDI_FILE_DATA_OP)
    bl_description = i18n.get_key(i18n.COPY_MIDI_FILE_DATA)
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}

    copy_from_data_type: bpy.props.IntProperty(name="From", options={'HIDDEN'})
    copy_to_data_type: bpy.props.IntProperty(name="To", options={'HIDDEN'})
    tooltip: bpy.props.StringProperty(options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return properties.tooltip if properties.tooltip else cls.bl_description

    def execute(self, context):
        self.action_common(context)
        return {'FINISHED'}

    def action_common(self, context):
        midi_data_property_from = midi_data.get_midi_data_property(self.copy_from_data_type, context)
        load_midi_file(self, context, self.copy_to_data_type, midi_data_property_from.midi_file)

        midi_data_property_to = midi_data.get_midi_data_property(self.properties.copy_to_data_type, context)
        midi_data_property_to.midi_frame_start = midi_data_property_from.midi_frame_start
        midi_data_property_to.middle_c_note = midi_data_property_from.middle_c_note
        midi_data_property_to.note_accidentals = midi_data_property_from.note_accidentals

        tempo_settings_from = midi_data_property_from.tempo_settings
        tempo_settings_to = midi_data_property_to.tempo_settings
        tempo_settings_to.use_file_tempo = tempo_settings_from.use_file_tempo
        tempo_settings_to.beats_per_minute = tempo_settings_from.beats_per_minute
        tempo_settings_to.use_file_ticks_per_beat = tempo_settings_from.use_file_ticks_per_beat
        tempo_settings_to.ticks_per_beat = tempo_settings_from.ticks_per_beat

        midi_track_properties_from = midi_data_property_from.midi_track_properties
        midi_track_properties_to = midi_data_property_to.midi_track_properties
        midi_track_properties_to.clear()
        loaded_midi_data_to = midi_data.get_midi_data(self.copy_to_data_type, context)
        # Setting a track name rebuilds note entries. Skip per-note rebuilds until the copied names are in place.
        loaded_midi_data_to.skip_note_name_update = True
        try:
            for midi_track_property_from in midi_track_properties_from:
                midi_track_property_to = midi_track_properties_to.add()
                midi_track_property_to.midi_data_type = self.copy_to_data_type
                midi_track_property_to.midi_track_name = midi_track_property_from.midi_track_name
                midi_track_property_to.displayed_track_name = midi_track_property_from.displayed_track_name
                existing_notes = {note.note_pitch: note for note in midi_track_property_to.note_name_properties}
                for note_name_from in midi_track_property_from.note_name_properties:
                    note_name_to = existing_notes.get(note_name_from.note_pitch)
                    if note_name_to is None:
                        note_name_to = midi_track_property_to.note_name_properties.add()
                        note_name_to.midi_data_type = self.copy_to_data_type
                        note_name_to.note_pitch = note_name_from.note_pitch
                    note_name_to.displayed_note_name = note_name_from.displayed_note_name
        finally:
            loaded_midi_data_to.skip_note_name_update = False
        loaded_midi_data_to.update_note_names(context)

    @staticmethod
    def compare_midi_file_data(context, data_type_1, data_type_2) -> bool:
        midi_data_property_1 = midi_data.get_midi_data_property(data_type_1, context)
        midi_data_property_2 = midi_data.get_midi_data_property(data_type_2, context)

        if midi_data_property_1.midi_file != midi_data_property_2.midi_file or \
                midi_data_property_1.midi_frame_start != midi_data_property_2.midi_frame_start or \
                midi_data_property_1.middle_c_note != midi_data_property_2.middle_c_note or \
                midi_data_property_1.note_accidentals != midi_data_property_2.note_accidentals:
            return False

        tempo_settings_1 = midi_data_property_1.tempo_settings
        tempo_settings_2 = midi_data_property_2.tempo_settings
        if tempo_settings_1.use_file_tempo != tempo_settings_2.use_file_tempo or \
                tempo_settings_1.beats_per_minute != tempo_settings_2.beats_per_minute or \
                tempo_settings_1.use_file_ticks_per_beat != tempo_settings_2.use_file_ticks_per_beat or \
                tempo_settings_1.ticks_per_beat != tempo_settings_2.ticks_per_beat:
            return False

        midi_track_properties_1 = midi_data_property_1.midi_track_properties
        midi_track_properties_2 = midi_data_property_2.midi_track_properties
        if len(midi_track_properties_1) != len(midi_track_properties_2):
            return False
        for (midi_track_property_1, midi_track_property_2) in zip(midi_track_properties_1, midi_track_properties_2):
            if midi_track_property_1.midi_track_name != midi_track_property_2.midi_track_name or \
                    midi_track_property_1.displayed_track_name != midi_track_property_2.displayed_track_name or \
                    not NLA_MIDI_COPIER_OT_copy_midi_file_data.__note_names_match(midi_track_property_1,
                                                                                  midi_track_property_2):
                return False
        return True

    @staticmethod
    def __note_names_match(track_property_1, track_property_2) -> bool:
        notes_1 = track_property_1.note_name_properties
        notes_2 = track_property_2.note_name_properties
        if len(notes_1) != len(notes_2):
            return False
        for note_1, note_2 in zip(notes_1, notes_2):
            if note_1.note_pitch != note_2.note_pitch or note_1.displayed_note_name != note_2.displayed_note_name:
                return False
        return True


class DynamicTooltipOperator:
    tooltip: bpy.props.StringProperty(options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return properties.tooltip if properties.tooltip else cls.bl_description

class NLA_MIDI_COPIER_OT_no_op(bpy.types.Operator):
    """
    Only used to display a mapping arrow. Not used to invoke any action.
    """
    bl_idname = "ops.no_op"
    bl_label = ""
    bl_description = i18n.get_key(i18n.NO_OP_MAPPING_ARROW_DESCRIPTION)
    bl_options = set()

    def execute(self, context):
        # no-op
        return {'FINISHED'}
