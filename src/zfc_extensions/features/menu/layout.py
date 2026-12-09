"""Verified Nikon Z fc C 1.81 menu page/state layout constants and free control IDs."""
from .slots import BLOCKS

# Verified Z fc C 1.81 scatter-RAM menu page array (44 bytes per page, 0..941)
STATE_ANCHOR = 0xC18365F8          # page[0]: 44 zero bytes (+0x0C = loader_cell, +0x10 = state ptr, +0x14 = lock)
ANCHOR_PAGE = 0xC1836624           # page[1]: tab container
SETUP_OBJECT = 0xC183A9B0          # page[394]: Setup menu (36 stock rows)
SETUP_META_SOURCE = 0x12102008     # ROM source of Setup menu metadata (0xC1878C34)
SETUP_STOCK_ROWS = 36
LEAF_TEMPLATE_INDEX = 0x18C        # page[396] (0xC183AA08): stock leaf with header + back icon
PAGE_COUNT = 0x3AE                 # 942 stock pages (0..941); "no page change" sentinel
PREV_PAGE = 0x3AF                  # 943: stock "return to previous page" sentinel

# Verified Z fc C 1.81 layout widget object IDs
HEADER_OBJECT_ID = 0xA15           # Setup page centred header widget ID
POPUP_BODY_OBJECT = 0xA16          # Popup dialog body widget ID
ROOT_BLANK_OBJECT = 0xA17          # Menu-tab root blank cover over back icon

# Custom extension page indices (all >= 955, cleanly above Z fc's 0x3AE..0x3B9 sentinel range!)
PAGE_INDEX = 955
FILES_INDEX = PAGE_INDEX + 1
SWITCH_INDEX = PAGE_INDEX + 2
PAGE_OFFSET = 64
WAV_OFFSET = 128
PCM_OFFSET = 17472
MAX_DATA = 17280
STATE_SIZE = PCM_OFFSET + MAX_DATA * 12
FILES_OFFSET = STATE_SIZE
SWITCH_OFFSET = STATE_SIZE + 44
NEW_SIZE = STATE_SIZE + 88
POPUP_INDEX = 959
POPUP_OFFSET = NEW_SIZE
NEW_SIZE += 44

CONFIG_MAGIC = 0x31534C57          # 'WLS1'
MAGIC = 0x5A46534E                 # 'ZFSN'
BUSY, ENABLED, LENGTH, SELECTED, PENDING, RESULT = 32, 36, 40, 44, 48, 52
SETTINGS_FD = 116
VOLUME, WAV_READY = 120, 124
VOLUME_LEVELS = (100, 150, 200, 25, 50, 75)
VOLUME_ID = 0x23FF
SUCCESS = 0x04370080

# 100% verified FREE control IDs across all 942 Z fc C 1.81 stock menu pages
ENTRY_ID = 0x23F2
ROOT_IDS = (0x23F3, 0x23F4, 0x23F5, 0x23F6)
FILE_IDS = (0x23F7, 0x23F8, 0x23F9, 0x23FA, 0x23FB)
SWITCH_IDS = (0x23FC, 0x23FD)
POPUP_ID = 0x23FE

SOUND_GROUP_INDEX = 962
SOUND_GROUP_TITLE_SLOT = BLOCKS['sound_group'][0]

ENTRY_SLOT = BLOCKS['sound'][0]
TITLE_SLOT = ENTRY_SLOT + 1
ROOT_LABEL_SLOT = ENTRY_SLOT + 2
SWITCH_LABEL_SLOT = ENTRY_SLOT + 6
FILE_LABEL_SLOT = ENTRY_SLOT + 8
SWITCH_TITLE_SLOT = ENTRY_SLOT + 13
FILES_TITLE_SLOT = ENTRY_SLOT + 14
VOLUME_LABEL_SLOT = ENTRY_SLOT + 13
VOLUME_VALUE_SLOT = ENTRY_SLOT + 14
ENABLED_VALUE_SLOT = ENTRY_SLOT + 15
FILE_VALUE_SLOT = ENTRY_SLOT + 16
EMPTY_SLOT = ENTRY_SLOT + 17
CURRENT_SLOT = ENTRY_SLOT + 18
SWITCH_MARK_SLOT = ENTRY_SLOT + 19
FILE_MARK_SLOT = ENTRY_SLOT + 21
POPUP_BODY_SLOT = ENTRY_SLOT + 26
POPUP_OK_SLOT = ENTRY_SLOT + 27

ROW_TOP, ROW_PITCH, MAX_ROWS = 62, 52, 8

# Native Z fc shooting menus taking direct extension rows:
#   photo = page[39]  @ 0xC1836CAC (34 stock rows)
#   movie = page[201] @ 0xC1838884 (26 stock rows)
NATIVE_MENUS = (
    ('photo', 0xC1836CAC, 34, ('aspect', 'zebra', 'portrait', 'stamp', 'trk3d', 'afcol', 'aftrk')),
    ('movie', 0xC1838884, 26, ('bitrate',)),
)
