// En qué país cae un punto, con un mapa incluido en la app: ninguna coordenada sale del Mac.
import Foundation

struct Area: Decodable {
    let code: String
    let bbox: [Double]  // oeste, sur, este, norte
    let ring: [[Double]]

    func contains(_ x: Double, _ y: Double) -> Bool {
        guard bbox[0] <= x, bbox[1] <= y, bbox[2] >= x, bbox[3] >= y else { return false }
        var inside = false
        var last = ring.last!
        for point in ring {
            if (point[1] > y) != (last[1] > y), x < (last[0] - point[0]) * (y - point[1]) / (last[1] - point[1]) + point[0] {
                inside.toggle()
            }
            last = point
        }
        return inside
    }

    /// Distancia en grados de latitud hasta el borde. nil si está más lejos de `limit`.
    func distance(_ x: Double, _ y: Double, limit: Double) -> Double? {
        let narrow = cos(y * .pi / 180)
        guard bbox[0] - limit / narrow <= x, bbox[1] - limit <= y, bbox[2] + limit / narrow >= x, bbox[3] + limit >= y else { return nil }
        var best = limit
        var last = ring.last!
        for point in ring {
            let (ax, ay) = ((last[0] - x) * narrow, last[1] - y)
            let (dx, dy) = ((point[0] - last[0]) * narrow, point[1] - last[1])
            let along = max(0, min(1, -(ax * dx + ay * dy) / max(dx * dx + dy * dy, 1e-18)))
            best = min(best, hypot(ax + along * dx, ay + along * dy))
            last = point
        }
        return best < limit ? best : nil
    }
}

struct WorldMap {
    let areas: [Area]
    static let coast = 1 / 111.2  // Un kilómetro: el mapa está simplificado y una playa no es mar abierto.

    func country(_ x: Double, _ y: Double) -> String {
        if let found = areas.first(where: { $0.contains(x, y) }) { return found.code }
        let near = areas.compactMap { area in area.distance(x, y, limit: Self.coast).map { (area.code, $0) } }
        return near.min { $0.1 < $1.1 }?.0 ?? "water"
    }
}
