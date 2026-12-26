// The default app for source files. A file that Rex opens, such as after a click on a link, goes to
// the Zed of a Rex pane. Any other goes to the app that was the default before this one.
//
//   "Zed en Rex" --install [EXTENSION...]   become the default app, for all the extensions by default
//   "Zed en Rex" --uninstall                give the files back to their earlier apps
//   "Zed en Rex" --status                   list the default apps

import AppKit
import UniformTypeIdentifiers

let extensions = [
  "php", "twig", "neon", "md", "js", "jsx", "ts", "tsx", "vue", "json", "yaml", "xml", "xlf", "toml",
  "css", "scss", "py", "rb", "go", "rs", "lua", "dart", "swift", "kt", "java", "sql", "sh", "zsh",
  "txt", "ini", "conf",
]
let home = FileManager.default.homeDirectoryForCurrentUser
let earlierAppsFile = home.appending(path: ".local/share/zed-rex/earlier-apps.plist")

/// The path of the earlier default app of each type.
func earlierApps() -> [String: String] {
  guard let data = try? Data(contentsOf: earlierAppsFile) else { return [:] }
  return (try? PropertyListDecoder().decode([String: String].self, from: data)) ?? [:]
}

func types(of extensions: [String]) -> [UTType] {
  var seen = Set<UTType>()
  return extensions.compactMap { UTType(filenameExtension: $0) }.filter { seen.insert($0).inserted }
}

@MainActor func install(_ extensions: [String]) async throws {
  var apps = earlierApps()
  for type in types(of: extensions) {
    let app = NSWorkspace.shared.urlForApplication(toOpen: type)
    if app == Bundle.main.bundleURL { continue }
    apps[type.identifier] = app?.path
    try PropertyListEncoder().encode(apps).write(to: earlierAppsFile)
    do {
      try await NSWorkspace.shared.setDefaultApplication(at: Bundle.main.bundleURL, toOpen: type)
      print(type.identifier, "ok, was", app?.lastPathComponent ?? "none")
    } catch {
      print(type.identifier, "failed:", error.localizedDescription)
    }
  }
}

@MainActor func uninstall() async {
  for (identifier, app) in earlierApps() {
    guard let type = UTType(identifier),
      NSWorkspace.shared.urlForApplication(toOpen: type) == Bundle.main.bundleURL
    else { continue }
    do {
      try await NSWorkspace.shared.setDefaultApplication(at: URL(filePath: app), toOpen: type)
      print(identifier, "ok, now", app)
    } catch {
      print(identifier, "failed:", error.localizedDescription)
    }
  }
}

func status() {
  for type in types(of: extensions) {
    print(type.identifier, NSWorkspace.shared.urlForApplication(toOpen: type)?.lastPathComponent ?? "none")
  }
}

final class Delegate: NSObject, NSApplicationDelegate {
  func application(_ application: NSApplication, open urls: [URL]) {
    let fromRex = isFromRex()
    if let log = debugLog() {
      let line = "\(Date()) fromRex=\(fromRex) sender=\(senderDescription()) front=\(NSWorkspace.shared.frontmostApplication?.bundleIdentifier ?? "-") menu=\(NSWorkspace.shared.menuBarOwningApplication?.bundleIdentifier ?? "-") \(urls)\n"
      if let handle = FileHandle(forWritingAtPath: log) {
        handle.seekToEndOfFile(); handle.write(Data(line.utf8)); handle.closeFile()
      }
    }
    if fromRex { openInRex(urls) } else { openInEarlierApps(urls) }
  }

  func debugLog() -> String? {
    let file = home.appending(path: ".local/share/zed-rex/opener.log").path
    return FileManager.default.fileExists(atPath: file) ? file : nil
  }

  func sender() -> NSRunningApplication? {
    let event = NSAppleEventManager.shared().currentAppleEvent
    guard let pid = event?.attributeDescriptor(forKeyword: AEKeyword(keySenderPIDAttr))?.int32Value
    else { return nil }
    return NSRunningApplication(processIdentifier: pid)
  }

  func senderDescription() -> String {
    let event = NSAppleEventManager.shared().currentAppleEvent
    let pid = event?.attributeDescriptor(forKeyword: AEKeyword(keySenderPIDAttr))?.int32Value
    return "\(pid ?? -1):\(sender()?.bundleIdentifier ?? "-")"
  }

  func isFromRex() -> Bool {
    sender()?.bundleIdentifier == "com.superlogical.rex"
  }

  func openInRex(_ urls: [URL]) {
    let process = Process()
    process.executableURL = home.appending(path: ".local/bin/zed-rex-open")
    process.arguments = ["--focused"] + urls.map { url in
      // Such as #L12 or #L12-L20.
      let line = url.fragment.flatMap { $0.hasPrefix("L") ? $0.dropFirst().prefix(while: \.isNumber) : nil }
      return url.path + (line.map { ":" + $0 } ?? "")
    }
    process.terminationHandler = { _ in DispatchQueue.main.async { NSApp.terminate(nil) } }
    do { try process.run() } catch { openInEarlierApps(urls) }
  }

  func openInEarlierApps(_ urls: [URL]) {
    let apps = earlierApps()
    let group = DispatchGroup()
    for url in urls {
      let type = try? url.resourceValues(forKeys: [.contentTypeKey]).contentType
      let app = type.flatMap { apps[$0.identifier] } ?? "/Applications/Zed.app"
      group.enter()
      NSWorkspace.shared.open([url], withApplicationAt: URL(filePath: app), configuration: .init()) { _, error in
        if let error { NSLog("opening %@: %@", url.path, error.localizedDescription) }
        group.leave()
      }
    }
    group.notify(queue: .main) { NSApp.terminate(nil) }
  }
}

let arguments = CommandLine.arguments.dropFirst()
switch arguments.first {
case "--install":
  Task {
    try await install(arguments.count > 1 ? Array(arguments.dropFirst()) : extensions)
    exit(0)
  }
  dispatchMain()
case "--uninstall":
  Task {
    await uninstall()
    exit(0)
  }
  dispatchMain()
case "--status": status()
default:
  let delegate = Delegate()
  NSApplication.shared.delegate = delegate
  NSApplication.shared.run()
}
