import SwiftUI

/// An editable group of items (skills, coursework, experience, locations): each shown as a chip
/// (or a row, for long entries) with a remove button, plus a field to add one.
/// Used by onboarding's review step; added items are trimmed, length-checked and de-duplicated
/// case-insensitively. The backend standardizes spelling when the profile is saved.
struct ChipGroupEditor: View {
    let title: String
    let icon: String
    let placeholder: String
    var tint: Color = AppTheme.SwiftUIColors.cyan
    /// Show items as full-width rows instead of chips (for long entries like experience).
    var showsRows: Bool = false
    var maxLength: Int = 80
    var emptyHint: String? = nil
    @Binding var items: [String]

    @State private var input: String = ""
    @State private var validationMessage: String? = nil

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 8) {
                Image(systemName: icon)
                    .foregroundColor(tint)
                Text(title)
                    .font(.system(size: 15, weight: .bold))
                    .foregroundColor(AppTheme.SwiftUIColors.textPrimary)
                if !items.isEmpty {
                    Text("\(items.count)")
                        .font(.system(size: 12, weight: .semibold))
                        .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
                }
                Spacer()
            }

            if items.isEmpty, let emptyHint {
                Text(emptyHint)
                    .font(.system(size: 12.5))
                    .foregroundColor(AppTheme.SwiftUIColors.textTertiary)
            } else if showsRows {
                VStack(spacing: 8) {
                    ForEach(items, id: \.self) { item in
                        HStack(alignment: .top, spacing: 10) {
                            Text(item)
                                .font(.system(size: 13.5))
                                .foregroundColor(AppTheme.SwiftUIColors.textPrimary)
                                .frame(maxWidth: .infinity, alignment: .leading)
                            removeButton(for: item)
                        }
                        .padding(10)
                        .background(tint.opacity(0.10))
                        .clipShape(RoundedRectangle(cornerRadius: 10))
                    }
                }
            } else {
                FlowLayout(spacing: 8) {
                    ForEach(items, id: \.self) { item in
                        HStack(spacing: 6) {
                            Text(item)
                                .font(.system(size: 13, weight: .medium))
                                .foregroundColor(tint)
                            removeButton(for: item)
                        }
                        .padding(.horizontal, 12)
                        .padding(.vertical, 6)
                        .background(tint.opacity(0.15))
                        .clipShape(Capsule())
                        .overlay(Capsule().stroke(tint.opacity(0.35), lineWidth: 1))
                    }
                }
            }

            HStack {
                TextField(placeholder, text: $input)
                    .font(.system(size: 14))
                    .padding(10)
                    .background(Color(hex: "#0E131E"))
                    .clipShape(RoundedRectangle(cornerRadius: 10))
                    .onSubmit(add)
                    .onChange(of: input) { _, _ in validationMessage = nil }

                Button("Add", action: add)
                    .font(.system(size: 13, weight: .bold))
                    .foregroundColor(.white)
                    .padding(.horizontal, 14)
                    .padding(.vertical, 10)
                    .background(tint.opacity(trimmedInput.isEmpty ? 0.4 : 1))
                    .clipShape(RoundedRectangle(cornerRadius: 10))
                    .disabled(trimmedInput.isEmpty)
            }

            if let validationMessage {
                Text(validationMessage)
                    .font(.system(size: 12))
                    .foregroundColor(AppTheme.SwiftUIColors.orange)
            }
        }
        .padding(18)
        .background(AppTheme.SwiftUIColors.glass)
        .clipShape(RoundedRectangle(cornerRadius: AppTheme.Radii.r20))
        .overlay(RoundedRectangle(cornerRadius: AppTheme.Radii.r20).stroke(AppTheme.SwiftUIColors.border, lineWidth: 1))
    }

    private var trimmedInput: String {
        input.split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    private func removeButton(for item: String) -> some View {
        Button(action: { items.removeAll { $0 == item } }) {
            Image(systemName: "xmark")
                .font(.system(size: 9, weight: .bold))
                .foregroundColor(tint)
                .padding(4)
        }
        .accessibilityLabel("Remove \(item)")
    }

    private func add() {
        let value = trimmedInput
        guard !value.isEmpty else { return }
        guard value.count <= maxLength else {
            validationMessage = "Keep it under \(maxLength) characters."
            return
        }
        guard value.contains(where: \.isLetter) else {
            validationMessage = "That doesn't look like a valid entry."
            return
        }
        guard !items.contains(where: { $0.caseInsensitiveCompare(value) == .orderedSame }) else {
            validationMessage = "\"\(value)\" is already added."
            return
        }
        items.append(value)
        input = ""
    }
}
