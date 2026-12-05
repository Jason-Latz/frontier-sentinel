#if os(macOS)
import Foundation

enum SettingsKey {
    static let dashboardKey = "dashboardKey"
}

private final class SyncEndpoint: URLProtocol {
    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}

    override func startLoading() {
        let path = request.url!.path
        var output = Data(#"{"answer_text":"Synthetic QA","record":{"record_id":"unedited"}}"#.utf8)
        var accepted = path == "/consult"
        if path == "/records" {
            var body = request.httpBody ?? Data()
            if let stream = request.httpBodyStream {
                stream.open()
                defer { stream.close() }
                var buffer = [UInt8](repeating: 0, count: 4096)
                while case let count = stream.read(&buffer, maxLength: buffer.count), count > 0 {
                    body.append(contentsOf: buffer.prefix(count))
                }
            }
            let record = try? JSON.decoder.decode(CaseRecord.self, from: body)
            accepted = record?.recordId == "edited" && record?.symptoms == ["fever", "red eyes"]
            output = Data()
        }
        let response = HTTPURLResponse(url: request.url!, statusCode: accepted ? 200 : 422,
                                       httpVersion: nil, headerFields: nil)!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: output)
        client?.urlProtocolDidFinishLoading(self)
    }
}

@main
enum RecordSyncCheck {
    @MainActor
    static func main() async throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: directory) }
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [SyncEndpoint.self]
        let session = URLSession(configuration: config)
        let outbox = RecordSync(directory: directory, session: session)
        let audio = directory.appendingPathComponent("synthetic.m4a")
        try Data("synthetic audio".utf8).write(to: audio)
        var edited = CaseRecord(recordId: "edited", createdAt: "2026-12-05T01:00:00Z", symptoms: ["fever"])
        outbox.enqueue(edited, audioFrom: audio)
        edited.symptoms?.append("red eyes")
        outbox.enqueue(edited, edited: true)
        outbox.enqueue(CaseRecord(recordId: "unedited", createdAt: "2026-12-05T02:00:00Z"), audioFrom: audio)

        let restored = RecordSync(directory: directory, session: session)
        let url = "https://sentinel-qa.invalid"
        guard restored.pending.map(\.recordId) == ["edited", "unedited"] else {
            print("RecordSync check failed to restore both queued records in order")
            exit(1)
        }
        restored.flush(dashboardURL: url, consultURL: url, offline: true)
        guard restored.pending.count == 2 else { exit(1) }
        restored.flush(dashboardURL: url, consultURL: url, offline: false)
        for _ in 0..<100 where !restored.pending.isEmpty && restored.lastError == nil {
            try await Task.sleep(for: .milliseconds(50))
        }
        guard restored.pending.isEmpty, restored.lastCorrected?.recordId == "unedited" else {
            print("RecordSync check failed delivery: \(restored.lastError ?? "not all records delivered")")
            exit(1)
        }
        print("RecordSync check passed: restored queue, kept manual symptoms, corrected unedited audio")
    }
}
#endif
