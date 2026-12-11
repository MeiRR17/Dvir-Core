import AppKit
import WebKit

// One local dashboard, three entry points. Starts the bundled gateway only on explicit request.
final class WorkflowApp: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    private let dashboard = URL(string: "http://127.0.0.1:18766/")!
    private var statusItem: NSStatusItem!
    private var window: NSWindow!
    private var web: WKWebView!
    private var stateItem: NSMenuItem!
    private var progressItem: NSMenuItem!
    private var evidenceItem: NSMenuItem!
    private var requestGeneration = 0
    private var timer: Timer?
    private var startingGateway = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        let appMenu = NSMenu()
        let root = NSMenuItem()
        root.submenu = NSMenu()
        root.submenu?.addItem(withTitle: "Quit Dvir Workflow", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appMenu.addItem(root)
        NSApp.mainMenu = appMenu

        let configuration = WKWebViewConfiguration()
        configuration.websiteDataStore = .nonPersistent()
        web = WKWebView(frame: .zero, configuration: configuration)
        web.navigationDelegate = self
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1280, height: 820),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "Dvir Workflow"
        window.minSize = NSSize(width: 700, height: 460)
        window.isReleasedWhenClosed = false
        window.contentView = web
        window.center()

        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.button?.title = "Dvir"
        statusItem.button?.toolTip = "Dvir Workflow"
        let menu = NSMenu()
        stateItem = NSMenuItem(title: "Checking local server…", action: nil, keyEquivalent: "")
        stateItem.isEnabled = false
        menu.addItem(stateItem)
        progressItem = NSMenuItem(title: "Workflow summary unavailable", action: nil, keyEquivalent: "")
        evidenceItem = NSMenuItem(title: "Evidence unavailable", action: nil, keyEquivalent: "")
        menu.addItem(progressItem)
        menu.addItem(evidenceItem)
        menu.addItem(.separator())
        add("Open Dvir Workflow", #selector(showDashboard), to: menu)
        add("Open in browser", #selector(openBrowser), to: menu)
        add("Refresh connection", #selector(refreshDashboard), to: menu)
        add("Start local gateway", #selector(startGateway), to: menu)
        menu.addItem(.separator())
        add("Quit application", #selector(NSApplication.terminate(_:)), to: menu, target: NSApp)
        statusItem.menu = menu
        timer = Timer.scheduledTimer(withTimeInterval: 15, repeats: true) { [weak self] _ in
            self?.checkServer()
        }
        showDashboard()
        checkServer()
    }

    private func add(_ title: String, _ action: Selector, to menu: NSMenu, target: AnyObject? = nil) {
        let item = NSMenuItem(title: title, action: action, keyEquivalent: "")
        item.target = target ?? self
        menu.addItem(item)
    }

    @objc private func showDashboard() {
        if web.url == nil { web.load(URLRequest(url: dashboard)) }
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    @objc private func openBrowser() {
        NSWorkspace.shared.open(dashboard)
    }

    @objc private func refreshDashboard() {
        web.load(URLRequest(url: dashboard, cachePolicy: .reloadIgnoringLocalCacheData))
        checkServer()
    }

    @objc private func startGateway() {
        guard !startingGateway else { return }
        guard let script = Bundle.main.resourceURL?.appendingPathComponent("gateway/workflow_lifecycle.py"),
              FileManager.default.isReadableFile(atPath: script.path) else {
            presentGatewayError("Bundled gateway is missing. Rebuild the app.")
            return
        }
        let alert = NSAlert()
        alert.messageText = "Start the shared local gateway?"
        alert.informativeText = "Uses the existing private Dvir Workflow state. It will not stop an existing server, launch agents, or enable paid usage."
        alert.addButton(withTitle: "Start")
        alert.addButton(withTitle: "Cancel")
        guard alert.runModal() == .alertFirstButtonReturn else { return }
        startingGateway = true
        stateItem.title = "Starting local gateway…"
        let home = FileManager.default.homeDirectoryForCurrentUser
        let candidates = ["/opt/homebrew/bin/python3", "/usr/local/bin/python3",
                          home.appendingPathComponent(".local/share/dvir-local-terminal/venv311/bin/python").path,
                          "/usr/bin/python3"]
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            var started = false
            var found = false
            for candidate in candidates where FileManager.default.isExecutableFile(atPath: candidate) {
                let probe = Process()
                probe.executableURL = URL(fileURLWithPath: candidate)
                probe.arguments = ["-I", "-B", "-c", "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)"]
                probe.standardOutput = FileHandle.nullDevice
                probe.standardError = FileHandle.nullDevice
                do { try probe.run(); probe.waitUntilExit() } catch { continue }
                guard probe.terminationStatus == 0 else { continue }
                found = true
                let process = Process()
                process.executableURL = URL(fileURLWithPath: candidate)
                process.arguments = ["-B", "-s", script.path, "start"]
                // Keep provider override detection intact while excluding Python path injection.
                var environment = ProcessInfo.processInfo.environment
                for key in ["PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONUSERBASE"] {
                    environment.removeValue(forKey: key)
                }
                environment["PYTHONNOUSERSITE"] = "1"
                environment["PYTHONDONTWRITEBYTECODE"] = "1"
                process.environment = environment
                process.currentDirectoryURL = script.deletingLastPathComponent()
                process.standardOutput = FileHandle.nullDevice
                process.standardError = FileHandle.nullDevice
                do { try process.run(); process.waitUntilExit(); started = process.terminationStatus == 0 } catch { }
                break
            }
            DispatchQueue.main.async {
                guard let self = self else { return }
                self.startingGateway = false
                if started {
                    self.refreshDashboard()
                    self.showDashboard()
                } else {
                    self.checkServer()
                    self.presentGatewayError(found ? "Gateway start was not confirmed. Check preflight and port 18766. No other server was stopped." : "Python 3.11 or later is required. No gateway was started.")
                }
            }
        }
    }

    private func presentGatewayError(_ message: String) {
        let alert = NSAlert()
        alert.messageText = "Dvir Workflow"
        alert.informativeText = message
        alert.addButton(withTitle: "OK")
        alert.runModal()
    }

    private struct Summary: Decodable {
        let schema_version: Int
        let service: String
        let projects: Int
        let running_steps: Int
        let blocked_plans: Int
        let quality_blockers: Int
        let evidence_state: String
        let recent_screenshots: Int?
        let coverage: String
        let execution_authorized: Bool
        var valid: Bool {
            schema_version == 1 && service == "dvir-workflow" &&
            coverage == "bounded_snapshot" && !execution_authorized &&
            [projects, running_steps, blocked_plans, quality_blockers].allSatisfy { $0 >= 0 } &&
            (recent_screenshots.map { $0 >= 0 } ?? true)
        }
    }

    private func checkServer() {
        requestGeneration += 1
        let generation = requestGeneration
        let endpoint = dashboard.appendingPathComponent("menu-summary")
        let request = URLRequest(url: endpoint, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 3)
        URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            let http = response as? HTTPURLResponse
            var summary: Summary?
            if error == nil, http?.statusCode == 200, http?.url == endpoint,
               let data = data, data.count <= 8192,
               let decoded = try? JSONDecoder().decode(Summary.self, from: data), decoded.valid {
                summary = decoded
            }
            DispatchQueue.main.async {
                guard let self = self, generation == self.requestGeneration else { return }
                if let value = summary {
                    self.stateItem.title = "Dvir Workflow · local snapshot"
                    self.statusItem.button?.title = "Dvir " + String(value.running_steps)
                    self.progressItem.title = "\(value.projects) projects · \(value.running_steps) active steps"
                    let screenshots = value.recent_screenshots.map { String($0) } ?? "unknown"
                    self.evidenceItem.title = "\(value.blocked_plans) blocked plans · \(value.quality_blockers) quality blockers · \(screenshots) recent images"
                } else {
                    self.stateItem.title = "Workflow summary unavailable · local"
                    self.statusItem.button?.title = "Dvir –"
                    self.progressItem.title = "Project counts unavailable"
                    self.evidenceItem.title = "Evidence unavailable"
                }
                self.statusItem.button?.toolTip = self.stateItem.title
            }
        }.resume()
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        let url = action.request.url
        let allowed = url?.scheme == "http" && url?.host == "127.0.0.1" &&
                      url?.port == 18766 && url?.user == nil && url?.password == nil &&
                      action.targetFrame?.isMainFrame == true
        decisionHandler(allowed ? .allow : .cancel)
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        checkServer()
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        showDashboard()
        return true
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { false }
    func applicationWillTerminate(_ notification: Notification) { timer?.invalidate() }
}

let delegate = WorkflowApp()
let app = NSApplication.shared
app.setActivationPolicy(.regular)
app.delegate = delegate
app.run()
