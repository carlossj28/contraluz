// Lista de fotos (identificador, fecha y ráfaga) y miniaturas para votar. Las fotos ocultas quedan fuera.
import AppKit
import CryptoKit
import ImageIO
import Photos
import UniformTypeIdentifiers

func digest(_ text: String) -> String {
    SHA256.hash(data: Data(text.utf8)).map { String(format: "%02x", $0) }.joined()
}

func allPhotos() -> PHFetchResult<PHAsset> {
    let options = PHFetchOptions()
    options.includeHiddenAssets = false
    options.includeAllBurstAssets = true
    return PHAsset.fetchAssets(with: .image, options: options)
}

func inventory(_ status: PHAuthorizationStatus, _ allowed: Bool) throws {
    var records = [[String: Any]]()
    if allowed {
        allPhotos().enumerateObjects { asset, _, _ in
            if asset.isHidden { return }
            records.append(["id": asset.localIdentifier, "key": digest(asset.localIdentifier),
                            "date": Int(asset.creationDate?.timeIntervalSince1970 ?? 0),
                            "burst": asset.burstIdentifier ?? ""])
        }
    }
    let data = try JSONSerialization.data(withJSONObject: ["status": status.rawValue, "assets": records])
    try data.write(to: depot.appendingPathComponent("inventory.json"), options: .atomic)
}

func previews(_ ids: [String]) throws {
    let options = PHImageRequestOptions()
    options.isSynchronous = true
    options.deliveryMode = .highQualityFormat
    options.resizeMode = .fast
    options.isNetworkAccessAllowed = false  // Lo que solo está en iCloud no se descarga.
    PHAsset.fetchAssets(withLocalIdentifiers: ids, options: nil).enumerateObjects { asset, _, _ in
        if asset.isHidden || asset.mediaType != .image { return }
        autoreleasepool {
            let target = depot.appendingPathComponent(digest(asset.localIdentifier) + ".jpg")
            if FileManager.default.fileExists(atPath: target.path) { return }
            PHImageManager.default().requestImage(for: asset, targetSize: CGSize(width: 1200, height: 1200),
                                                  contentMode: .aspectFit, options: options) { image, _ in
                guard let picture = image?.cgImage(forProposedRect: nil, context: nil, hints: nil) else { return }
                let output = NSMutableData()
                guard let writer = CGImageDestinationCreateWithData(output, UTType.jpeg.identifier as CFString, 1, nil) else { return }
                CGImageDestinationAddImage(writer, picture, [kCGImageDestinationLossyCompressionQuality: 0.87] as CFDictionary)
                if CGImageDestinationFinalize(writer) { try? (output as Data).write(to: target, options: .atomic) }
            }
        }
    }
}
