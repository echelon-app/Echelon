import Foundation

/// Features switched on or off at build time.
enum FeatureFlags {
    /// The AI chat: the Chats tab and the "Echelon AI Advisor" on the opportunity detail screen.
    /// Off for the TestFlight beta (docs/SCOPE.md §5); AI coaching comes after it. The match score
    /// and reason card on the detail screen stay visible either way.
    static let aiChatEnabled = false
}
