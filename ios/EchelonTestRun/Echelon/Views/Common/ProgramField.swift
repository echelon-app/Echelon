import SwiftUI

/// A major/minor field that suggests Virginia Tech's official program names as you type.
///
/// `acceptedValue` equals `text` once the value is confirmed: it matches a VT program (the text is
/// replaced with the official name when the field loses focus), was picked from the suggestions,
/// or the student chose "Keep it anyway". Empty text counts as accepted for optional fields.
struct ProgramField: View {
    let title: String
    let placeholder: String
    /// "majors" or "minors".
    let kind: String
    @Binding var text: String
    @Binding var acceptedValue: String?

    @State private var suggestions: [String] = []
    @State private var officialName: String? = nil
    @State private var checked: Bool = false
    @FocusState private var isFocused: Bool

    private var trimmed: String {
        text.split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    private var isAccepted: Bool {
        trimmed.isEmpty || acceptedValue == trimmed
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(title)
                .font(.system(size: 12, weight: .medium))
                .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
            TextField(placeholder, text: $text)
                .font(.system(size: 14))
                .padding(10)
                .background(Color(hex: "#0E131E"))
                .clipShape(RoundedRectangle(cornerRadius: 8))
                .overlay(RoundedRectangle(cornerRadius: 8).stroke(AppTheme.SwiftUIColors.border, lineWidth: 1))
                .autocorrectionDisabled()
                .focused($isFocused)

            if isFocused && !isAccepted && !suggestions.isEmpty {
                VStack(alignment: .leading, spacing: 0) {
                    ForEach(suggestions, id: \.self) { name in
                        Button(action: { choose(name) }) {
                            Text(name)
                                .font(.system(size: 13.5))
                                .foregroundColor(AppTheme.SwiftUIColors.textPrimary)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .padding(.vertical, 8)
                                .padding(.horizontal, 10)
                                .contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        if name != suggestions.last {
                            Divider().overlay(AppTheme.SwiftUIColors.border)
                        }
                    }
                }
                .background(Color(hex: "#0E131E"))
                .clipShape(RoundedRectangle(cornerRadius: 8))
            }

            if checked && !isAccepted && !isFocused {
                HStack(spacing: 8) {
                    Text("Not on Virginia Tech's list of \(kind).")
                        .font(.system(size: 12))
                        .foregroundColor(AppTheme.SwiftUIColors.orange)
                    Button("Keep it anyway") { acceptedValue = trimmed }
                        .font(.system(size: 12, weight: .semibold))
                        .foregroundColor(AppTheme.SwiftUIColors.cyan)
                }
            }
        }
        .task(id: text) { await check() }
        .onChange(of: isFocused) { _, focused in
            // Swap in the official spelling once the student is done typing.
            if !focused, let officialName, acceptedValue == trimmed, text != officialName {
                text = officialName
                acceptedValue = officialName
            }
        }
    }

    private func choose(_ name: String) {
        text = name
        acceptedValue = name
        suggestions = []
        isFocused = false
    }

    private func check() async {
        let query = trimmed
        officialName = nil
        guard !query.isEmpty else {
            suggestions = []
            checked = false
            return
        }
        if acceptedValue == query {
            checked = true
            return
        }
        try? await Task.sleep(for: .milliseconds(250))
        guard !Task.isCancelled else { return }
        guard let response = try? await APIService.shared.fetchVocabSuggestions(kind: kind, query: query, limit: 5) else {
            acceptedValue = query // offline or server error: don't block the student
            checked = true
            return
        }
        guard !Task.isCancelled else { return }
        if let exact = response.exact {
            officialName = exact
            acceptedValue = query
        }
        suggestions = response.suggestions.map(\.value)
        checked = true
    }
}
