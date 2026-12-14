import Foundation
import FirebaseAuth

public enum APIError: LocalizedError {
    case invalidURL
    case invalidResponse
    case authenticationRequired
    case profileRequired
    case requestFailed(statusCode: Int, message: String)
    case serverError(statusCode: Int)
    case decodingError(Error?)

    public var errorDescription: String? {
        switch self {
        case .invalidURL:
            return "The requested URL is invalid."
        case .invalidResponse:
            return "Received invalid server response."
        case .authenticationRequired:
            return "Sign in with Firebase before loading recommendations."
        case .profileRequired:
            return "Complete onboarding before loading recommendations."
        case .requestFailed(let code, let message):
            return "Request failed (\(code)): \(message)"
        case .serverError(let code):
            return "Server error with status code \(code)."
        case .decodingError(let error):
            if let error = error {
                return "Failed to decode response: \(error.localizedDescription)"
            }
            return "Failed to decode response."
        }
    }
}

public final class APIService {
    public static let shared = APIService()
    
    /// Backend root URL, without a trailing slash. Comes from the `API_BASE_URL` build setting
    /// (via Info.plist `APIBaseURL`); Debug builds can override it with an `API_BASE_URL`
    /// environment variable in the Xcode scheme, e.g. http://localhost:8000 for a local backend.
    public var baseURL = APIService.resolveBaseURL()
    private let session = URLSession.shared
    
    private init() {}

    static let defaultBaseURL = "https://echelon-api.opsh.io"

    static func resolveBaseURL(
        environment: [String: String] = ProcessInfo.processInfo.environment,
        infoDictionary: [String: Any]? = Bundle.main.infoDictionary
    ) -> String {
        #if DEBUG
        if let override = cleaned(environment["API_BASE_URL"]) {
            return override
        }
        #endif
        // An unexpanded "$(API_BASE_URL)" means the build setting is missing.
        if let configured = cleaned(infoDictionary?["APIBaseURL"] as? String), !configured.hasPrefix("$(") {
            return configured
        }
        return defaultBaseURL
    }

    private static func cleaned(_ value: String?) -> String? {
        guard var url = value?.trimmingCharacters(in: .whitespacesAndNewlines), !url.isEmpty else {
            return nil
        }
        while url.hasSuffix("/") { url.removeLast() }
        return url.isEmpty ? nil : url
    }
    
    // MARK: - Auth Header Helper
    private func applyAuthHeader(to request: inout URLRequest) async {
        if let token = await AuthService.shared.getIDToken() {
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }
    }
    
    // MARK: - Health Check
    public func healthCheck() async throws -> HealthResponse {
        guard let url = URL(string: "\(baseURL)/health") else {
            throw APIError.invalidURL
        }
        let (data, response) = try await session.data(from: url)
        try validateResponse(response)
        return try JSONDecoder().decode(HealthResponse.self, from: data)
    }
    
    // MARK: - Recommendations (Databricks + Gemini Pipeline)
    public func getRecommendations(limit: Int = 7) async throws -> RecommendationsResponse {
        var components = URLComponents(string: "\(baseURL)/api/opportunities/recommendations")
        components?.queryItems = [
            URLQueryItem(name: "limit", value: "\(limit)")
        ]
        guard let url = components?.url else {
            throw APIError.invalidURL
        }
        
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.timeoutInterval = 12.0
        await applyAuthHeader(to: &request)
        
        let (data, response) = try await session.data(for: request)
        
        guard let httpRes = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }
        
        if httpRes.statusCode == 401 {
            throw APIError.authenticationRequired
        } else if httpRes.statusCode == 404 {
            throw APIError.profileRequired
        } else if !(200...299).contains(httpRes.statusCode) {
            let errorMsg = String(data: data, encoding: .utf8) ?? "Unknown Error"
            throw APIError.requestFailed(statusCode: httpRes.statusCode, message: errorMsg)
        }
        
