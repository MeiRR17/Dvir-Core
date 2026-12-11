import AppKit
import WebKit

// One local dashboard, three entry points. Never starts or modifies the server.
final class WorkflowApp: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    private let dashboard = URL(string: "http://127.0.0.1:18766/")!
    private var statusItem: NSStatusItem!
    private var window: NSWindow!
    private var web: WKWebView!
    private var stateItem: NSMenuItem!
    private var requestGeneration = 0
    private var timer: Timer?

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
        menu.addItem(.separator())
        add("Open Dvir Workflow", #selector(showDashboard), to: menu)
        add("Open in browser", #selector(openBrowser), to: menu)
        add("Refresh connection", #selector(refreshDashboard), to: menu)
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

    private func checkServer() {
        requestGeneration += 1
        let generation = requestGeneration
        let request = URLRequest(url: dashboard, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 3)
        URLSession.shared.dataTask(with: request) { [weak self] data, response, error in
            let http = response as? HTTPURLResponse
            let ready = error == nil && http?.statusCode == 200 &&
                http?.url == self?.dashboard && data.map { $0.count <= 1048576 && String(decoding: $0, as: UTF8.self).contains("Dvir Workflow") } == true
            DispatchQueue.main.async {
                guard let self = self, generation == self.requestGeneration else { return }
                self.stateItem.title = ready ? "Dashboard responding · local" : "Dashboard unavailable · local"
                self.statusItem.button?.title = ready ? "Dvir •" : "Dvir –"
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
