import Foundation
import Network

/// Disk-backed outbox. Each pending request is a JSON file plus its audio clip in Application Support.
/// A path monitor reports when the network comes back so the app can flush.
@MainActor
final class UploadQueue: ObservableObject {
    @Published private(set) var pending: [ConsultRequest] = []
    @Published private(set) var networkAvailable = true

    let directory: URL
    private let monitor = NWPathMonitor()
    var onNetworkRestored: (() -> Void)?

    init() {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        directory = base.appendingPathComponent("Outbox", isDirectory: true)
        try? FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        load()
        monitor.pathUpdateHandler = { [weak self] path in
            let ok = path.status == .satisfied
            Task { @MainActor in
                guard let self else { return }
                let was = self.networkAvailable
                self.networkAvailable = ok
                if ok && !was { self.onNetworkRestored?() }
            }
        }
        monitor.start(queue: DispatchQueue(label: "fs.netmonitor"))
    }

    func audioURL(for req: ConsultRequest) -> URL? {
        req.audioFilename.map { directory.appendingPathComponent($0) }
    }

    /// Moves the recorded clip into the outbox so it is owned by the queue.
    func storeAudio(from url: URL) -> String? {
        let name = UUID().uuidString + ".m4a"
        do {
            try FileManager.default.copyItem(at: url, to: directory.appendingPathComponent(name))
            return name
        } catch { return nil }
    }

    func enqueue(_ req: ConsultRequest) {
        guard !pending.contains(where: { $0.id == req.id }) else { return }
        pending.append(req)
        if let data = try? JSON.encoder.encode(req) {
            try? data.write(to: jsonURL(req.id))
        }
    }

    func remove(_ req: ConsultRequest) {
        pending.removeAll { $0.id == req.id }
        try? FileManager.default.removeItem(at: jsonURL(req.id))
        if let a = audioURL(for: req) { try? FileManager.default.removeItem(at: a) }
    }

    func clearAll() {
        for r in pending { remove(r) }
        if let files = try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil) {
            for f in files { try? FileManager.default.removeItem(at: f) }
        }
    }

    private func jsonURL(_ id: UUID) -> URL { directory.appendingPathComponent(id.uuidString + ".json") }

    private func load() {
        let files = (try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)) ?? []
        pending = files.filter { $0.pathExtension == "json" }
            .compactMap { try? JSON.decoder.decode(ConsultRequest.self, from: Data(contentsOf: $0)) }
            .sorted { $0.createdAt < $1.createdAt }
    }
}
