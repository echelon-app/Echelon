import Foundation
import MapKit
import Combine

/// How typed entries in a `ChipGroupEditor` are checked before they're added.
enum EntryValidation: Equatable {
    /// Free text (experience).
    case none
    /// Checked against the backend vocabulary ("skills").
    case vocab(String)
    /// Course codes ("CS 3114") are accepted; anything else needs confirmation.
    case courseCode
    /// Real places from Apple's location search, or "Remote".
    case location
}

/// What to do with a typed entry.
enum EntryCheck: Equatable {
    /// Add this value (possibly a standardized spelling of what was typed).
    case accept(String)
    /// Ask first: offer `didYouMean` if there's a likely intended value, or "Add anyway".
    case confirm(typed: String, didYouMean: String?, reason: String)
}

enum EntryChecker {
    private static let courseCode = try! NSRegularExpression(
        pattern: #"^[A-Za-z]{2,5}\s*[-_]?\s*\d{3,4}[A-Za-z]?\b"#
    )

    static func isCourseCode(_ value: String) -> Bool {
        let range = NSRange(value.startIndex..., in: value)
        return courseCode.firstMatch(in: value, range: range) != nil
    }

    static func check(
        _ value: String,
        validation: EntryValidation,
        noun: String,
        knownLocations: [String]
    ) async -> EntryCheck {
        switch validation {
        case .none:
            return .accept(value)

        case .vocab(let kind):
            guard let response = try? await APIService.shared.fetchVocabSuggestions(kind: kind, query: value, limit: 3) else {
                return .accept(value) // offline or server error: don't block the student
            }
            if let exact = response.exact {
                return .accept(exact)
            }
            let typo = response.suggestions.first { $0.match == "fuzzy" }?.value
            return .confirm(
                typed: value,
                didYouMean: typo,
                reason: "“\(value)” isn't a \(noun) we recognize."
            )

        case .courseCode:
            if isCourseCode(value) {
                return .accept(value)
            }
            return .confirm(
                typed: value,
                didYouMean: nil,
                reason: "We can't check course names, only codes like CS 3114."
            )

        case .location:
            if value.caseInsensitiveCompare("Remote") == .orderedSame {
                return .accept("Remote")
            }
            if let match = knownLocations.first(where: { $0.caseInsensitiveCompare(value) == .orderedSame }) {
                return .accept(match)
            }
            return .confirm(
                typed: value,
                didYouMean: knownLocations.first,
                reason: "“\(value)” isn't a place we recognize."
            )
        }
    }
}

/// City suggestions from Apple's on-device location search (MapKit); no backend involved.
final class LocationSearch: NSObject, ObservableObject, MKLocalSearchCompleterDelegate {
    @Published private(set) var results: [String] = []
    private let completer = MKLocalSearchCompleter()

    override init() {
        super.init()
        completer.delegate = self
        completer.resultTypes = .address
    }

    func update(query: String) {
        let trimmed = query.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty {
            completer.cancel()
            results = []
        } else {
            completer.queryFragment = trimmed
        }
    }

    nonisolated func completerDidUpdateResults(_ completer: MKLocalSearchCompleter) {
        let places = Self.places(from: completer.results.map { ($0.title, $0.subtitle) })
        Task { @MainActor in self.results = places }
    }

    nonisolated func completer(_ completer: MKLocalSearchCompleter, didFailWithError error: Error) {
        Task { @MainActor in self.results = [] }
    }

    /// "Blacksburg" + "VA, United States" -> "Blacksburg, VA"; street addresses are skipped.
    nonisolated static func places(from completions: [(title: String, subtitle: String)]) -> [String] {
        var seen = Set<String>()
        var places: [String] = []
        for (title, subtitle) in completions {
            guard !title.contains(where: \.isNumber) else { continue }
            let region = subtitle.split(separator: ",").first.map { $0.trimmingCharacters(in: .whitespaces) } ?? ""
            let place = title.contains(",") || region.isEmpty ? title : "\(title), \(region)"
            if seen.insert(place.lowercased()).inserted {
                places.append(place)
            }
        }
        return Array(places.prefix(5))
    }
}
