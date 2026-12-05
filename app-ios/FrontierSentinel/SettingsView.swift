import SwiftUI

struct SettingsView: View {
    @EnvironmentObject var model: AppModel
    @EnvironmentObject var queue: UploadQueue
    @EnvironmentObject var onDevice: OnDeviceEngine
    @EnvironmentObject var recordSync: RecordSync
    @AppStorage(SettingsKey.onDeviceWhenOffline) private var onDeviceWhenOffline = true
    @AppStorage(SettingsKey.dashboardURL) private var dashboardURL = ""
    @Environment(\.dismiss) private var dismiss
    @AppStorage(SettingsKey.mockMode) private var mockMode = true
    @AppStorage(SettingsKey.baseURL) private var baseURL = ""
    @AppStorage(SettingsKey.simulateOffline) private var simulateOffline = false
    @AppStorage(SettingsKey.reporterId) private var reporterId = "chw-014"
    @AppStorage(SettingsKey.village) private var village = "Meliandou"
    @AppStorage(SettingsKey.speakAnswers) private var speakAnswers = true

    private var onDeviceStatus: String {
        switch onDevice.state {
        case .noModel: return "No model file on this phone"
        case .loading: return "Loading..."
        case .ready: return onDevice.loadSeconds.map { String(format: "Ready (loaded in %.1f s)", $0) } ?? "Ready"
        case .failed(let why): return "Failed: \(why)"
        }
    }

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Toggle("Built-in mock server", isOn: $mockMode)
                        .accessibilityIdentifier("mockModeToggle")
                    if !mockMode {
                        TextField("Server URL", text: $baseURL)
                            .keyboardType(.URL)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .accessibilityIdentifier("baseURLField")
                    }
                } header: {
                    Text("Assistant server")
                } footer: {
                    Text(mockMode ? "Mock mode uses synthetic responses. Turn it off to enter your assistant server URL."
                                  : "Requests go to \(baseURL)/consult.")
                }
                Section("Field worker") {
                    LabeledContent("Reporter ID") {
                        TextField("Reporter ID", text: $reporterId)
                            .multilineTextAlignment(.trailing)
                            .accessibilityIdentifier("reporterField")
                    }
                    LabeledContent("Village") {
                        TextField("Village", text: $village)
                            .multilineTextAlignment(.trailing)
                            .accessibilityIdentifier("villageField")
                    }
                    Toggle("Speak answers aloud", isOn: $speakAnswers)
                }
                Section {
                    Toggle("Simulate no signal", isOn: $simulateOffline)
                        .accessibilityIdentifier("simulateOfflineToggle")
                    LabeledContent("Waiting to send", value: "\(queue.pending.count)")
                        .accessibilityIdentifier("pendingCount")
                    Button("Send queued now") { model.flush() }
                        .disabled(queue.pending.isEmpty)
                    Button("Clear queue", role: .destructive) { queue.clearAll() }
                        .disabled(queue.pending.isEmpty)
                } header: {
                    Text("Offline queue")
                } footer: {
                    Text("Recordings made without signal are saved on the phone and sent automatically when the network returns.")
                }
                Section {
                    Toggle("Answer on this phone without signal", isOn: $onDeviceWhenOffline)
                        .accessibilityIdentifier("onDeviceToggle")
                    LabeledContent("Model", value: onDevice.displayName)
                    LabeledContent("Status", value: onDeviceStatus).accessibilityIdentifier("onDeviceStatus")
                    if let s = onDevice.lastStats {
                        LabeledContent("Last answer", value: String(format: "%.1f tok/s, first token %.2f s, %.1f s total",
                                                                   s.decodeTokensPerSecond, s.timeToFirstTokenSeconds, s.answerSeconds))
                    }
                    if case .failed = onDevice.state {
                        Button("Retry loading the model") { onDevice.prewarm() }
                    }
                } header: {
                    Text("On-device model")
                } footer: {
                    Text("With no signal, MedGemma 2 E4B answers on the phone (LiteRT-LM), Apple's on-device recognizer transcribes, and the case record waits here until signal returns.")
                }
                Section {
                    TextField("http://192.168.1.20:8000", text: $dashboardURL)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .accessibilityIdentifier("dashboardURLField")
                    LabeledContent("Records waiting", value: "\(recordSync.pending.count)")
                        .accessibilityIdentifier("recordsWaiting")
                    if let err = recordSync.lastError {
                        Text(err).font(.footnote).foregroundStyle(Theme.secondaryText)
                    }
                    Button("Sync records now") { model.syncRecords() }
                        .disabled(recordSync.pending.isEmpty)
                } header: {
                    Text("Outbreak dashboard")
                } footer: {
                    Text("Case records made on the phone are posted to this server (POST /records) when there is signal.")
                }
            }
            .scrollContentBackground(.hidden)
            .background(Theme.background)
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Done") { dismiss() }.accessibilityIdentifier("settingsDone")
                }
            }
            .onChange(of: simulateOffline) { _, off in if !off { model.flush() } }
            .onChange(of: onDeviceWhenOffline) { _, on in if on { onDevice.prewarm() } }
        }
        .tint(Theme.accent)
    }
}
