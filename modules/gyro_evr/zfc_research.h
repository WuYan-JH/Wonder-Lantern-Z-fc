/* Z fc C 1.81 helpers for built-in native modules (Capstone-verified). */
#ifndef ZFC_RESEARCH_H
#define ZFC_RESEARCH_H
#include <stdint.h>
#include "zfc_module_api.h"

/* Dormant e-VR hook cell (features/modules/evr_hook.py, +0x20 of 0xC18365F8). Zero at boot. */
#define EVR_HOOK_CELL ((volatile uint32_t *)0xC1836618u)
/* Lens VR conversion divisors (Z fc 0xC18C7D10/14). */
#define LVR_K0 ((volatile int32_t *)0xC18C7D10u)
#define LVR_K1 ((volatile int32_t *)0xC18C7D14u)

typedef void (*evr_frame_fn)(const uint8_t *input, uint8_t *result, const uint8_t *meta);

/* Stock microsecond clock: generic timer count / 48 (Z fc 0x101D6708). */
typedef void (*zfc_time_us_fn)(uint64_t *out);
#define ZFC_TIME_US ((zfc_time_us_fn)0x101D6709u)
static inline uint64_t time_us(void) { uint64_t t = 0; ZFC_TIME_US(&t); return t; }

static inline void barrier(void) { __asm__ volatile("dmb" ::: "memory"); }
static inline int32_t rd32(const uint8_t *p, uint32_t off) { return *(const volatile int32_t *)(p + off); }
static inline uint32_t rd8(const uint8_t *p, uint32_t off) { return *(const volatile uint8_t *)(p + off); }
#endif
