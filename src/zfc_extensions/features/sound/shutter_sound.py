"""Custom electronic shutter sound from SD WAV files (A:\\SHUTTER.WAV, A:\\SHUTTER\\1..4.WAV)."""
import struct

from ..menu import framework as menu_framework
from ..menu.layout import *

SIZES = {
    'validate': 384, 'convert': 192, 'load': 1024, 'start': 448, 'stop': 192, 'trigger': 384,
    'complete': 384, 'config': 320, 'data': 320, 'shot': 192,
    'save_settings': 640, 'restore_settings': 640, 'settings_close': 128, 'rescale': 320,
}
TEXTS = dict(
    entry='Shutter sound', title='Shutter sound', volume='Volume',
    enable='Enabled', file='Sound file', preview='Preview sound', reload='Reload sound',
    off='OFF', on='ON', none='None', root='SHUTTER.WAV',
    one='1.WAV', two='2.WAV', three='3.WAV', four='4.WAV',
    missing='File not found', read='Read failed', invalid='Invalid WAV', close='Close failed',
    busy='Sound busy', queue='Play failed', audio='Audio failed',
)
PAGE_SPECS = [
    (FILES_INDEX, 5, FILE_LABEL_SLOT, FILE_MARK_SLOT, ROOT_LABEL_SLOT + 1, FILE_IDS),
    (SWITCH_INDEX, 2, SWITCH_LABEL_SLOT, SWITCH_MARK_SLOT, ROOT_LABEL_SLOT, SWITCH_IDS),
]
ROWS = 5
ROW_IDS = ROOT_IDS + (VOLUME_ID,)
ROW_SLOTS = [
    (ROOT_LABEL_SLOT, ENABLED_VALUE_SLOT), (ROOT_LABEL_SLOT + 1, FILE_VALUE_SLOT),
    (ROOT_LABEL_SLOT + 2, EMPTY_SLOT), (ROOT_LABEL_SLOT + 3, EMPTY_SLOT),
    (VOLUME_LABEL_SLOT, VOLUME_VALUE_SLOT),
]
CARD_PATHS = ['SHUTTER.WAV'] + [f'SHUTTER/{i}.WAV' for i in range(1, 5)]


def prepare(plan, text_resources, strings, grouped):
    if grouped:
        strings['sound_title'] = text_resources.alloc('Shutter sound')
    paths = [plan.alloc(p.encode('ascii') + b'\0')
             for p in ['A:\\SHUTTER.WAV'] + [f'A:\\SHUTTER\\{i}.WAV' for i in range(1, 5)]]
    path_table = plan.alloc(struct.pack('<5I', *paths))
    file_names = plan.alloc(struct.pack('<5I', *[strings[k] for k in ('root', 'one', 'two', 'three', 'four')]))
    fixed = plan.alloc(struct.pack('<14I', *[strings[k] for k in (
        'entry', 'title', 'enable', 'file', 'preview', 'reload', 'off', 'on',
        'root', 'one', 'two', 'three', 'four', 'volume',
    )]))
    volumes = plan.alloc(struct.pack(f'<{len(VOLUME_LEVELS)}I',
                                     *[text_resources.alloc(f'{level}%') for level in VOLUME_LEVELS]))
    return dict(path_table=path_table, file_names=file_names, fixed=fixed, volumes=volumes)


def prepare_ids(plan):
    return dict(
        file_ids=plan.alloc(struct.pack('<5I', *FILE_IDS)),
        switch_ids=plan.alloc(struct.pack('<2I', *SWITCH_IDS)),
    )


def code(plan, f, parts, anchor_table):
    from .audio import audio_code
    from .settings import settings_code
    codes = audio_code(f, parts['path_table'], anchor_table)
    config_path = plan.alloc(b'A:\\WL-SOUND.CFG\0')
    codes.update(settings_code(f, config_path, extra_offset=VOLUME, extra_max=len(VOLUME_LEVELS) - 1))
    return codes


def fragments(f, strings, parts, child_templates, group):
    from .ui import fragments as sound_fragments
    return sound_fragments(
        f, strings, parts['fixed'], parts['file_names'], parts['file_ids'],
        parts['switch_ids'], child_templates, group, parts['volumes'],
    )


def report(grouped):
    return {
        'sound_settings_page': SOUND_GROUP_INDEX if grouped else PAGE_INDEX,
        'default_enabled': False,
        'settings_persistence': 'Unified ZFC/WL.CFG (fallback WL-SOUND.CFG)',
        'sample_format': '8 kHz, mono, signed 16-bit, canonical 44-byte WAV, <=1.08 seconds',
        'card_paths': CARD_PATHS,
        'camera_verified': False,
    }


def add(plan, **options):
    return menu_framework.add(plan, sound=True, **options)
