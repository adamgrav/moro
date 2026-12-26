// CryptoKit's authenticated combined format is nonce, ciphertext, tag.
// Only this fixed-size ABI adapter needs Swift. Blood owns the queue and key.
import CryptoKit
import Foundation

@_cdecl("moro_box")
public func moroBox(
    _ sealing: Int32,
    _ key: UnsafePointer<UInt8>, _ keySize: Int,
    _ aad: UnsafePointer<UInt8>, _ aadSize: Int,
    _ input: UnsafePointer<UInt8>, _ inputSize: Int,
    _ output: UnsafeMutablePointer<UInt8>, _ capacity: Int
) -> Int32 {
    guard keySize == 32, inputSize > 0, capacity > 0, aadSize > 0 else { return -1 }
    let secret = SymmetricKey(data: UnsafeBufferPointer(start: key, count: keySize))
    let label = Data(bytes: aad, count: aadSize)
    var source = Data(bytes: input, count: inputSize)
    defer { source.resetBytes(in: source.indices) }
    do {
        var result: Data
        if sealing == 1 {
            let box = try AES.GCM.seal(source, using: secret, authenticating: label)
            guard let data = box.combined else { return -1 }
            result = data
        } else {
            let box = try AES.GCM.SealedBox(combined: source)
            result = try AES.GCM.open(box, using: secret, authenticating: label)
        }
        defer { result.resetBytes(in: result.indices) }
        guard result.count == capacity else { return -1 }
        result.copyBytes(to: output, count: capacity)
        return 0
    } catch { return -1 }
}
