import Foundation
import Vision
// Uso: cuerpos foto.jpg... Una línea por foto: ruta, cuerpos, medios cuerpos y caras que se ven. No guarda ni envía nada.
// Con --cajas delante: ruta y, por cada cuerpo (c) o medio cuerpo (m), seguridad, x, y, ancho y alto, de 0 a 1 y desde abajo.
let boxes = CommandLine.arguments.dropFirst().first == "--cajas"
let paths = CommandLine.arguments.dropFirst(boxes ? 2 : 1)
guard !paths.isEmpty else { exit(2) }
var failures = 0
for path in paths {
    autoreleasepool {
        let bodies = VNDetectHumanRectanglesRequest()
        bodies.upperBodyOnly = false
        let halves = VNDetectHumanRectanglesRequest()
        halves.upperBodyOnly = true
        let faces = VNDetectFaceRectanglesRequest()
        do {
            try analyze(path, boxes ? [bodies, halves] : [bodies, halves, faces])
            if boxes {
                let found = [("c", bodies.results), ("m", halves.results)].flatMap { (kind, seen) in
                    (seen ?? []).map { o -> String in
                        let b = o.boundingBox
                        return String(format: "%@ %.3f %.4f %.4f %.4f %.4f", kind, o.confidence, b.minX, b.minY, b.width, b.height)
                    }
                }
                FileHandle.standardOutput.write(([path] + found).joined(separator: "\t").appending("\n").data(using: .utf8)!)
                return
            }
            let counts = [bodies.results, halves.results, faces.results].map { (found: [VNDetectedObjectObservation]?) in
                String((found ?? []).filter { $0.confidence >= 0.5 }.count)
            }
            FileHandle.standardOutput.write(([path] + counts).joined(separator: "\t").appending("\n").data(using: .utf8)!)
        } catch {
            failures += 1
            FileHandle.standardError.write("\(error.localizedDescription)\n".data(using: .utf8)!)
        }
    }
}
exit(failures == 0 ? 0 : 1)
