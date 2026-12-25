// Prueba del lector de personas y del mapa con una fototeca inventada: sustituye a PhotoKit, que necesita permiso.
import Foundation

struct Foto { let localIdentifier: String; let isHidden: Bool }
struct Fotos {
    let list: [Foto]
    func enumerateObjects(_ each: (Foto, Int, Bool) -> Void) { for (n, photo) in list.enumerated() { each(photo, n, false) } }
}
let base = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
let depot = base.appendingPathComponent("fototeca")
func allPhotos() -> Fotos {
    Fotos(list: try! String(contentsOf: base.appendingPathComponent("fotos.txt"), encoding: .utf8).split(separator: "\n").map {
        Foto(localIdentifier: String($0.dropFirst()), isHidden: $0.hasPrefix("-"))
    })
}
func digest(_ text: String) -> String { "grupo " + text.split(separator: "|").last! }

@main struct Prueba {
    static func main() throws {
        if CommandLine.arguments[2] == "mapa" {
            let map = WorldMap(areas: try JSONDecoder().decode([Area].self, from: Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[3]))))
            for pair in CommandLine.arguments.dropFirst(4) {
                let point = pair.split(separator: ",").map { Double($0)! }
                print(map.country(point[1], point[0]))
            }
        } else {
            print(try read(URL(fileURLWithPath: CommandLine.arguments[2])))
        }
    }
}
