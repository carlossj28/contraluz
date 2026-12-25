import Foundation
import Vision
// Uso: huella <revisión> foto.jpg... Una línea por foto: ruta, tabulador y vector Float32 en base64.
guard CommandLine.arguments.count > 2, let revision = Int(CommandLine.arguments[1]) else { exit(2) }
var failures = 0
for path in CommandLine.arguments.dropFirst(2) {
    autoreleasepool {
        let request = VNGenerateImageFeaturePrintRequest()
        request.revision = revision
        do {
            try analyze(path, [request])
            guard let print = request.results?.first as? VNFeaturePrintObservation, print.elementType == .float else {
                failures += 1
                return
            }
            FileHandle.standardOutput.write((path + "\t" + print.data.base64EncodedString() + "\n").data(using: .utf8)!)
        } catch {
            failures += 1
            FileHandle.standardError.write("\(error.localizedDescription)\n".data(using: .utf8)!)
        }
    }
}
exit(failures == 0 ? 0 : 1)
