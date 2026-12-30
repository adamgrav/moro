// The refusal fixture links this test double instead of native/key.c.
// It has no way to read a credential or create a login key.
#include <stddef.h>
#include <stdlib.h>

int moro_link_key(int ephemeral, int create, unsigned char *out, size_t n) {
    (void)ephemeral;
    if (getenv("MORO_TEST_SILENT_ONLY") != NULL && create != -1) abort();
    if (getenv("MORO_TEST_LOCKED") != NULL && create != -1) {
        // This fixture has a pre-existing, all-zero, synthetic item.
        static unsigned opened;
        if (create || !ephemeral || ++opened != 1 || n != 32 || !out) abort();
        for (size_t i = 0; i < n; ++i) out[i] = 0;
        return 0;
    }
    return -128; // errSecUserCanceled
}
