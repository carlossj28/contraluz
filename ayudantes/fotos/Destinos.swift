// País y posición aproximada (unos 1.100 m) de cada foto, para reconocer viajes.
import Foundation
import Photos

struct Entry: Decodable { let key: String }
struct Place: Encodable {
    let code: String
    var lat: Double? = nil
    var lon: Double? = nil
}

func places() throws {
    let source = Bundle.main.url(forResource: "mapa", withExtension: "json")!
    let map = WorldMap(areas: try JSONDecoder().decode([Area].self, from: Data(contentsOf: source)))
    let list = try JSONDecoder().decode([Entry].self, from: Data(contentsOf: depot.appendingPathComponent("lotes.json")))
    let keys = Set(list.map { $0.key })
    var output = [String: Place]()
    allPhotos().enumerateObjects { asset, _, _ in
        let key = digest(asset.localIdentifier)
        guard !asset.isHidden, keys.contains(key) else { return }
        if asset.mediaSubtypes.contains(.photoScreenshot) {
            output[key] = Place(code: "screen")
        } else if let location = asset.location, location.horizontalAccuracy >= 0 {
            let point = location.coordinate
            output[key] = Place(code: map.country(point.longitude, point.latitude),
                                lat: (point.latitude * 100).rounded() / 100, lon: (point.longitude * 100).rounded() / 100)
        } else {
            output[key] = Place(code: "unknown")
        }
    }
    try JSONEncoder().encode(output).write(to: depot.appendingPathComponent("destinos.json"), options: .atomic)
}
