// Bridge the CFString constants in Security.framework. The disposable test
// branch never queries or writes the user's Keychain.
#include <Security/Security.h>
#include <string.h>

int moro_link_key(int ephemeral, int create, UInt8 *out, size_t n) {
    if (n != 32) return -1;
    if (ephemeral) return SecRandomCopyBytes(kSecRandomDefault, n, out);
    CFMutableDictionaryRef q = CFDictionaryCreateMutable(NULL, 0,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    if (!q) return -1;
    CFDictionarySetValue(q, kSecClass, kSecClassGenericPassword);
    CFDictionarySetValue(q, kSecAttrService, CFSTR("app.moro.queue"));
    CFDictionarySetValue(q, kSecAttrAccount, CFSTR("download-links"));
    CFDictionarySetValue(q, kSecReturnData, kCFBooleanTrue);
    CFTypeRef found = NULL;
    OSStatus status = SecItemCopyMatching(q, &found);
    if (status == errSecSuccess) {
        if (found && CFGetTypeID(found) == CFDataGetTypeID() &&
            CFDataGetLength(found) == (CFIndex)n) {
            memcpy(out, CFDataGetBytePtr(found), n);
        } else {
            status = errSecDecode;
        }
    } else if (create && status == errSecItemNotFound &&
               SecRandomCopyBytes(kSecRandomDefault, n, out) == errSecSuccess) {
        CFDataRef key = CFDataCreate(NULL, out, n);
        if (key) {
            CFDictionaryRemoveValue(q, kSecReturnData);
            CFDictionarySetValue(q, kSecAttrLabel, CFSTR("Moro • Download links"));
            CFDictionarySetValue(q, kSecValueData, key);
            status = SecItemAdd(q, NULL);
            CFRelease(key);
        }
    }
    if (found) CFRelease(found);
    CFRelease(q);
    return status;
}
