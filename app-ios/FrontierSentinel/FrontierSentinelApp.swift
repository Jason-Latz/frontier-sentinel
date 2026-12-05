import SwiftUI

@main
struct FrontierSentinelApp: App {
    @StateObject private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(model)
                .environmentObject(model.queue)
                .environmentObject(model.recorder)
                .environmentObject(model.speaker)
                .environmentObject(model.onDevice)
                .environmentObject(model.recordSync)
                .preferredColorScheme(.dark)
        }
    }
}