        do {
            return try JSONDecoder().decode(RecommendationsResponse.self, from: data)
        } catch {
            throw APIError.decodingError(error)
        }
    }
    
    // MARK: - Opportunity Batch Recommendations (Batches of 7)
    /// The next batch of cards. The backend never returns listings the student already swiped;
    /// the local filter below also hides anything swiped on this device. There is no refresh limit.
    public func getOpportunityBatch(studentId: String, limit: Int = 7, isRefresh: Bool = false) async throws -> OpportunityBatch {
        var fetchedCards: [OpportunityCard] = []
        
        do {
            let recResponse = try await getRecommendations(limit: limit)
            fetchedCards = recResponse.opportunities.map { $0.card }
        } catch {
            // Direct fetch attempt if direct OpportunityBatch returned
            if var components = URLComponents(string: "\(baseURL)/api/opportunities/recommendations") {
                components.queryItems = [URLQueryItem(name: "limit", value: "\(limit)")]
                if let url = components.url {
                    var request = URLRequest(url: url)
                    request.httpMethod = "GET"
                    request.timeoutInterval = 4.0
                    await applyAuthHeader(to: &request)
                    
                    if let (data, response) = try? await session.data(for: request),
                       let httpResponse = response as? HTTPURLResponse,
                       (200...299).contains(httpResponse.statusCode) {
                        if let batch = try? JSONDecoder().decode(OpportunityBatch.self, from: data), !batch.opportunities.isEmpty {
                            fetchedCards = batch.opportunities
                        } else if let directCards = try? JSONDecoder().decode([OpportunityCard].self, from: data), !directCards.isEmpty {
                            fetchedCards = directCards
                        }
                    }
                }
            }
        }
        
        // Filter out already swiped/matched opportunities
        let validCards = await MainActor.run { () -> [OpportunityCard] in
            let swipedIds = Set(MatchStore.shared.notAppliedMatches.map { $0.opportunity.id })
                .union(MatchStore.shared.appliedMatches.map { $0.opportunity.id })
                .union(MatchStore.shared.passedOpportunityIds)
            let unswiped = fetchedCards.filter { !swipedIds.contains($0.id) }
            
            return Array(unswiped.prefix(limit))
        }
        
        return OpportunityBatch(opportunities: validCards)
    }
    
    public func getRecommendations(studentId: String, limit: Int = 7) async throws -> [OpportunityCard] {
        let batch = try await getOpportunityBatch(studentId: studentId, limit: limit, isRefresh: false)
        return batch.opportunities
    }
    
    // MARK: - Swipe Tracking
    public func recordSwipe(studentId: String, opportunityId: String, direction: String) async throws -> SwipeResponse {
        guard let url = URL(string: "\(baseURL)/api/swipes") else {
            throw APIError.invalidURL
        }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 6.0
        await applyAuthHeader(to: &request)
        
        let body: [String: Any] = [
            "opportunity_id": opportunityId,
            "direction": direction
        ]
        request.httpBody = try JSONSerialization.data(withJSONObject: body)
        
        let (data, response) = try await session.data(for: request)
        try validateResponse(response)
        return try JSONDecoder().decode(SwipeResponse.self, from: data)
    }
    
    // MARK: - Saved Opportunities (Databricks)
    public func getSavedOpportunities() async throws -> SavedMatches {
        guard let url = URL(string: "\(baseURL)/api/saved") else {
            throw APIError.invalidURL
        }
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.timeoutInterval = 8.0
        await applyAuthHeader(to: &request)
        
        let (data, response) = try await session.data(for: request)
        try validateResponse(response)
        
        struct SavedResponse: Decodable {
            let student_id: String?
            let opportunities: [Opportunity]
            let applications: [ApplicationRecord]?
        }
        let saved = try JSONDecoder().decode(SavedResponse.self, from: data)
        let cards = saved.opportunities.map { opp in
            OpportunityCard(
                id: opp.id,
                title: opp.title,
                organization: opp.organization,
                opportunityType: opp.opportunityType,
                description: opp.description,
                fullDescription: opp.description,
                skills: opp.skills,
                preferredSkills: opp.interests,
                qualifications: opp.eligibility,
                responsibilities: nil,
                coursework: opp.majors,
                location: opp.location,
                workMode: opp.remoteStatus,
                paid: opp.compensation != nil,
                deadline: opp.deadline,
                applyUrl: opp.applyUrl ?? opp.sourceUrl,
                explanation: nil,
                compensation: opp.compensation,
                duration: opp.timeCommitment,
                startDate: nil,
                matchPercentage: nil,
                matchAnalysis: nil,
                imageUrl: nil,
                organizationLogoUrl: nil,
                companyLogoName: nil,
                accentHex: nil
            )
        }
        return SavedMatches(opportunities: cards, applications: saved.applications ?? [])
    }

    /// Removes a match on the backend (and its application). Succeeds if it was already gone.
    public func removeSavedOpportunity(opportunityId: String) async throws {
        guard let url = URL(string: "\(baseURL)/api/saved/\(opportunityId)") else {
            throw APIError.invalidURL
        }
        var request = URLRequest(url: url)
        request.httpMethod = "DELETE"
        request.timeoutInterval = 8.0
        await applyAuthHeader(to: &request)
        let (_, response) = try await session.data(for: request)
        try validateResponse(response)
    }
    
    // MARK: - Opportunity Application Submission
    public func applyOpportunity(studentId: String, opportunityId: String) async throws -> ApplicationRecord {
        guard let url = URL(string: "\(baseURL)/api/opportunities/\(opportunityId)/apply") else {
            throw APIError.invalidURL
        }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 6.0
        await applyAuthHeader(to: &request)
        
        let body: [String: Any] = [
            "student_id": studentId
        ]
        request.httpBody = try JSONSerialization.data(withJSONObject: body)
        
        let (data, response) = try await session.data(for: request)
        try validateResponse(response)
        return try JSONDecoder().decode(ApplicationRecord.self, from: data)
    }
    
    // MARK: - AI Match Chatbot (Calls Echelon Agent Service)
    public func sendChatMessage(
        opportunityId: String,
        studentId: String,
        message: String,
        context: OpportunityChatContext
    ) async throws -> String {
        // Backend agent conversational endpoint
        if let agentURL = URL(string: "\(baseURL)/api/agent/chat") {
            var request = URLRequest(url: agentURL)
            request.httpMethod = "POST"
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.timeoutInterval = 15.0
            await applyAuthHeader(to: &request)
            
            let payload: [String: Any] = [
                "message": message
            ]
            if let bodyData = try? JSONSerialization.data(withJSONObject: payload) {
                request.httpBody = bodyData
                if let (data, resp) = try? await session.data(for: request),
                   let http = resp as? HTTPURLResponse, (200...299).contains(http.statusCode),
                   let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                   let reply = json["reply"] as? String, !reply.isEmpty {
                    return reply
                }
            }
        }
        
        // Fallback to legacy chat route if deployed
        if let chatURL = URL(string: "\(baseURL)/api/chat") {
            var request = URLRequest(url: chatURL)
            request.httpMethod = "POST"
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.timeoutInterval = 10.0
            await applyAuthHeader(to: &request)
            
            let payload: [String: Any] = [
                "opportunity_id": opportunityId,
                "student_id": studentId,
                "message": message,
                "opportunity_title": context.opportunityTitle,
                "organization": context.organization
            ]
            if let bodyData = try? JSONSerialization.data(withJSONObject: payload) {
                request.httpBody = bodyData
                if let (data, resp) = try? await session.data(for: request),
                   let http = resp as? HTTPURLResponse, (200...299).contains(http.statusCode),
                   let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                   let reply = json["reply"] as? String ?? json["message"] as? String, !reply.isEmpty {
                    return reply
                }
            }
        }
        
        throw APIError.requestFailed(statusCode: 500, message: "Agent chat service unavailable.")
    }
    
    // MARK: - Resume Parsing (PDF Upload to /api/profile/parse)
    /// Parses a resume for the student to review. Nothing is saved on the backend.
    /// Throws `APIError.requestFailed` carrying the backend's message (e.g. 503 "Please enter your
    /// details manually") so the UI can show it.
    public func parseResume(pdfData: Data, fileName: String) async throws -> ParsedResumeData {
        guard let url = URL(string: "\(baseURL)/api/profile/parse") else {
            throw APIError.invalidURL
        }

        let boundary = "Boundary-\(UUID().uuidString)"
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        // Reading a resume with Gemini can take a while.
        request.timeoutInterval = 60.0
        await applyAuthHeader(to: &request)

        var body = Data()
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"resume\"; filename=\"\(fileName)\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: application/pdf\r\n\r\n".data(using: .utf8)!)
        body.append(pdfData)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        request.httpBody = body

        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }
        guard (200...299).contains(http.statusCode) else {
            throw APIError.requestFailed(
                statusCode: http.statusCode,
                message: Self.errorDetail(from: data) ?? "Resume parsing failed."
            )
        }
        do {
            return try JSONDecoder().decode(ParsedResumeData.self, from: data)
        } catch {
            throw APIError.decodingError(error)
        }
    }

    /// Suggestions for an onboarding field: kind is "skills", "majors" or "minors".
    public func fetchVocabSuggestions(kind: String, query: String, limit: Int = 6) async throws -> VocabResponse {
        guard var components = URLComponents(string: "\(baseURL)/api/vocab/\(kind)") else {
            throw APIError.invalidURL
        }
        components.queryItems = [
            URLQueryItem(name: "q", value: query),
            URLQueryItem(name: "limit", value: String(limit)),
        ]
        guard let url = components.url else { throw APIError.invalidURL }
        var request = URLRequest(url: url)
        request.timeoutInterval = 8.0
        await applyAuthHeader(to: &request)
        let (data, response) = try await session.data(for: request)
        try validateResponse(response)
        return try JSONDecoder().decode(VocabResponse.self, from: data)
    }

    /// The `detail` string FastAPI puts in error responses, if present.
    static func errorDetail(from data: Data) -> String? {
        guard let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return nil
        }
        return object["detail"] as? String
    }
    
    // MARK: - Fetch Current Profile from Backend
    /// The fields the backend stores; merge them into the device's profile with `StudentProfile.merging`.
    public func fetchCurrentProfile() async throws -> BackendProfile {
        guard let url = URL(string: "\(baseURL)/api/profile/me") else {
            throw APIError.invalidURL
        }
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        await applyAuthHeader(to: &request)
        
        let (data, response) = try await session.data(for: request)
        try validateResponse(response)
        return try JSONDecoder().decode(BackendProfile.self, from: data)
    }
    
    // MARK: - Student Profile Updates & Account Deletion
    public func updateStudentProfile(studentId: String, profile: StudentProfile) async throws {
        guard let url = URL(string: "\(baseURL)/api/profile") else {
            throw APIError.invalidURL
        }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 12.0
        await applyAuthHeader(to: &request)
        
        var payload: [String: Any] = [
            "name": profile.name ?? "",
            "university": profile.university ?? "",
            "degree": profile.degree ?? "",
            "major": profile.major,
            "minor": profile.minor ?? "",
            "graduation_year": profile.graduationYear,
            "gpa": profile.gpa ?? 0.0,
            "skills": profile.skills,
            "interests": profile.interests,
            "coursework": profile.coursework,
            "experience": profile.experience,
            "work_mode_preferences": profile.workModePreferences,
            "location_preferences": profile.locationPreferences,
            "role_type_preferences": profile.roleTypePreferences.filter { RoleTypeChoice(rawValue: $0) != nil },
            "include_above_level": profile.includeAboveLevel,
            "bio": profile.bio ?? ""
        ]
        if let comp = profile.compensationPreference {
            payload["compensation_preference"] = comp
        }
        request.httpBody = try JSONSerialization.data(withJSONObject: payload)
        
        let (data, response) = try await session.data(for: request)
        if let httpResponse = response as? HTTPURLResponse {
            print("PROFILE SYNC: POST /api/profile -> HTTP \(httpResponse.statusCode)")
        }
        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }
        guard (200...299).contains(httpResponse.statusCode) else {
            let errorMsg = String(data: data, encoding: .utf8) ?? "Server error (\(httpResponse.statusCode))"
            throw APIError.requestFailed(statusCode: httpResponse.statusCode, message: errorMsg)
        }
        print("PROFILE SYNC: success")
    }
    
    /// Deletes the signed-in student's account on the backend: their data and their Firebase sign-in.
    /// Safe to retry. Throws `requestFailed` with the backend's message when it fails.
    public func deleteAccount() async throws {
        guard let url = URL(string: "\(baseURL)/api/profile") else {
            throw APIError.invalidURL
        }
        var request = URLRequest(url: url)
        request.httpMethod = "DELETE"
        request.timeoutInterval = 15.0
        await applyAuthHeader(to: &request)

        let (data, response) = try await session.data(for: request)
        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }
        guard (200...299).contains(httpResponse.statusCode) else {
            let message = Self.errorDetail(from: data) ?? "We couldn't delete your account. Please try again."
            throw APIError.requestFailed(statusCode: httpResponse.statusCode, message: message)
        }
    }
    
    // MARK: - Auth Verification
    public func verifyAuthMe(token: String) async throws -> AuthMeResponse {
        guard let url = URL(string: "\(baseURL)/api/auth/me") else {
            throw APIError.invalidURL
        }
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        
        let (data, response) = try await session.data(for: request)
        try validateResponse(response)
        return try JSONDecoder().decode(AuthMeResponse.self, from: data)
    }
    
    private func validateResponse(_ response: URLResponse) throws {
        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }
        guard (200...299).contains(httpResponse.statusCode) else {
            throw APIError.serverError(statusCode: httpResponse.statusCode)
        }
    }
}
