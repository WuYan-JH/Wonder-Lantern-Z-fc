/* ARM32 ABI 2 for Nikon Z fc C 1.81. Native modules remain loaded until shutdown. */
#ifndef ZFC_MODULE_API_H
#define ZFC_MODULE_API_H
#include <stdint.h>
#include <stddef.h>
struct z30_module_api;
typedef uint32_t (*z30_module_run)(const struct z30_module_api *, void *context);
struct z30_module_api {
    uint32_t version;
    uint32_t size;
    uint32_t (*get_property)(uint32_t key);
    uint32_t (*set_text)(const char *text);
    uint32_t (*set_run_handler)(z30_module_run callback);
};
#if UINTPTR_MAX != UINT32_MAX
#error The camera ABI requires ARM32 pointers
#endif
_Static_assert(sizeof(struct z30_module_api) == 20, "ABI 2 layout");
_Static_assert(offsetof(struct z30_module_api, set_run_handler) == 16, "handler slot");
typedef uint32_t (*z30_module_init)(const struct z30_module_api *, void *context);
#endif
