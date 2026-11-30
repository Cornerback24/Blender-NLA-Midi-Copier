from .i18n import i18n

SHARP_NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_NOTE_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]


def pitch_dictionary(lowest_octave: int, note_names):
    dictionary = {}
    for i in range(0, 128):
        octave_number = int(i / 12) + lowest_octave
        note_in_octave = i % 12
        dictionary[i] = note_names[note_in_octave] + str(octave_number)
    return dictionary


def _pitch_display_dictionaries():
    dictionaries = {}
    for middle_c, lowest_octave in (("C3", -2), ("C4", -1), ("C5", 0)):
        dictionaries[(middle_c, False)] = pitch_dictionary(lowest_octave, SHARP_NOTE_NAMES)
        dictionaries[(middle_c, True)] = pitch_dictionary(lowest_octave, FLAT_NOTE_NAMES)
    return dictionaries


PITCH_DISPLAY = _pitch_display_dictionaries()

PITCHES_IN_MAJOR_SCALE = {0, 2, 4, 5, 7, 9, 11}  # pitches in a major scale (where 0 is tonic)

SCALE_TO_PITCH_MAP = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7, "G#": 8, "A": 9, "A#": 10,
                      "B": 11}


def note_display_from_pitch(pitch: int, middle_c_note: str, use_flats: bool = False) -> str:
    dictionary = PITCH_DISPLAY.get((middle_c_note, use_flats), PITCH_DISPLAY[("C4", use_flats)])
    return dictionary[pitch]


def note_description_from_pitch(pitch: int, middle_c_note: str, use_flats: bool = False) -> str:
    return i18n.concat(note_display_from_pitch(pitch, middle_c_note, use_flats),
                       i18n.parenthetical(i18n.concat(i18n.get_text(i18n.MIDI_NOTE), str(pitch))))


def note_pitch_from_id(note_id_str: str) -> int:
    return int(note_id_str)


def note_id_is_selected_note(note_id_str: str) -> bool:
    return note_id_str == "selected"


def note_id_from_pitch(pitch: int) -> str:
    return str(pitch)


def can_be_transposed(pitch: int, steps_to_transpose: int) -> bool:
    min_note = 0 - steps_to_transpose
    max_note = 127 - steps_to_transpose
    return min_note <= pitch <= max_note


def pitch_filter_is_all_inclusive(pitch: int, comparison_operator: str) -> bool:
    return pitch == 0 and comparison_operator == "greater_than_or_equal_to" or \
        pitch == 127 and comparison_operator == "less_than_or_equal_to"


def note_in_scale(note_pitch, scale_tonic_pitch):
    return ((note_pitch - scale_tonic_pitch) % 12) in PITCHES_IN_MAJOR_SCALE
