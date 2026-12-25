// Contraluz Fotos: lo único que habla con la app Fotos. Solo lee: nunca modifica, borra ni envía nada.
// Uso: Contraluz Fotos <carpeta de datos> inventario | miniaturas <id>... | destinos | personas [elegir]
import AppKit
import Photos

let arguments = Array(CommandLine.arguments.dropFirst())
guard arguments.count >= 2 else { exit(2) }
let base = URL(fileURLWithPath: arguments[0], isDirectory: true)
let depot = base.appendingPathComponent("fototeca")
let order = arguments[1]
let details = Array(arguments.dropFirst(2))

func run(_ status: PHAuthorizationStatus) {
    DispatchQueue.global(qos: .userInitiated).async {
        let allowed = status == .authorized || status == .limited
        do {
            switch order {
            case "inventario": try inventory(status, allowed)
            case "miniaturas": if allowed { try previews(details) }
            case "destinos": if allowed { try places() }
            case "personas": try people(allowed, choose: details.contains("elegir"))
            default: exit(2)
            }
            exit(allowed ? 0 : 3)
        } catch { exit(1) }
    }
}

umask(0o077)
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let permission = PHPhotoLibrary.authorizationStatus(for: .readWrite)
if permission == .notDetermined {
    app.activate(ignoringOtherApps: true)
    PHPhotoLibrary.requestAuthorization(for: .readWrite, handler: run)
} else { run(permission) }
app.run()
