"""Native text slots owned by Z fc extension pages (verified 0 collisions with Z fc C 1.81 stock slots)."""

SLOT_COUNT = 256
STOCK_SLOTS = frozenset((*range(14), *range(20, 25), 26, 30, 31, 40, 59, 70, *range(72, 75), 77,
                         *range(79, 83), *range(84, 90), *range(100, 115), 177, *range(190, 200), 215))
BLOCKS = dict(
    sound_group=(117, 1), zebra=(118, 7), stamp=(126, 19), sound=(145, 28),
    nef=(178, 9), modules=(216, 8), video=(224, 11), aspect=(235, 17), portrait=(200, 11),
    gyro=(41, 13), trk3d=(60, 7), afcol=(32, 7),
    grain=(90, 9), plut=(54, 5), plut_st=(14, 2),
    fnkey=(16, 3), fnkey2=(27, 3), fnkey3=(75, 2), fnkey4=(115, 1),
    imenu=(19, 1), imenu2=(25, 1), imenu3=(39, 1), imenu4=(69, 1),
    category=(173, 4),
    status=(211, 4), status2=(252, 4), status3=(187, 2),
    level_root=(71, 1), level_value=(78, 1),
    isodbl_root=(83, 1), isodbl_value=(116, 1),
    soft_root=(99, 1), soft_value=(189, 1),
    skin_root=(125, 1), skin_value=(67, 1),
    category_effects=(68, 1),
)
_owned = [slot for base, size in BLOCKS.values() for slot in range(base, base + size)]
if len(set(_owned)) != len(_owned) or max(_owned) >= SLOT_COUNT or STOCK_SLOTS.intersection(_owned):
    raise ValueError('Text slot blocks overlap each other or stock text')

HIGH_SLOT_COUNT = 300
HIGH_BLOCKS = dict(
    aftrk=(256, 7),
    flock=(263, 15),
    netpr=(278, 9),
    plut_name=(287, 1),
    fn_plut=(288, 1),
    plut_rows=(289, 11),
)
_high = [slot for base, size in HIGH_BLOCKS.values() for slot in range(base, base + size)]
if (len(set(_high)) != len(_high) or min(_high) < SLOT_COUNT or max(_high) >= HIGH_SLOT_COUNT
        or set(BLOCKS).intersection(HIGH_BLOCKS)):
    raise ValueError('High text slot blocks overlap or leave 256..299')
BLOCKS.update(HIGH_BLOCKS)


def page_slots(name, rows):
    base, size = BLOCKS[name]
    if 3 + 2 * rows > size:
        raise ValueError(f'{name} needs {3 + 2 * rows} text slots but reserves {size}')
    return base, base + 1, base + 2, base + 2 + rows, base + 2 + 2 * rows


SHARED_POOLS = dict(
    choice2=dict(slots=(256, 258, 259, 260, 261), pages=('aftrk', 'level', 'isodbl', 'soft', 'cdisp', 'plut')),
    choice6=dict(slots=(263, *range(266, 278)), pages=('flock', 'skin', 'status', 'cdisp', 'plut', 'plutst')),
)
_pooled = [slot for pool in SHARED_POOLS.values() for slot in pool['slots']]
if len(set(_pooled)) != len(_pooled) or not set(_pooled) <= set(_high):
    raise ValueError('Shared text slot pools overlap or leave the reserved blocks')


def shared(pool, page):
    if page not in SHARED_POOLS[pool]['pages']:
        raise ValueError(f'{page} is not a member of the shared text slot pool {pool}')
    return SHARED_POOLS[pool]['slots']


def check_refresh(writers):
    pooled = {slot: name for name, pool in SHARED_POOLS.items() for slot in pool['slots']}
    seen = {}
    for owner, slots in writers.items():
        for slot in set(slots):
            if slot in pooled:
                raise ValueError(f'Text slot {slot} is in shared pool {pooled[slot]} but {owner} '
                                 'writes it in the global menu refresh')
            if seen.setdefault(slot, owner) != owner:
                raise ValueError(f'Text slot {slot} is written in the global menu refresh by both '
                                 f'{seen[slot]} and {owner}')


def shared_choice(page):
    title, label, _, mark, _ = shared('choice2', page)
    return title, label, mark


def shared_choice_multi(page):
    slots = shared('choice6', page)
    return slots[0], slots[1], slots[7]
