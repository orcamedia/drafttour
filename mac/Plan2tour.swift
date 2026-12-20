// The Mac app: starts Studio in the background, opens it in the browser and stops it again.
import Cocoa

final class App: NSObject, NSApplicationDelegate {
    let resources = Bundle.main.resourceURL!
    var window: NSWindow!
    let status = NSTextField(wrappingLabelWithString: "")
    let open = NSButton(title: "Open Studio", target: nil, action: nil)
    var studio: Process?
    var keep: Pipe?                                        // Studio stops when this closes, also if the app crashes
    var address: URL?
    var said = ""
    let logFile = FileManager.default.urls(for: .libraryDirectory, in: .userDomainMask)[0].appendingPathComponent("Logs/Plan2tour.log")
    var log: FileHandle?                                   // what Studio says since its last start
    var quitting = false

    func applicationDidFinishLaunching(_ note: Notification) {
        makeMenu()
        makeWindow()
        start()
    }

    func start() {
        address = nil
        said = ""
        show("Starting…", button: "Open Studio", enabled: false)
        let process = Process(), output = Pipe(), input = Pipe()
        process.executableURL = resources.appendingPathComponent("python/bin/python3.13")
        process.arguments = ["-s", "-E", "-B", "-u", "build.py", "--studio", "--app"]
        process.currentDirectoryURL = resources.appendingPathComponent("program")
        var env = ProcessInfo.processInfo.environment
        let caches = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].appendingPathComponent("Plan2tour")
        env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin"
        env["MPLCONFIGDIR"] = caches.path
        env["PLAN2TOUR_TRACE"] = resources.appendingPathComponent("trace").path
        FileManager.default.createFile(atPath: logFile.path, contents: nil)
        log = try? FileHandle(forWritingTo: logFile)
        env["PLAN2TOUR_LOG"] = "~/Library/Logs/Plan2tour.log"
        env["NODE"] = resources.appendingPathComponent("node").path
        process.environment = env
        process.standardOutput = output
        process.standardError = output
        process.standardInput = input
        output.fileHandleForReading.readabilityHandler = { handle in
            let data = handle.availableData
            if data.isEmpty { handle.readabilityHandler = nil; return }
            let text = String(decoding: data, as: UTF8.self)
            DispatchQueue.main.async { if self.studio === process { self.heard(text) } }
        }
        process.terminationHandler = { _ in                // also while the app waits to quit, when the main queue may stand still
            RunLoop.main.perform(inModes: [.common, .modalPanel]) { if self.studio === process { self.ended() } }
            CFRunLoopWakeUp(CFRunLoopGetMain())
        }
        studio = process
        keep = input
        do { try process.run() } catch {
            studio = nil
            show("Studio could not start: \(error.localizedDescription)", button: "Try again", enabled: true)
        }
    }

    func heard(_ text: String) {
        try? log?.write(contentsOf: Data(text.utf8))
        said = String((said + text).suffix(4000))
        guard address == nil, let found = said.range(of: #"Open http://127\.0\.0\.1:\d+/ "#, options: .regularExpression) else { return }
        address = URL(string: said[found].dropFirst(5).trimmingCharacters(in: .whitespaces))
        show("Studio is running in your browser. Keep this app open while you work.", button: "Open Studio", enabled: true)
        openStudio()
    }

    func ended() {
        studio = nil
        address = nil
        if quitting { return NSApp.reply(toApplicationShouldTerminate: true) }
        let usual = ["Open http://", "Projects are kept in ", "127.0.0.1 - - "]
        let lines = said.split(separator: "\n").filter { line in !usual.contains { line.hasPrefix($0) } }.suffix(4).joined(separator: "\n")
        show("Studio stopped. Your saved projects are safe.\n\(lines)", button: "Start again", enabled: true)
        window.makeKeyAndOrderFront(nil)
    }

    @objc func openStudio() {
        if let address { NSWorkspace.shared.open(address) } else if studio == nil { start() }
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard let studio, studio.isRunning else { return .terminateNow }
        if quitting { return .terminateLater }
        let asked = UserDefaults.standard.bool(forKey: "quitWithoutAsking")
        // Logging out or shutting down must not wait for an answer.
        let shutdown = NSAppleEventManager.shared().currentAppleEvent?.attributeDescriptor(forKeyword: AEKeyword(kAEQuitReason)) != nil
        if !asked && !shutdown {
            let alert = NSAlert()
            alert.messageText = "Quit Plan2tour?"
            alert.informativeText = "Save your plan in the browser first. Pages that are still open cannot save after this, and pictures or light in progress stop."
            alert.addButton(withTitle: "Quit")
            alert.addButton(withTitle: "Cancel")
            alert.showsSuppressionButton = true
            NSApp.activate(ignoringOtherApps: true)
            if alert.runModal() != .alertFirstButtonReturn { return .terminateCancel }
            if alert.suppressionButton?.state == .on { UserDefaults.standard.set(true, forKey: "quitWithoutAsking") }
            if !studio.isRunning { return .terminateNow }  // it stopped while the question was open
        }
        quitting = true
        show("Stopping…", button: "Open Studio", enabled: false)
        try? keep?.fileHandleForWriting.close()
        DispatchQueue.global().asyncAfter(deadline: .now() + 8) { if studio.isRunning { kill(studio.processIdentifier, SIGKILL) } }
        return .terminateLater
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows: Bool) -> Bool {
        window.makeKeyAndOrderFront(nil)
        return true
    }

    func applicationSupportsSecureRestorableState(_ app: NSApplication) -> Bool { true }

    func show(_ text: String, button: String, enabled: Bool) {
        status.stringValue = text
        open.title = button
        open.isEnabled = enabled
    }

    func makeWindow() {
        let icon = NSImageView(image: NSApp.applicationIconImage)
        let title = NSTextField(labelWithString: "Plan2tour")
        title.font = .boldSystemFont(ofSize: 20)
        status.alignment = .center
        status.isSelectable = true
        status.preferredMaxLayoutWidth = 320
        open.target = self
        open.action = #selector(openStudio)
        open.keyEquivalent = "\r"
        open.controlSize = .large
        let stack = NSStackView(views: [icon, title, status, open])
        stack.orientation = .vertical
        stack.spacing = 12
        stack.edgeInsets = NSEdgeInsets(top: 20, left: 30, bottom: 24, right: 30)
        NSLayoutConstraint.activate([icon.widthAnchor.constraint(equalToConstant: 80), icon.heightAnchor.constraint(equalToConstant: 80),
                                     stack.widthAnchor.constraint(equalToConstant: 380)])
        window = NSWindow(contentRect: .zero, styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
        window.title = "Plan2tour"
        window.isReleasedWhenClosed = false
        window.contentView = stack
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func makeMenu() {
        let bar = NSMenu(), app = NSMenu(), edit = NSMenu(title: "Edit"), win = NSMenu(title: "Window")
        app.addItem(withTitle: "About Plan2tour", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        app.addItem(.separator())
        app.addItem(withTitle: "Open Studio", action: #selector(openStudio), keyEquivalent: "o").target = self
        app.addItem(.separator())
        app.addItem(withTitle: "Hide Plan2tour", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        app.addItem(withTitle: "Quit Plan2tour", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        win.addItem(withTitle: "Close", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        for menu in [app, edit, win] {
            let item = NSMenuItem()
            item.submenu = menu
            bar.addItem(item)
        }
        NSApp.mainMenu = bar
    }
}

let delegate = App()
NSApplication.shared.delegate = delegate
NSApp.setActivationPolicy(.regular)
NSApp.run()
