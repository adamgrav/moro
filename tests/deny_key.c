// The refusal fixture links this test double instead of native/key.c.
// It has no way to read a credential or create a login key.
#include <stddef.h>
#include <stdlib.h>

int moro_link_key(int ephemeral, int create, unsigned char *out, size_t n) {
    (void)ephemeral;
    if (getenv("MORO_TEST_SILENT_ONLY") != NULL && create != -1) abort();
    (void)out;
    (void)n;
    return -128; // errSecUserCanceled
}
