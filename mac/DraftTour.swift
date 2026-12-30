// The Mac app: starts Studio in the background, shows it in a window of its own and stops it again.
import Cocoa
import WebKit

final class App: NSObject, NSApplicationDelegate, NSWindowDelegate, NSMenuItemValidation, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    let resources = Bundle.main.resourceURL!
    var window: NSWindow!
    var web: WKWebView!                                    // Studio
    let waiting = NSVisualEffectView()                     // covers it until Studio is ready, and after it stopped
    let status = NSTextField(wrappingLabelWithString: "")
    let again = NSButton(title: "Start again", target: nil, action: nil)
    var previews: [NSWindow] = []                          // tours and pictures that Studio opens
    var saving: [ObjectIdentifier: (part: URL, to: URL)] = [:]   // downloads on their way: where they are written, and the file they become
    var titles: [ObjectIdentifier: NSKeyValueObservation] = [:]
    var studio: Process?
    var keep: Pipe?                                        // Studio stops when this closes, also if the app crashes
    var address: URL?
    var shown: URL?                                        // the page of Studio that is on screen
    var projects: URL?                                     // the folder Studio keeps them in
    var job = ""                                           // the long task Studio is busy with
    var said = "", line = ""
    var file: URL?                                         // a project file that was double-clicked, until Studio knows it
    let logFile = FileManager.default.urls(for: .libraryDirectory, in: .userDomainMask)[0].appendingPathComponent("Logs/DraftTour.log")
    var log: FileHandle?                                   // what Studio says since its last start
    var asking = false, agreed = false, quitting = false
    #if CHECK
    var trying: URL?, asked: [[String]] = []
    #endif

    func applicationDidFinishLaunching(_ note: Notification) {
        #if CHECK
        trying = ProcessInfo.processInfo.environment["DRAFTTOUR_CHECK"].map { URL(fileURLWithPath: $0) }
        #endif
        makeMenu()
        makeWindow()
        start()
        #if CHECK
        listen()
        #endif
    }

    // MARK: Studio, the program behind the window

    func start() {
        address = nil
        said = ""
        line = ""
        job = ""
        show("Starting…")
        let process = Process(), output = Pipe(), input = Pipe()
        process.executableURL = resources.appendingPathComponent("python/bin/python3.13")
        process.arguments = ["-s", "-E", "-B", "-u", "build.py", "--studio", "--app"]
        process.currentDirectoryURL = resources.appendingPathComponent("program")
        var env = ProcessInfo.processInfo.environment
        let caches = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].appendingPathComponent("DraftTour")
        env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin"
        env["MPLCONFIGDIR"] = caches.path
        env["DRAFTTOUR_TRACE"] = resources.appendingPathComponent("trace").path
        env["DRAFTTOUR_CYCLES"] = resources.appendingPathComponent("cycles/cycles").path      // only on Apple silicon
        FileManager.default.createFile(atPath: logFile.path, contents: nil)
        log = try? FileHandle(forWritingTo: logFile)
        env["DRAFTTOUR_LOG"] = "~/Library/Logs/DraftTour.log"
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
            show("Studio could not start: \(error.localizedDescription)", button: "Try again")
        }
    }

    func heard(_ text: String) {
        try? log?.write(contentsOf: Data(text.utf8))
        said = String((said + text).suffix(4000))
        line += text
        while let end = line.firstIndex(of: "\n") {
            let one = String(line[..<end])
            line = String(line[line.index(after: end)...])
            if one.hasPrefix("Job: ") { job = String(one.dropFirst(5)) }
            if one.hasPrefix("Projects are kept in ") { projects = URL(fileURLWithPath: String(one.dropFirst(21))) }
            if address == nil, one.hasPrefix("Open http://127.0.0.1:"), let found = URL(string: String(one.dropFirst(5).prefix { $0 != " " })) {
                address = found
                if file == nil { web.load(URLRequest(url: found)) } else { offer() }
            }
            if one == "Offered", let address { web.load(URLRequest(url: address)) }    // the start screen shows what is in the file
        }
    }

    /// Project files that were double-clicked, or dropped on the app's icon. One at a time: the start screen asks about it.
    func application(_ application: NSApplication, open urls: [URL]) {
        guard let one = urls.first(where: { $0.isFileURL && !$0.path.contains("\n") }) else { return }
        file = one
        if address != nil { offer() }
        window?.makeKeyAndOrderFront(nil)
    }

    func offer() {
        guard let file, let keep else { return }
        self.file = nil
        try? keep.fileHandleForWriting.write(contentsOf: Data("Open \(file.path)\n".utf8))
    }

    func ended() {
        studio = nil
        address = nil
        job = ""
        if quitting { return NSApp.reply(toApplicationShouldTerminate: true) }
        let usual = ["Open http://", "Projects are kept in ", "127.0.0.1 - - ", "Job: "]
        let lines = said.split(separator: "\n").filter { line in !usual.contains { line.hasPrefix($0) } }.suffix(4).joined(separator: "\n")
        unsaved { unsaved in
            if unsaved == true {                           // the plan stays on screen, so that it can still be exported
                return self.ask("alert", "Studio stopped", "Your plan has changes that are not saved. Choose Export YAML to keep them, then close DraftTour and open it again.",
                                "OK", nil, in: self.window) { _ in }
            }
            self.show("Studio stopped. Your saved projects are safe.\n\(lines)", button: "Start again")
            self.window.makeKeyAndOrderFront(nil)
        }
    }

    @objc func retry() {
        if let address {
            show("Starting…")
            web.load(URLRequest(url: address))
        } else if studio == nil { start() }
    }

    func show(_ text: String, button: String? = nil) {
        status.stringValue = text
        again.title = button ?? ""
        again.isHidden = button == nil
        waiting.isHidden = false
    }

    // MARK: quitting, which asks only when something would be lost

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        let running = studio?.isRunning == true
        if quitting && running { return .terminateLater }
        // Logging out or shutting down must not wait for an answer.
        let shutdown = NSAppleEventManager.shared().currentAppleEvent?.attributeDescriptor(forKeyword: AEKeyword(kAEQuitReason)) != nil
        // The page has to say whether the plan is saved: quit again when that is known. A plan can be on screen after Studio stopped.
        if !agreed && !shutdown && (running || waiting.isHidden) {
            if !asking {
                asking = true
                unsaved { unsaved in
                    var lost: [String] = []
                    if unsaved == nil { lost.append("Studio is busy, so it cannot tell whether your plan is saved.") }
                    if unsaved == true { lost.append("Your plan has changes that are not saved.") }
                    if !self.job.isEmpty { lost.append("“\(self.job)” is still running and stops here.") }
                    let go = { self.asking = false; self.agreed = true; NSApp.terminate(nil) }
                    if lost.isEmpty { return go() }
                    self.ask("quit", "Quit DraftTour?", lost.joined(separator: "\n"), "Quit", "Cancel", in: self.window) { yes in
                        if yes { go() } else { self.asking = false }
                    }
                }
            }
            return .terminateCancel
        }
        guard running, let studio else { return .terminateNow }
        quitting = true
        show("Stopping…")
        try? keep?.fileHandleForWriting.close()
        DispatchQueue.global().asyncAfter(deadline: .now() + 8) { if studio.isRunning { kill(studio.processIdentifier, SIGKILL) } }
        return .terminateLater
    }

    /// Whether the plan on screen has changes that are not saved. nil: the page did not answer in time.
    func unsaved(_ then: @escaping (Bool?) -> Void) {
        guard waiting.isHidden else { return then(false) }  // no page of Studio is on screen
        var open = true
        let answer = { (value: Bool?) in if open { open = false; then(value) } }
        web.evaluateJavaScript("typeof unsavedWork==='function'&&unsavedWork()") { result, _ in answer(result as? Bool ?? false) }
        DispatchQueue.main.asyncAfter(deadline: .now() + 3) { answer(nil) }
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        if sender !== window { return true }
        NSApp.terminate(nil)                               // one window is the whole app
        return false
    }

    func windowWillClose(_ note: Notification) {
        previews.removeAll { $0 === note.object as? NSWindow }
        if let view = (note.object as? NSWindow)?.contentView as? WKWebView { titles[ObjectIdentifier(view)] = nil }
    }

    /// A window is called what its page is called.
    func name(_ view: WKWebView) {
        titles[ObjectIdentifier(view)] = view.observe(\.title, options: [.initial, .new]) { view, _ in
            view.window?.title = view.title.flatMap { $0.isEmpty ? nil : $0 } ?? "DraftTour"
        }
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows: Bool) -> Bool {
        window.makeKeyAndOrderFront(nil)
        return true
    }

    func applicationSupportsSecureRestorableState(_ app: NSApplication) -> Bool { true }

    // MARK: pages

    /// Studio's own pages and what they make stay in the app. Everything else belongs in the browser.
    func ours(_ url: URL) -> Bool {
        if ["blob", "about", "data"].contains(url.scheme) { return true }
        guard let studio = address ?? shown else { return false }  // shown: Studio stopped and its last page is still there
        return url.scheme == "http" && url.host == studio.host && url.port == studio.port
    }

    func outside(_ url: URL) {
        guard ["http", "https", "mailto"].contains(url.scheme) else { return }
        #if CHECK
        if trial("outside", url.absoluteString) != nil { return }
        #endif
        NSWorkspace.shared.open(url)
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { return decisionHandler(.cancel) }
        if action.shouldPerformDownload { return decisionHandler(.download) }
        let whole = action.targetFrame?.isMainFrame ?? true
        if !ours(url) {
            if whole { outside(url) }
            return decisionHandler(whole ? .cancel : .allow)
        }
        let page = { (url: URL) in url.absoluteString.split(separator: "#", maxSplits: 1, omittingEmptySubsequences: false)[0] }
        guard webView === web, whole, let now = shown, action.navigationType == .reload || page(now) != page(url) else { return decisionHandler(.allow) }
        unsaved { unsaved in                               // the web view shows no question of its own when a page is left
            if unsaved != true { return decisionHandler(.allow) }
            self.ask("leave", "Leave this plan?", "Its changes are not saved.", "Leave", "Stay", in: self.window) { decisionHandler($0 ? .allow : .cancel) }
        }
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse, decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        decisionHandler(response.canShowMIMEType ? .allow : .download)
    }

    func webView(_ webView: WKWebView, didCommit navigation: WKNavigation!) {
        if webView === web { shown = webView.url }         // its own url already names the next page while this one is still asked about
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        if webView === web, address != nil, !quitting { waiting.isHidden = true }
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        if webView === web, (error as NSError).code != NSURLErrorCancelled, studio != nil {
            show("Studio did not answer: \(error.localizedDescription)", button: "Try again")
        }
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        webView.reload()
    }

    /// A link that opens a new tab: a tour or a picture gets a window, a web address goes to the browser.
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        guard let url = action.request.url else { return nil }
        if !ours(url) {
            outside(url)
            return nil
        }
        let view = WKWebView(frame: .zero, configuration: configuration)
        view.navigationDelegate = self
        view.uiDelegate = self
        let frame = window.frame.insetBy(dx: 40, dy: 30).offsetBy(dx: 20, dy: -20)
        let preview = NSWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        preview.title = "DraftTour"
        preview.isReleasedWhenClosed = false
        preview.tabbingMode = .disallowed
        preview.delegate = self
        preview.contentView = view
        previews.append(preview)
        name(view)
        #if CHECK
        awake(view)
        #endif
        #if CHECK
        if trying != nil { preview.orderFrontRegardless(); return view }
        #endif
        preview.makeKeyAndOrderFront(nil)
        return view
    }

    func webViewDidClose(_ webView: WKWebView) {
        if webView !== web { webView.window?.close() }
    }

    // MARK: questions and files the pages ask for

    func ask(_ kind: String, _ title: String, _ text: String, _ yes: String, _ no: String?, in parent: NSWindow?, then: @escaping (Bool) -> Void) {
        #if CHECK
        if let answer = trial(kind, text.isEmpty ? title : title + " " + text) { return then(answer as? Bool ?? false) }
        #endif
        let alert = NSAlert()
        alert.messageText = title
        alert.informativeText = text
        alert.addButton(withTitle: yes)
        if let no { alert.addButton(withTitle: no) }
        if let parent, parent.isVisible {
            alert.beginSheetModal(for: parent) { then($0 == .alertFirstButtonReturn) }
        } else { then(alert.runModal() == .alertFirstButtonReturn) }
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        ask("alert", message, "", "OK", nil, in: webView.window) { _ in completionHandler() }
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        ask("confirm", message, "", "OK", "Cancel", in: webView.window, then: completionHandler)
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (String?) -> Void) {
        #if CHECK
        if let answer = trial("prompt", prompt) { return completionHandler(answer as? String) }
        #endif
        let alert = NSAlert(), field = NSTextField(string: defaultText ?? "")
        field.frame = NSRect(x: 0, y: 0, width: 300, height: 24)
        alert.messageText = prompt
        alert.accessoryView = field
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Cancel")
        alert.window.initialFirstResponder = field
        alert.beginSheetModal(for: webView.window ?? window) { completionHandler($0 == .alertFirstButtonReturn ? field.stringValue : nil) }
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        #if CHECK
        if let answer = trial("open", "") { return completionHandler((answer as? [String])?.map { URL(fileURLWithPath: $0) }) }
        #endif
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.canChooseFiles = true
        panel.beginSheetModal(for: webView.window ?? window) { completionHandler($0 == .OK ? panel.urls : nil) }
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) { download.delegate = self }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        let chosen = { (url: URL?) in
            guard let url else { return completionHandler(nil) }
            // Written beside it first: a file that is replaced stays until the new one is complete.
            let place = (try? FileManager.default.url(for: .itemReplacementDirectory, in: .userDomainMask, appropriateFor: url, create: true)) ?? FileManager.default.temporaryDirectory
            let part = place.appendingPathComponent(UUID().uuidString + "-" + url.lastPathComponent)
            self.saving[ObjectIdentifier(download)] = (part, url)
            completionHandler(part)
        }
        #if CHECK
        if let answer = trial("save", suggestedFilename) { return chosen((answer as? String).map { URL(fileURLWithPath: $0).appendingPathComponent(suggestedFilename) }) }
        #endif
        let panel = NSSavePanel()
        panel.nameFieldStringValue = suggestedFilename
        panel.canCreateDirectories = true
        panel.beginSheetModal(for: download.webView?.window ?? window) { chosen($0 == .OK ? panel.url : nil) }
    }

    func downloadDidFinish(_ download: WKDownload) {
        guard let (part, url) = saving.removeValue(forKey: ObjectIdentifier(download)) else { return }
        do {
            if FileManager.default.fileExists(atPath: url.path) { _ = try FileManager.default.replaceItemAt(url, withItemAt: part, options: .usingNewMetadataOnly) }
            else { try FileManager.default.moveItem(at: part, to: url) }
        } catch { return notSaved(part, url, error, download) }
        clear(part)
        DistributedNotificationCenter.default().post(name: .init("com.apple.DownloadFileFinished"), object: url.path)  // the Downloads folder in the Dock jumps
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        guard let (part, url) = saving.removeValue(forKey: ObjectIdentifier(download)) else { return }  // without a place it was cancelled
        notSaved(part, url, error, download)
    }

    /// Take away what is left of a download, with the folder made for it.
    func clear(_ part: URL) {
        try? FileManager.default.removeItem(at: part)
        let place = part.deletingLastPathComponent()
        if place.standardizedFileURL != FileManager.default.temporaryDirectory.standardizedFileURL { rmdir(place.path) }   // only when it is empty
    }

    func notSaved(_ part: URL, _ url: URL, _ error: Error, _ download: WKDownload) {
        clear(part)
        ask("alert", "“\(url.lastPathComponent)” could not be saved.", error.localizedDescription, "OK", nil, in: download.webView?.window ?? window) { _ in }
    }

    // MARK: the window and the menus

    func makeWindow() {
        let setup = WKWebViewConfiguration()
        setup.applicationNameForUserAgent = "DraftTour"
        setup.preferences.isElementFullscreenEnabled = true
        #if CHECK
        if trying != nil {
            setup.websiteDataStore = .nonPersistent()      // a trial leaves nothing behind
            setup.userContentController.addUserScript(WKUserScript(source: "window.pageErrors=[];addEventListener('error',e=>pageErrors.push(String(e.message)));addEventListener('unhandledrejection',e=>pageErrors.push(String(e.reason)));", injectionTime: .atDocumentStart, forMainFrameOnly: true))
        }
        #endif
        web = WKWebView(frame: .zero, configuration: setup)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.isInspectable = ProcessInfo.processInfo.environment["DRAFTTOUR_INSPECT"] != nil

        let icon = NSImageView(image: NSApp.applicationIconImage)
        let title = NSTextField(labelWithString: "DraftTour")
        title.font = .boldSystemFont(ofSize: 20)
        status.alignment = .center
        status.isSelectable = true
        status.preferredMaxLayoutWidth = 420
        again.target = self
        again.action = #selector(retry)
        again.keyEquivalent = "\r"
        again.controlSize = .large
        let stack = NSStackView(views: [icon, title, status, again])
        stack.orientation = .vertical
        stack.spacing = 12
        stack.translatesAutoresizingMaskIntoConstraints = false
        waiting.material = .windowBackground
        waiting.state = .active
        waiting.addSubview(stack)
        NSLayoutConstraint.activate([icon.widthAnchor.constraint(equalToConstant: 96), icon.heightAnchor.constraint(equalToConstant: 96),
                                     stack.widthAnchor.constraint(equalToConstant: 460),
                                     stack.centerXAnchor.constraint(equalTo: waiting.centerXAnchor), stack.centerYAnchor.constraint(equalTo: waiting.centerYAnchor)])

        let screen = NSScreen.main?.visibleFrame.size ?? NSSize(width: 1440, height: 900)
        let size = NSSize(width: min(1480, screen.width - 80), height: min(960, screen.height - 40))
        window = NSWindow(contentRect: NSRect(origin: .zero, size: size), styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        window.title = "DraftTour"
        window.isReleasedWhenClosed = false
        window.minSize = NSSize(width: 900, height: 600)
        window.tabbingMode = .disallowed
        window.delegate = self
        let root = NSView(frame: NSRect(origin: .zero, size: size))
        for view in [web!, waiting] {
            view.frame = root.bounds
            view.autoresizingMask = [.width, .height]
            root.addSubview(view)
        }
        window.contentView = root
        name(web)
        #if CHECK
        awake(web)
        #endif
        window.center()
        window.setFrameAutosaveName("Studio")             // opens where and as large as it was left
        #if CHECK
        if trying != nil { return window.orderFrontRegardless() }  // a trial does not take the keyboard away from the person
        #endif
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    /// The page in front: Studio, or a tour in a window of its own.
    var front: WKWebView { NSApp.keyWindow?.contentView as? WKWebView ?? web }

    func makeMenu() {
        let bar = NSMenu()
        func menu(_ title: String, _ items: [NSMenuItem]) {
            let one = NSMenu(title: title), holder = NSMenuItem()
            items.forEach(one.addItem)
            holder.submenu = one
            bar.addItem(holder)
            if title == "Window" { NSApp.windowsMenu = one }
            if title == "Help" { NSApp.helpMenu = one }
        }
        func item(_ title: String, _ action: Selector, _ key: String = "", _ keys: NSEvent.ModifierFlags = .command, mine: Bool = false) -> NSMenuItem {
            let one = NSMenuItem(title: title, action: action, keyEquivalent: key)
            one.keyEquivalentModifierMask = keys
            if mine { one.target = self }
            return one
        }
        menu("DraftTour", [item("About DraftTour", #selector(NSApplication.orderFrontStandardAboutPanel(_:))), .separator(),
                           item("Hide DraftTour", #selector(NSApplication.hide(_:)), "h"),
                           item("Hide Others", #selector(NSApplication.hideOtherApplications(_:)), "h", [.command, .option]),
                           item("Show All", #selector(NSApplication.unhideAllApplications(_:))), .separator(),
                           item("Quit DraftTour", #selector(NSApplication.terminate(_:)), "q")])
        menu("File", [item("Projects", #selector(home), "p", [.command, .shift], mine: true),
                      item("Show Projects in Finder", #selector(showProjects), mine: true),
                      item("Open in Browser", #selector(inBrowser), mine: true), .separator(),
                      item("Close Window", #selector(NSWindow.performClose(_:)), "w")])
        menu("Edit", [item("Undo", #selector(undoStep), "z", mine: true), item("Redo", #selector(redoStep), "z", [.command, .shift], mine: true), .separator(),
                      item("Cut", #selector(NSText.cut(_:)), "x"), item("Copy", #selector(NSText.copy(_:)), "c"), item("Paste", #selector(NSText.paste(_:)), "v"),
                      item("Select All", #selector(NSText.selectAll(_:)), "a")])
        menu("View", [item("Reload", #selector(reload), "r", mine: true), .separator(),
                      item("Actual Size", #selector(zoomNone), "0", mine: true), item("Zoom In", #selector(zoomIn), "+", mine: true),
                      item("Zoom Out", #selector(zoomOut), "-", mine: true), .separator(),
                      item("Enter Full Screen", #selector(NSWindow.toggleFullScreen(_:)), "f", [.command, .control])])
        menu("Window", [item("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"), item("Zoom", #selector(NSWindow.performZoom(_:)))])
        menu("Help", [item("DraftTour Help", #selector(help), mine: true), item("Show Log", #selector(showLog), mine: true)])
        NSApp.mainMenu = bar
    }

    func validateMenuItem(_ item: NSMenuItem) -> Bool {
        switch item.action {
        case #selector(showProjects): return projects != nil
        case #selector(help), #selector(showLog): return true
        case #selector(home), #selector(inBrowser): return address != nil && waiting.isHidden
        default: return address != nil && waiting.isHidden || front !== web
        }
    }

    @objc func home() {
        if let address { web.load(URLRequest(url: address)) }
        window.makeKeyAndOrderFront(nil)
    }

    @objc func showProjects() {
        guard var folder = projects else { return }
        if !FileManager.default.fileExists(atPath: folder.path) { folder.deleteLastPathComponent() }  // made with the first project
        NSWorkspace.shared.open(folder)
    }

    @objc func inBrowser() {
        guard let address, var page = URLComponents(url: web.url ?? address, resolvingAgainstBaseURL: false) else { return }
        page.query = address.query                         // the key: the browser has not been let in yet
        if let url = page.url { NSWorkspace.shared.open(url) }
    }

    @objc func reload() { front.reload() }
    @objc func zoomNone() { front.pageZoom = 1 }
    @objc func zoomIn() { front.pageZoom = min(3, front.pageZoom * 1.1) }
    @objc func zoomOut() { front.pageZoom = max(0.5, front.pageZoom / 1.1) }
    @objc func undoStep() { step("undo") }
    @objc func redoStep() { step("redo") }

    /// Undo and Redo of the menu: the plan's own steps, or the text being typed.
    func step(_ which: String) {
        let view = front
        let script = "(()=>{const e=document.activeElement,b=document.getElementById('\(which)');" +
            "if(!b||b.disabled||e&&(e.isContentEditable||/^(INPUT|TEXTAREA)$/.test(e.tagName)))return false;b.click();return true})()"
        view.evaluateJavaScript(script) { done, _ in
            if done as? Bool == true { return }
            if which == "undo" { view.undoManager?.undo() } else { view.undoManager?.redo() }
        }
    }

    @objc func help() { outside(URL(string: "https://github.com/orcamedia/drafttour#readme")!) }
    @objc func showLog() { NSWorkspace.shared.open(logFile) }
}

#if CHECK
// For tests/app_window.py, which tries the real window. Only mac/build.sh … check builds this in.
// Commands arrive as the file "in" of the folder DRAFTTOUR_CHECK names, answers leave as "out", and questions are answered from "answers.json".
extension App {
    /// The answer to a question that a person would get. nil: this is no trial, so ask the person.
    func trial(_ kind: String, _ text: String) -> Any? {
        guard let trying else { return nil }
        asked.append([kind, text])
        let answers = (try? JSONSerialization.jsonObject(with: Data(contentsOf: trying.appendingPathComponent("answers.json")))) as? [String: Any]
        return answers?[kind] ?? false
    }

    /// A page sleeps while its window is behind others, which is where a trial's window usually is.
    func awake(_ view: WKWebView) {
        let stay = Selector(("_setWindowOcclusionDetectionEnabled:"))
        if trying != nil, view.responds(to: stay) { view.perform(stay, with: nil) }
    }

    func listen() {
        guard let trying else { return }
        let timer = Timer(timeInterval: 0.1, repeats: true) { _ in
            let file = trying.appendingPathComponent("in")
            guard let text = try? String(contentsOf: file, encoding: .utf8) else { return }
            try? FileManager.default.removeItem(at: file)
            self.command(text) { answer in
                let data = (try? JSONSerialization.data(withJSONObject: answer, options: [.fragmentsAllowed])) ?? Data("null".utf8)
                try? data.write(to: trying.appendingPathComponent("out"), options: .atomic)
            }
        }
        RunLoop.main.add(timer, forMode: .common)
    }

    func command(_ text: String, then: @escaping (Any) -> Void) {
        let parts = text.split(separator: "\n", maxSplits: 1, omittingEmptySubsequences: false).map(String.init)
        let word = parts[0], rest = parts.count > 1 ? parts[1] : ""
        let view = word.hasSuffix("2") ? previews.last?.contentView as? WKWebView : web
        switch word {
        case "state":
            let state: [String: Any] = [
                "waiting": !waiting.isHidden, "status": status.stringValue, "button": again.isHidden ? "" : again.title, "url": web.url?.absoluteString ?? "",
                "title": window.title, "job": job, "asked": asked, "running": studio?.isRunning == true, "pid": Int(studio?.processIdentifier ?? 0),
                "projects": projects?.path ?? "", "size": [Int(window.frame.width), Int(window.frame.height)],
                "previews": previews.map { [$0.title, ($0.contentView as? WKWebView)?.url?.absoluteString ?? ""] }]
            then(state)
        case "js", "js2":
            guard let view else { return then(["error": "no such window"]) }
            var open = true                                 // a page that leaves in the middle may never answer
            let once = { (value: Any) in if open { open = false; then(value) } }
            DispatchQueue.main.asyncAfter(deadline: .now() + 10) { once(["error": "the page gave no answer"]) }
            view.callAsyncJavaScript(rest, arguments: [:], in: nil, in: .page) { result in
                switch result {
                case .success(let value): once(JSONSerialization.isValidJSONObject([value]) ? value : String(describing: value))
                case .failure(let error): once(["error": (error as NSError).userInfo["WKJavaScriptExceptionMessage"] as? String ?? error.localizedDescription])
                }
            }
        case "shot", "shot2":
            guard let view else { return then(["error": "no such window"]) }
            let save = { (image: NSImage?) in
                let png = image?.tiffRepresentation.flatMap { NSBitmapImageRep(data: $0) }?.representation(using: .png, properties: [:])
                then((try? png?.write(to: URL(fileURLWithPath: rest))) != nil)
            }
            if word == "shot", !waiting.isHidden, let root = window.contentView, let picture = root.bitmapImageRepForCachingDisplay(in: root.bounds) {
                root.cacheDisplay(in: root.bounds, to: picture)
                let image = NSImage(size: root.bounds.size)
                image.addRepresentation(picture)
                save(image)
            } else { view.takeSnapshot(with: nil) { image, _ in save(image) } }
        case "menu":
            for top in NSApp.mainMenu?.items ?? [] {
                top.submenu?.update()
                if let item = top.submenu?.items.first(where: { $0.title == rest }), let action = item.action {
                    if item.target != nil, !validateMenuItem(item) { return then("disabled") }
                    return then(NSApp.sendAction(action, to: item.target, from: item) ? "done" : "nobody took it")
                }
            }
            then("missing")
        case "key":                                          // "z command shift": the way a keystroke reaches the page and the menus
            let words = rest.split(separator: " ").map(String.init)
            var flags: NSEvent.ModifierFlags = []
            for (name, flag) in [("command", NSEvent.ModifierFlags.command), ("shift", .shift), ("option", .option), ("control", .control)] where words.contains(name) { flags.insert(flag) }
            window.makeKey()
            window.makeFirstResponder(web)
            for kind in [NSEvent.EventType.keyDown, .keyUp] {
                if let event = NSEvent.keyEvent(with: kind, location: .zero, modifierFlags: flags, timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: window.windowNumber,
                                                context: nil, characters: words[0], charactersIgnoringModifiers: flags.contains(.shift) ? words[0].uppercased() : words[0], isARepeat: false, keyCode: UInt16(words.last ?? "") ?? 0) { NSApp.sendEvent(event) }
            }
            then("sent")
        case "file":
            application(NSApp, open: [URL(fileURLWithPath: rest)])
            then("opened")
        case "again":
            again.performClick(nil)
            then("pressed")
        case "close":
            (rest == "2" ? previews.last : window)?.performClose(nil)
            then("asked to close")
        default:
            then(["error": "unknown command"])
        }
    }
}
#endif

let delegate = App()
NSApplication.shared.delegate = delegate
NSApp.setActivationPolicy(.regular)
NSApp.run()
