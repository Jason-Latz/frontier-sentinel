import Foundation

/// Disk-backed outbox of case records made on the phone (on-device path). When there is signal it posts each
/// one to the dashboard server, `POST {dashboardURL}/records` (contract 4). Keyed by `record_id`, so a
/// follow-up answer replaces the queued copy and the dashboard upserts the same case.
@MainActor
final class RecordSync: ObservableObject {
    @Published private(set) var pending: [CaseRecord] = []
    @Published private(set) var lastSentAt: Date?
    @Published private(set) var lastError: String?

    private let directory: URL
    private var isFlushing = false

    init() {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        directory = base.appendingPathComponent("RecordOutbox", isDirectory: true)
        try? FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let files = (try? FileManager.default.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)) ?? []
        pending = files.filter { $0.pathExtension == "json" }
            .compactMap { try? JSON.decoder.decode(CaseRecord.self, from: Data(contentsOf: $0)) }
            .sorted { ($0.createdAt ?? "") < ($1.createdAt ?? "") }
    }

    func enqueue(_ record: CaseRecord) {
        if let i = pending.firstIndex(where: { $0.recordId == record.recordId }) { pending[i] = record }
        else { pending.append(record) }
        if let data = try? JSON.encoder.encode(record) { try? data.write(to: url(record.recordId)) }
    }

    func clearAll() {
        for r in pending { try? FileManager.default.removeItem(at: url(r.recordId)) }
        pending = []
    }

    /// Posts every queued record, oldest first. Stops at the first network failure and keeps the rest.
    func flush(dashboardURL: String, offline: Bool) {
        guard !offline, !isFlushing, !pending.isEmpty else { return }
        let trimmed = dashboardURL.trimmingCharacters(in: .whitespacesAndNewlines)
        guard var base = URL(string: trimmed), base.scheme != nil else {
            lastError = "Set the dashboard URL in Settings to sync records."
            return
        }
        if base.lastPathComponent != "records" { base.appendPathComponent("records") }
        isFlushing = true
        Task {
            var sentAll = true
            for record in pending {
                var request = URLRequest(url: base, timeoutInterval: 15)
                request.httpMethod = "POST"
                request.setValue("application/json", forHTTPHeaderField: "Content-Type")
                if let key = UserDefaults.standard.string(forKey: SettingsKey.dashboardKey), !key.isEmpty {
                    request.setValue(key, forHTTPHeaderField: "X-API-Key")
                }
                request.httpBody = try? JSON.encoder.encode(record)
                do {
                    let (data, response) = try await URLSession.shared.data(for: request)
                    guard let http = response as? HTTPURLResponse, (200..<300).contains(http.statusCode) else {
                        let code = (response as? HTTPURLResponse)?.statusCode ?? 0
                        lastError = "Dashboard said \(code): \(String(data: data, encoding: .utf8)?.prefix(100) ?? "")"
                        sentAll = false
                        break
                    }
                    // A follow-up may have replaced this record while it was in flight: keep the newer copy.
                    if pending.contains(record) {
                        pending.removeAll { $0 == record }
                        try? FileManager.default.removeItem(at: url(record.recordId))
                    }
                    lastSentAt = Date()
                    lastError = nil
                } catch {
                    lastError = error.localizedDescription
                    sentAll = false
                    break
                }
            }
            isFlushing = false
            // Records updated while this pass was in flight go out now.
            if sentAll && !pending.isEmpty { flush(dashboardURL: dashboardURL, offline: false) }
        }
    }

    private func url(_ id: String) -> URL { directory.appendingPathComponent(id + ".json") }
}
