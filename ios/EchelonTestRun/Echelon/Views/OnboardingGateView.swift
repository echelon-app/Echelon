import SwiftUI

/// Shown when a student is signed in but this device hasn't recorded onboarding as done (a new
/// install, a new device, or a fresh sign-up). Asks the backend for their profile first: if one
/// exists, it's loaded and onboarding is skipped, so a returning student isn't asked again and
/// can't overwrite their saved profile by re-entering it. No profile (404) means onboarding.
struct OnboardingGateView: View {
    @EnvironmentObject private var appState: AppState

    private enum Phase { case checking, onboarding, failed }
    @State private var phase: Phase = .checking

    var body: some View {
        Group {
            switch phase {
            case .checking:
                ProgressView()
                    .tint(AppTheme.SwiftUIColors.cyan)
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
                    .background(AppTheme.SwiftUIColors.background.ignoresSafeArea())
                    .task { await checkForProfile() }
            case .onboarding:
                OnboardingView()
            case .failed:
                failedView
            }
        }
    }

    private var failedView: some View {
        VStack(spacing: 16) {
            Text("Couldn't reach Echelon")
                .font(.system(size: 20, weight: .bold))
                .foregroundColor(AppTheme.SwiftUIColors.textPrimary)
            Text("We couldn't check whether you already have a profile. Check your connection and try again.")
                .font(.system(size: 14))
                .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
                .multilineTextAlignment(.center)
            Button("Try Again") { phase = .checking }
                .buttonStyle(.borderedProminent)
                .tint(AppTheme.SwiftUIColors.blue)
            Button("Set Up a New Profile") { phase = .onboarding }
                .font(.system(size: 14, weight: .semibold))
                .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
        }
        .padding(32)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(AppTheme.SwiftUIColors.background.ignoresSafeArea())
    }

    private func checkForProfile() async {
        let outcome = await Self.lookUpProfile()
        switch outcome {
        case .found(let backend):
            MatchStore.shared.updateProfile(MatchStore.shared.studentProfile.merging(backend))
            withAnimation { appState.hasCompletedOnboarding = true }
        case .missing:
            phase = .onboarding
        case .unreachable:
            phase = .failed
        }
    }

    enum Outcome { case found(BackendProfile), missing, unreachable }

    static func lookUpProfile() async -> Outcome {
        do {
            return .found(try await APIService.shared.fetchCurrentProfile())
        } catch APIError.serverError(statusCode: 404) {
            return .missing
        } catch {
            print("ONBOARDING GATE: profile check failed: \(error.localizedDescription)")
            return .unreachable
        }
    }
}
