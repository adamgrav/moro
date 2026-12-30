// Swift initializes the pair once, including when a worker calls first.
// CLOCK_MONOTONIC_RAW continues through sleep on macOS.
private let anchor = (epoch: clock_gettime_nsec_np(CLOCK_REALTIME),
                      start: clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW))

@_cdecl("moro_timer")
public func moroTimer(_ epoch: UnsafeMutablePointer<UInt64>, _ start: UnsafeMutablePointer<UInt64>) -> UInt64 {
    epoch.pointee = anchor.epoch
    start.pointee = anchor.start
    return clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW)
}

// Match saved timers across a relaunch on this boot. The ID changes on
// reboot. Only a short Moro-specific tag leaves this bridge. Absence of
// the kernel property selects the normal calendar deadline.
private let bootTag: UInt64 = {
    var bytes = [CChar](repeating: 0, count: 40)
    var length = bytes.count
    guard sysctlbyname("kern.bootsessionuuid", &bytes, &length, nil, 0) == 0,
          length == 37, bytes[36] == 0,
          let uuid = UUID(uuidString: String(cString: bytes)) else { return 0 }
    let input = Data(("app.moro.queue.wait/" + uuid.uuidString).utf8)
    return SHA256.hash(data: input).prefix(6).reduce(0) { ($0 << 8) | UInt64($1) }
}()

// Schedules follow the local wall clock, including timezone and daylight
// changes. They never alter provider deadlines on the continuous clock.
@_cdecl("moro_civil_minute")
public func moroCivilMinute() -> UInt64 {
    // Include the local date so a sleeping Mac can skip a whole window.
    let now = Date()
    let offset = TimeZone.autoupdatingCurrent.secondsFromGMT(for: now)
    return UInt64(max(0, Int64(now.timeIntervalSince1970) + Int64(offset)) / 60)
}

@_cdecl("moro_timer_boot")
public func moroTimerBoot() -> UInt64 { bootTag }

// The AppKit event loop, observer callbacks and assertion token live on the
// main thread. They have no access to the queue or to any download details.
import AppKit

// Blood has already checked and claimed a verified archive. On failure it
// restores the original. Never fall back to permanent deletion.
@_cdecl("moro_trash")
public func moroTrash(_ path: UnsafePointer<CChar>) -> Int32 {
    autoreleasepool {
        let file = URL(fileURLWithPath: String(cString: path), isDirectory: false)
        do {
            try FileManager.default.trashItem(at: file, resultingItemURL: nil)
            return 1
        } catch { return 0 }
    }
}
import CryptoKit
import Network
import UserNotifications

// Path callbacks can arrive with the same visible device indices after a
// tunnel is renegotiated. Forward that as a soft signal even when the path
// compares equal. Reordering interfaces is not evidence that a socket died.
struct RouteEvents {
    private var active: Set<Int>?
    private(set) var offline = false
    var pending: Bool { active == nil }

    mutating func update(indices: Set<Int>, down: Bool) -> UInt32 {
        defer { active = indices; offline = down }
        guard let old = active else { return 0 }
        let replaced = !old.isEmpty && !indices.isEmpty && old.isDisjoint(with: indices)
        return down || replaced ? 4 | 16 : 4
    }
}

@MainActor
private final class Activity {
    static var current: Activity?
    private let network = NWPathMonitor()
    private var observers: [NSObjectProtocol] = []
    private var route = RouteEvents()
    private var sleeping = false
    private var edges: UInt32 = 0
    private var token: NSObjectProtocol?

    func start() {
        let center = NSWorkspace.shared.notificationCenter
        for name in [NSWorkspace.willSleepNotification, NSWorkspace.didWakeNotification,
                     NSWorkspace.didMountNotification, NSWorkspace.didUnmountNotification] {
            observers.append(center.addObserver(forName: name, object: nil, queue: .main) { [weak self] _ in
                MainActor.assumeIsolated {
                    guard let self else { return }
                    switch name {
                    case NSWorkspace.willSleepNotification:
                        self.sleeping = true
                        self.hold(false)
                        self.signal(16)
                    case NSWorkspace.didWakeNotification:
                        self.sleeping = false
                        self.signal(4 | 8 | 16)
                    default:
                        self.signal(8)
                    }
                }
            })
        }
        network.pathUpdateHandler = { [weak self] path in
            MainActor.assumeIsolated {
                guard let self else { return }
                let indices = Set(path.availableInterfaces.filter { path.usesInterfaceType($0.type) }.map(\.index))
                let bits = self.route.update(indices: indices, down: path.status == .unsatisfied)
                self.signal(bits)
            }
        }
        network.start(queue: .main)
    }

