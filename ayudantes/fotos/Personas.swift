// Qué personas ha agrupado Fotos en cada imagen. PhotoKit no lo cuenta: se lee su base de datos en modo de solo lectura.
import AppKit
import Photos
import SQLite3

struct Item: Decodable { let id: String; let key: String }
struct Face: Encodable { let person: String; let name: String; let x: Double; let y: Double; let size: Double }

/// Deja en rostros/importacion.json cómo ha ido: ok, denied, permission, unavailable, schema, empty, busy o error.
func people(_ allowed: Bool, choose: Bool) throws {
    var result = "denied"
    do {
        if allowed {
            let folder = FileManager.default.urls(for: .picturesDirectory, in: .userDomainMask)[0]
            result = try usual(in: folder).map(read) ?? "unavailable"
            if result != "ok", choose, let chosen = ask(from: folder) { result = try read(chosen) }
        }
    } catch { result = "error" }
    try save(["status": result], "importacion.json")
}

/// La fototeca de siempre. Su nombre cambia con el idioma del Mac: si hay varias, tiene que elegirla la persona.
func usual(in folder: URL) -> URL? {
    let found = ((try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? [])
        .filter { $0.pathExtension == "photoslibrary" }
    return found.first { $0.lastPathComponent == "Photos Library.photoslibrary" } ?? (found.count == 1 ? found[0] : nil)
}

func ask(from folder: URL) -> URL? {
    let chosen: URL? = DispatchQueue.main.sync {
        let dialog = NSOpenPanel()
        dialog.directoryURL = folder
        dialog.canChooseFiles = true
        dialog.canChooseDirectories = false
        dialog.allowsMultipleSelection = false
        dialog.message = "Elige tu fototeca de Fotos (.photoslibrary) para leer sus grupos de personas. No se modifica nada."
        dialog.prompt = "Leer personas"
        NSApp.activate(ignoringOtherApps: true)
        return dialog.runModal() == .OK ? dialog.url : nil
    }
    return chosen?.pathExtension == "photoslibrary" ? chosen : nil
}

func save<T: Encodable>(_ value: T, _ name: String) throws {
    let folder = base.appendingPathComponent("rostros")
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    try JSONEncoder().encode(value).write(to: folder.appendingPathComponent(name), options: .atomic)
}

func read(_ library: URL) throws -> String {
    var visible = Set<String>()
    allPhotos().enumerateObjects { asset, _, _ in if !asset.isHidden { visible.insert(asset.localIdentifier) } }
    var keys = [String: String]()
    for item in try JSONDecoder().decode([Item].self, from: Data(contentsOf: depot.appendingPathComponent("lotes.json")))
    where visible.contains(item.id) {
        keys[String(item.id.prefix(36)).uppercased()] = item.key
    }
    var database: OpaquePointer?
    defer { sqlite3_close(database) }
    let file = library.appendingPathComponent("database/Photos.sqlite").path
    guard sqlite3_open_v2(file, &database, SQLITE_OPEN_READONLY, nil) == SQLITE_OK else { return "permission" }
    sqlite3_busy_timeout(database, 2500)

    func rows(_ sql: String, _ each: (OpaquePointer) -> Void) -> Int32 {
        var statement: OpaquePointer?
        defer { sqlite3_finalize(statement) }
        let prepared = sqlite3_prepare_v2(database, sql, -1, &statement, nil)
        guard prepared == SQLITE_OK, let statement else { return prepared }
        var state = sqlite3_step(statement)
        while state == SQLITE_ROW {
            each(statement)
            state = sqlite3_step(statement)
        }
        return state
    }
    func text(_ row: OpaquePointer, _ column: Int32) -> String {
        sqlite3_column_text(row, column).map { String(cString: $0) } ?? ""
    }
    func columns(_ table: String) -> Set<String> {
        var names = Set<String>()
        _ = rows("PRAGMA table_info(\(table))") { names.insert(text($0, 1)) }
        return names
    }
    func filled(_ column: String) -> Int {
        var total = 0
        _ = rows("SELECT COUNT(*) FROM ZDETECTEDFACE WHERE \(column) IS NOT NULL") { total = Int(sqlite3_column_int64($0, 0)) }
        return total
    }
    let face = columns("ZDETECTEDFACE"), person = columns("ZPERSON")
    if face.isEmpty || person.isEmpty { return "unavailable" }
    // Los nombres de estas columnas cambian entre versiones de macOS: se usa la que esté rellena.
    let names = ["ZFULLNAME", "ZDISPLAYNAME", "ZNAME", "ZSHORTNAME"].filter(person.contains).map { "NULLIF(TRIM(p.\($0)),'')" }
    guard let toPerson = ["ZPERSONFORFACE", "ZPERSON"].filter(face.contains).max(by: { filled($0) < filled($1) }),
          let toAsset = ["ZASSETFORFACE", "ZASSET"].filter(face.contains).max(by: { filled($0) < filled($1) }),
          !names.isEmpty else { return "schema" }
    var sql = """
    SELECT a.ZUUID, CAST(p.Z_PK AS TEXT), COALESCE(\(names.joined(separator: ",")),''), f.ZCENTERX, f.ZCENTERY, f.ZSIZE
    FROM ZDETECTEDFACE f JOIN ZASSET a ON a.Z_PK=f.\(toAsset) JOIN ZPERSON p ON p.Z_PK=f.\(toPerson)
    WHERE a.ZTRASHEDSTATE=0 AND COALESCE(a.ZHIDDEN,0)=0
    """
    for flag in ["ZHIDDEN", "ZISINTRASH"] where face.contains(flag) { sql += " AND COALESCE(f.\(flag),0)=0" }
    if face.contains("ZDETECTIONTYPE") { sql += " AND COALESCE(f.ZDETECTIONTYPE,1) IN (0,1)" }
    var output = [String: [Face]]()
    let state = rows(sql) { row in
        guard let key = keys[text(row, 0).uppercased()], !text(row, 1).isEmpty else { return }
        output[key, default: []].append(Face(
            person: digest(library.path + "|" + text(row, 1)), name: text(row, 2).trimmingCharacters(in: .whitespacesAndNewlines),
            x: sqlite3_column_double(row, 3), y: sqlite3_column_double(row, 4), size: sqlite3_column_double(row, 5)))
    }
    guard state == SQLITE_DONE else { return state == SQLITE_BUSY || state == SQLITE_LOCKED ? "busy" : "schema" }
    if output.isEmpty { return "empty" }
    try save(output, "apple.json")
    return "ok"
}
