import SwiftUI

struct SettingsView: View {
    @EnvironmentObject var model: AppModel
    @EnvironmentObject var queue: UploadQueue
    @Environment(\.dismiss) private var dismiss
    @AppStorage(SettingsKey.mockMode) private var mockMode = true
    @AppStorage(SettingsKey.baseURL) private var baseURL = ""
    @AppStorage(SettingsKey.simulateOffline) private var simulateOffline = false
    @AppStorage(SettingsKey.reporterId) private var reporterId = "chw-014"
    @AppStorage(SettingsKey.village) private var village = "Meliandou"
    @AppStorage(SettingsKey.speakAnswers) private var speakAnswers = true

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    Toggle("Built-in mock server", isOn: $mockMode)
                        .accessibilityIdentifier("mockModeToggle")
                    TextField("https://...modal.run", text: $baseURL)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .disabled(mockMode)
                        .accessibilityIdentifier("baseURLField")
                } header: {
                    Text("Assistant server")
                } footer: {
                    Text(mockMode ? "Mock mode answers on the phone with synthetic, contract-shaped responses. Turn it off to send to the base URL above (POST /consult)."
                                  : "Requests go to \(baseURL)/consult.")
                }
                Section("Field worker") {
                    TextField("Reporter ID", text: $reporterId).accessibilityIdentifier("reporterField")
                    TextField("Village", text: $village).accessibilityIdentifier("villageField")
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
        }
        .preferredColorScheme(.dark)
    }
}
