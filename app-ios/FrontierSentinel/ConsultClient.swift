import Foundation

enum ConsultError: LocalizedError {
    case offline
    case badURL
    case http(Int, String)
    case decode(String)

    var errorDescription: String? {
        switch self {
        case .offline: return "No signal. Saved and will send when the network returns."
        case .badURL: return "Server URL is not valid. Check Settings."
        case .http(let code, let body): return "Server error \(code): \(body.prefix(120))"
        case .decode(let msg): return "Unexpected server response: \(msg)"
        }
    }

    var shouldQueue: Bool {
        if case .offline = self { return true }
        return false
    }
}

struct ClientConfig {
    var mockMode: Bool
    var baseURL: String
    var simulateOffline: Bool
}

/// Sends contract 2 requests: multipart `POST {base}/consult` with `audio` (m4a) or `text`.
/// Extra optional fields `record_id` and `question` tie a follow-up answer to its record.
struct ConsultClient {
    var config: ClientConfig

    func send(_ req: ConsultRequest, audioURL: URL?) async throws -> ConsultResponse {
        if config.simulateOffline { throw ConsultError.offline }
        if config.mockMode { return try await MockServer.shared.consult(req) }

        let trimmed = config.baseURL.trimmingCharacters(in: .whitespacesAndNewlines)
        guard var base = URL(string: trimmed), base.scheme != nil else { throw ConsultError.badURL }
        if base.lastPathComponent != "consult" { base.appendPathComponent("consult") }

        let boundary = "fs-" + UUID().uuidString
        var body = Data()
        func field(_ name: String, _ value: String?) {
            guard let value else { return }
            body.append("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(name)\"\r\n\r\n\(value)\r\n".data(using: .utf8)!)
        }
        field("text", req.text)
        field("record_id", req.recordId)
        field("question", req.question)
        field("reporter_id", req.reporterId)
        field("village", req.villageName)
        if let audioURL, let data = try? Data(contentsOf: audioURL) {
            body.append("--\(boundary)\r\nContent-Disposition: form-data; name=\"audio\"; filename=\"\(audioURL.lastPathComponent)\"\r\nContent-Type: audio/mp4\r\n\r\n".data(using: .utf8)!)
            body.append(data)
            body.append("\r\n".data(using: .utf8)!)
        }
        body.append("--\(boundary)--\r\n".data(using: .utf8)!)

        var request = URLRequest(url: base, timeoutInterval: 120)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await URLSession.shared.upload(for: request, from: body)
        } catch let e as URLError {
            switch e.code {
            case .notConnectedToInternet, .networkConnectionLost, .timedOut, .cannotConnectToHost,
                 .cannotFindHost, .dnsLookupFailed, .dataNotAllowed, .internationalRoamingOff:
                throw ConsultError.offline
            default:
                throw e
            }
        }
        if let http = response as? HTTPURLResponse, !(200..<300).contains(http.statusCode) {
            throw ConsultError.http(http.statusCode, String(data: data, encoding: .utf8) ?? "")
        }
        do {
            return try JSON.decoder.decode(ConsultResponse.self, from: data)
        } catch {
            throw ConsultError.decode(String(describing: error).prefix(200).description)
        }
    }
}