    private var readyPending = false

    func ready() {
        guard !readyPending else { return }
        readyPending = true
        signal(0)
    }

    private func signal(_ value: UInt32) {
        edges |= value
        // Wake a long nextEvent wait even when no work is in flight.
        if let event = NSEvent.otherEvent(with: .applicationDefined, location: .zero, modifierFlags: [],
                                           timestamp: 0, windowNumber: 0, context: nil,
                                           subtype: 0, data1: 0, data2: 0) {
            NSApp.postEvent(event, atStart: false)
        }
    }

    func take() -> UInt32 {
        readyPending = false
        defer { edges = 0 }
        return edges | (route.offline ? 1 : 0) | (sleeping ? 2 : 0) | (route.pending ? 128 : 0)
    }

    func hold(_ active: Bool) {
        if active && !sleeping {
            if token == nil {
                token = ProcessInfo.processInfo.beginActivity(
                    options: [.idleSystemSleepDisabled], reason: "Moro is downloading or extracting files")
            }
        } else if let token {
            ProcessInfo.processInfo.endActivity(token)
            self.token = nil
        }
    }

    func stop() {
        hold(false)
        network.cancel()
        let center = NSWorkspace.shared.notificationCenter
        for observer in observers { center.removeObserver(observer) }
        observers.removeAll()
    }

    private var center: UNUserNotificationCenter? {
        guard Bundle.main.bundleIdentifier == "app.moro.desktop",
              Bundle.main.bundleURL.pathExtension == "app" else { return nil }
        return UNUserNotificationCenter.current()
    }

    private nonisolated static func granted(_ settings: UNNotificationSettings) -> Bool {
        settings.authorizationStatus == .authorized || settings.authorizationStatus == .provisional
    }

    private nonisolated func report(_ bits: UInt32) {
        DispatchQueue.main.async { [weak self] in self?.signal(bits) }
    }

    // Reading the existing setting must never open the authorization sheet.
    func checkAccess() {
        guard let center else { signal(32); return }
        center.getNotificationSettings { [weak self] settings in
            self?.report(Self.granted(settings) ? 64 : 32)
        }
    }

    func authorize() {
        guard let center else { signal(32); return }
        center.requestAuthorization(options: [.alert]) { [weak self] allowed, error in
            self?.report(allowed && error == nil ? 64 : 32)
        }
    }

    func post(title: String, body: String) {
        guard let center else { signal(32); return }
        center.getNotificationSettings { [weak self] settings in
            guard let self else { return }
            guard Self.granted(settings) else { self.report(32); return }
            let content = UNMutableNotificationContent()
            content.title = title
            content.body = body
            let request = UNNotificationRequest(identifier: UUID().uuidString, content: content, trigger: nil)
            UNUserNotificationCenter.current().add(request) { error in
                self.report(error == nil ? 256 : 512)
            }
        }
    }
}

@_cdecl("moro_activity_start")
@MainActor public func moroActivityStart() {
    guard Activity.current == nil else { return }
    let instance = Activity()
    Activity.current = instance
    instance.start()
}

@_cdecl("moro_activity_stop")
@MainActor public func moroActivityStop() {
    Activity.current?.stop()
    Activity.current = nil
}

@_cdecl("moro_activity_take")
@MainActor public func moroActivityTake() -> UInt32 { Activity.current?.take() ?? 0 }

@_cdecl("moro_activity_hold")
@MainActor public func moroActivityHold(_ active: Int32) { Activity.current?.hold(active != 0) }

@_cdecl("moro_activity_access")
@MainActor public func moroActivityAccess() { Activity.current?.checkAccess() }

@_cdecl("moro_activity_authorize")
@MainActor public func moroActivityAuthorize() { Activity.current?.authorize() }

@_cdecl("moro_activity_notify")
@MainActor public func moroActivityNotify(_ title: UnsafePointer<CChar>, _ body: UnsafePointer<CChar>) {
    Activity.current?.post(title: String(cString: title), body: String(cString: body))
}

// Called off the main thread. A terminal worker result can unblock
// another file, even if the run loop is waiting for its next redraw.
@_cdecl("moro_activity_ready")
public func moroActivityReady() {
    DispatchQueue.main.async {
        Activity.current?.ready()
    }
}
