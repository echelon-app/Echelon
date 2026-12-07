import SwiftUI

/// An editable group of items (skills, coursework, experience, locations): each shown as a chip
/// (or a row, for long entries) with a remove button, plus a field to add one.
///
/// With a `validation`, typing shows suggestions to tap, and an entry that isn't recognized needs
/// confirmation ("Did you mean Python?" / "Add anyway") instead of being added silently. The
/// backend still standardizes spelling when the profile is saved.
struct ChipGroupEditor: View {
    let title: String
    let icon: String
    let placeholder: String
    var tint: Color = AppTheme.SwiftUIColors.cyan
    /// Show items as full-width rows instead of chips (for long entries like experience).
    var showsRows: Bool = false
    var maxLength: Int = 80
    var emptyHint: String? = nil
    var validation: EntryValidation = .none
    /// Singular name of an item, used in prompts ("skill", "place").
    var noun: String = "entry"
    @Binding var items: [String]

    @State private var input: String = ""
    @State private var validationMessage: String? = nil
    @State private var suggestions: [String] = []
    @State private var pending: PendingEntry? = nil
    @State private var isChecking: Bool = false
    @StateObject private var locationSearch = LocationSearch()

    private struct PendingEntry: Equatable {
        let typed: String
        let didYouMean: String?
        let reason: String
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            header
            itemsView
            inputRow
            if !suggestions.isEmpty && pending == nil && !trimmedInput.isEmpty {
                suggestionList
            }
            if let pending {
                confirmation(pending)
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
        .task(id: input) { await refreshSuggestions() }
        .onReceive(locationSearch.$results) { places in
            guard validation == .location else { return }
            suggestions = locationSuggestions(from: places)
        }
    }

    // MARK: - Pieces

    private var header: some View {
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
    }

    @ViewBuilder
    private var itemsView: some View {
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
    }

    private var inputRow: some View {
        HStack {
            TextField(placeholder, text: $input)
                .font(.system(size: 14))
                .padding(10)
                .background(Color(hex: "#0E131E"))
                .clipShape(RoundedRectangle(cornerRadius: 10))
                .autocorrectionDisabled(validation != .none)
                .onSubmit(add)
                .onChange(of: input) { _, _ in
                    validationMessage = nil
                    pending = nil
                }

            Button(action: add) {
                if isChecking {
                    ProgressView().tint(.white)
                } else {
                    Text("Add")
                }
            }
            .font(.system(size: 13, weight: .bold))
            .foregroundColor(.white)
            .padding(.horizontal, 14)
            .padding(.vertical, 10)
            .background(tint.opacity(trimmedInput.isEmpty ? 0.4 : 1))
            .clipShape(RoundedRectangle(cornerRadius: 10))
            .disabled(trimmedInput.isEmpty || isChecking)
        }
    }

    private var suggestionList: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(suggestions, id: \.self) { suggestion in
                Button(action: { append(suggestion) }) {
                    HStack {
                        Image(systemName: "plus.circle")
                            .font(.system(size: 12))
                            .foregroundColor(tint)
                        Text(suggestion)
                            .font(.system(size: 13.5))
                            .foregroundColor(AppTheme.SwiftUIColors.textPrimary)
                            .lineLimit(1)
                        Spacer()
                    }
                    .padding(.vertical, 8)
                    .padding(.horizontal, 10)
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                if suggestion != suggestions.last {
                    Divider().overlay(AppTheme.SwiftUIColors.border)
                }
            }
        }
        .background(Color(hex: "#0E131E"))
        .clipShape(RoundedRectangle(cornerRadius: 10))
    }

    private func confirmation(_ entry: PendingEntry) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            if let guess = entry.didYouMean {
                (Text("Did you mean ") + Text(guess).bold() + Text("?"))
                    .font(.system(size: 13))
                    .foregroundColor(AppTheme.SwiftUIColors.textPrimary)
            }
            Text(entry.reason)
                .font(.system(size: 12.5))
                .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
            HStack(spacing: 8) {
                if let guess = entry.didYouMean {
                    pill("Use \(guess)", filled: true) { append(guess) }
                }
                pill("Add “\(entry.typed)” anyway", filled: entry.didYouMean == nil) { append(entry.typed) }
                pill("Cancel", filled: false) { pending = nil }
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(AppTheme.SwiftUIColors.orange.opacity(0.10))
        .clipShape(RoundedRectangle(cornerRadius: 10))
        .overlay(RoundedRectangle(cornerRadius: 10).stroke(AppTheme.SwiftUIColors.orange.opacity(0.35), lineWidth: 1))
    }

    private func pill(_ label: String, filled: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(label)
                .font(.system(size: 12, weight: .semibold))
                .lineLimit(1)
                .foregroundColor(filled ? .white : AppTheme.SwiftUIColors.textSecondary)
                .padding(.horizontal, 10)
                .padding(.vertical, 7)
                .background(filled ? tint : Color(hex: "#1A2230"))
                .clipShape(Capsule())
        }
        .buttonStyle(.plain)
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

    // MARK: - Behavior

    private var trimmedInput: String {
        input.split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    private func isAlreadyAdded(_ value: String) -> Bool {
        items.contains { $0.caseInsensitiveCompare(value) == .orderedSame }
    }

    private func refreshSuggestions() async {
        let query = trimmedInput
        guard !query.isEmpty else {
            suggestions = []
            if validation == .location { locationSearch.update(query: "") }
            return
        }
        // Wait for a pause in typing before searching.
        try? await Task.sleep(for: .milliseconds(250))
        guard !Task.isCancelled else { return }

        switch validation {
        case .vocab(let kind):
            guard let response = try? await APIService.shared.fetchVocabSuggestions(kind: kind, query: query) else {
                return
            }
            guard !Task.isCancelled else { return }
            suggestions = response.suggestions.map(\.value).filter { !isAlreadyAdded($0) }
        case .location:
            locationSearch.update(query: query)
        case .courseCode, .none:
            suggestions = []
        }
    }

    private func locationSuggestions(from places: [String]) -> [String] {
        let query = trimmedInput.lowercased()
        var result = places
        if !query.isEmpty, "remote".hasPrefix(query) {
            result.insert("Remote", at: 0)
        }
        return result.filter { !isAlreadyAdded($0) }
    }

    private func add() {
        let value = trimmedInput
        guard !value.isEmpty, !isChecking else { return }
        guard value.count <= maxLength else {
            validationMessage = "Keep it under \(maxLength) characters."
            return
        }
        guard value.contains(where: \.isLetter) else {
            validationMessage = "That doesn't look like a valid entry."
            return
        }
        guard !isAlreadyAdded(value) else {
            validationMessage = "\"\(value)\" is already added."
            return
        }
        isChecking = true
        Task {
            let result = await EntryChecker.check(
                value, validation: validation, noun: noun, knownLocations: locationSearch.results
            )
            isChecking = false
            guard trimmedInput == value else { return } // typing changed while checking
            switch result {
            case .accept(let accepted):
                append(accepted)
            case .confirm(let typed, let didYouMean, let reason):
                pending = PendingEntry(typed: typed, didYouMean: didYouMean, reason: reason)
            }
        }
    }

    private func append(_ value: String) {
        if isAlreadyAdded(value) {
            validationMessage = "\"\(value)\" is already added."
        } else {
            items.append(value)
            validationMessage = nil
        }
        input = ""
        suggestions = []
        pending = nil
    }
}
