import SwiftUI

/// Picks which role types the feed shows and whether it includes roles above the student's level.
/// Used in onboarding and Profile Settings; the backend applies both as feed filters.
struct RoleTypeLevelPicker: View {
    @Binding var roleTypes: Set<String>
    @Binding var includeAboveLevel: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            VStack(alignment: .leading, spacing: 8) {
                Text("What are you looking for?")
                    .font(.system(size: 13, weight: .semibold))
                    .foregroundColor(AppTheme.SwiftUIColors.textPrimary)
                Text(roleTypes.isEmpty ? "Showing every type. Pick any to narrow your feed." : "Your feed shows only these.")
                    .font(.system(size: 12))
                    .foregroundColor(AppTheme.SwiftUIColors.textSecondary)

                FlowLayout(spacing: 8) {
                    ForEach(RoleTypeChoice.allCases) { choice in
                        chip(for: choice)
                    }
                }
            }

            Toggle(isOn: $includeAboveLevel) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Show roles above my level")
                        .font(.system(size: 13, weight: .semibold))
                        .foregroundColor(AppTheme.SwiftUIColors.textPrimary)
                    Text("Includes roles that ask for work experience, and full-time new-grad jobs before your final year.")
                        .font(.system(size: 12))
                        .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .tint(AppTheme.SwiftUIColors.blue)
        }
    }

    private func chip(for choice: RoleTypeChoice) -> some View {
        let isSelected = roleTypes.contains(choice.rawValue)
        return Button {
            if isSelected { roleTypes.remove(choice.rawValue) } else { roleTypes.insert(choice.rawValue) }
        } label: {
            Text(choice.label)
                .font(.system(size: 12, weight: .semibold))
                .foregroundColor(isSelected ? .white : AppTheme.SwiftUIColors.textSecondary)
                .padding(.horizontal, 14)
                .padding(.vertical, 7)
                .background(isSelected ? AppTheme.SwiftUIColors.blue : AppTheme.SwiftUIColors.pillBackground)
                .clipShape(Capsule())
                .overlay(Capsule().stroke(isSelected ? AppTheme.SwiftUIColors.blue : AppTheme.SwiftUIColors.border, lineWidth: 1))
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(isSelected ? .isSelected : [])
    }
}
