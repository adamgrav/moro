// Bridge the Security framework's CFString constants and retained key object.
// The non-persistent branch is used in isolated tests with a fresh in-memory key.
#include <Security/Security.h>
#include <CommonCrypto/CommonDigest.h>
#include <string.h>

static CFMutableDictionaryRef props(void) {
    return CFDictionaryCreateMutable(NULL, 0, &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
}

SecKeyRef moro_link_key(int ephemeral, int create) {
    static const UInt8 label[] = "app.moro.queue.link-key.v1";
    CFDataRef tag = CFDataCreate(NULL, label, sizeof label - 1);
    CFMutableDictionaryRef q = props();
    CFDictionarySetValue(q, kSecAttrKeyType, kSecAttrKeyTypeECSECPrimeRandom);
    SecKeyRef key = NULL;
    if (!ephemeral) {
        CFDictionarySetValue(q, kSecClass, kSecClassKey);
        CFDictionarySetValue(q, kSecAttrKeyClass, kSecAttrKeyClassPrivate);
        CFDictionarySetValue(q, kSecAttrApplicationTag, tag);
        CFDictionarySetValue(q, kSecReturnRef, kCFBooleanTrue);
        CFDictionarySetValue(q, kSecMatchLimit, kSecMatchLimitOne);
        CFTypeRef found = NULL;
        OSStatus status = SecItemCopyMatching(q, &found);
        if (status == errSecSuccess) key = (SecKeyRef)found;
        if (status != errSecItemNotFound || !create) goto end;
        CFDictionaryRemoveAllValues(q);
        CFDictionarySetValue(q, kSecAttrKeyType, kSecAttrKeyTypeECSECPrimeRandom);
        CFMutableDictionaryRef priv = props();
        CFDictionarySetValue(priv, kSecAttrIsPermanent, kCFBooleanTrue);
        CFDictionarySetValue(priv, kSecAttrApplicationTag, tag);
        CFDictionarySetValue(priv, kSecAttrLabel, CFSTR("Moro • Download links"));
        CFDictionarySetValue(q, kSecPrivateKeyAttrs, priv);
        CFRelease(priv);
    }
    int bits = 256;
    CFNumberRef size = CFNumberCreate(NULL, kCFNumberIntType, &bits);
    CFDictionarySetValue(q, kSecAttrKeySizeInBits, size);
    CFRelease(size);
    key = SecKeyCreateRandomKey(q, NULL);
end:
    CFRelease(q);
    CFRelease(tag);
    return key;
}

void moro_key_release(SecKeyRef key) { CFRelease(key); }

size_t moro_key_box(SecKeyRef key, int seal, const UInt8 *data, size_t n, UInt8 *out, size_t cap) {
    SecKeyAlgorithm alg = kSecKeyAlgorithmECIESEncryptionCofactorVariableIVX963SHA256AESGCM;
    CFDataRef plain = CFDataCreate(NULL, data, n);
    CFDataRef result = NULL;
    if (seal) {
        SecKeyRef pub = SecKeyCopyPublicKey(key);
        if (pub) {
            result = SecKeyCreateEncryptedData(pub, alg, plain, NULL);
            CFRelease(pub);
        }
    } else {
        result = SecKeyCreateDecryptedData(key, alg, plain, NULL);
    }
    CFRelease(plain);
    if (!result) return 0;
    size_t written = (size_t)CFDataGetLength(result);
    if (written > cap) written = 0;
    if (written) memcpy(out, CFDataGetBytePtr(result), written);
    CFRelease(result);
    return written;
}

void moro_fingerprint(const UInt8 *data, size_t n, UInt8 *out, size_t cap) {
    if (n <= UINT32_MAX && cap == CC_SHA256_DIGEST_LENGTH) CC_SHA256(data, (CC_LONG)n, out);
}
