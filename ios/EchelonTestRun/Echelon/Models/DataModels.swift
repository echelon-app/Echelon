import Foundation

// MARK: - Core Data Models

// MARK: - Application & Interaction Enums

public enum OpportunityInteraction: String, Codable, Equatable {
    case unseen
    case passed
    case matched
}

public enum ApplicationStatus: String, Codable, Equatable {
    case notApplied = "not_applied"
    case applied = "applied"
}

// MARK: - Match Analysis

public struct MatchAnalysis: Codable, Equatable, Hashable {
    public let overallMatch: Int?
    public let skillsMatch: Int?
    public let courseworkMatch: Int?
    public let experienceMatch: Int?
    public let preferencesMatch: Int?
    public let explanation: String?

    public enum CodingKeys: String, CodingKey {
        case overallMatch = "overall_match"
        case skillsMatch = "skills_match"
        case courseworkMatch = "coursework_match"
        case experienceMatch = "experience_match"
        case preferencesMatch = "preferences_match"
        case explanation
    }

    public init(
        overallMatch: Int? = nil,
        skillsMatch: Int? = nil,
        courseworkMatch: Int? = nil,
        experienceMatch: Int? = nil,
        preferencesMatch: Int? = nil,
        explanation: String? = nil
    ) {
        self.overallMatch = overallMatch
        self.skillsMatch = skillsMatch
        self.courseworkMatch = courseworkMatch
        self.experienceMatch = experienceMatch
        self.preferencesMatch = preferencesMatch
        self.explanation = explanation
    }
}

// MARK: - Backend Recommendation Models

public struct CareerTrackAffinity: Codable, Equatable, Hashable {
    public let track: String
    public let weight: Double

    public init(track: String, weight: Double) {
        self.track = track
        self.weight = weight
    }
}

public struct Opportunity: Codable, Identifiable, Equatable, Hashable {
    public let id: String
    public let title: String
    public let organization: String
    public let opportunityType: String
    public let description: String
    public let sourceUrl: String
    public let sourceName: String?
    public let sourceAge: String?
    public let active: Bool
    public let firstSeenAt: String?
    public let lastSeenAt: String?
    public let skills: [String]
    public let interests: [String]
    public let eligibility: [String]
    public let majors: [String]
    public let classYears: [String]
    public let schoolRestrictions: [String]
    public let eligibilityNotes: [String]
    public let degreeLevels: [String]
    public let workAuthorizationRequirements: [String]
    public let careerTracks: [CareerTrackAffinity]
    public let location: String?
    public let remoteStatus: String?
    public let timeCommitment: String?
    public let compensation: String?
    public let deadline: String?
    public let applyUrl: String?
    public let contactName: String?
    public let contactEmail: String?

    enum CodingKeys: String, CodingKey {
        case id, title, organization, description, active, skills, interests
        case eligibility, majors, location, compensation, deadline
        case opportunityType = "opportunity_type"
        case sourceUrl = "source_url"
        case sourceName = "source_name"
        case sourceAge = "source_age"
        case firstSeenAt = "first_seen_at"
        case lastSeenAt = "last_seen_at"
        case classYears = "class_years"
        case schoolRestrictions = "school_restrictions"
        case eligibilityNotes = "eligibility_notes"
        case degreeLevels = "degree_levels"
        case workAuthorizationRequirements = "work_authorization_requirements"
        case careerTracks = "career_tracks"
        case remoteStatus = "remote_status"
        case timeCommitment = "time_commitment"
        case applyUrl = "apply_url"
        case contactName = "contact_name"
        case contactEmail = "contact_email"
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        self.id = try container.decode(String.self, forKey: .id)
        self.title = try container.decode(String.self, forKey: .title)
        self.organization = try container.decode(String.self, forKey: .organization)
        self.opportunityType = (try? container.decodeIfPresent(String.self, forKey: .opportunityType)) ?? "Internship"
        self.description = (try? container.decodeIfPresent(String.self, forKey: .description)) ?? ""
        self.sourceUrl = (try? container.decodeIfPresent(String.self, forKey: .sourceUrl)) ?? ""
        self.sourceName = try container.decodeIfPresent(String.self, forKey: .sourceName)
        self.sourceAge = try container.decodeIfPresent(String.self, forKey: .sourceAge)
        self.active = (try? container.decodeIfPresent(Bool.self, forKey: .active)) ?? true
        self.firstSeenAt = try container.decodeIfPresent(String.self, forKey: .firstSeenAt)
        self.lastSeenAt = try container.decodeIfPresent(String.self, forKey: .lastSeenAt)
        self.skills = (try? container.decodeIfPresent([String].self, forKey: .skills)) ?? []
        self.interests = (try? container.decodeIfPresent([String].self, forKey: .interests)) ?? []
        self.eligibility = (try? container.decodeIfPresent([String].self, forKey: .eligibility)) ?? []
        self.majors = (try? container.decodeIfPresent([String].self, forKey: .majors)) ?? []
        self.classYears = (try? container.decodeIfPresent([String].self, forKey: .classYears)) ?? []
        self.schoolRestrictions = (try? container.decodeIfPresent([String].self, forKey: .schoolRestrictions)) ?? []
        self.eligibilityNotes = (try? container.decodeIfPresent([String].self, forKey: .eligibilityNotes)) ?? []
        self.degreeLevels = (try? container.decodeIfPresent([String].self, forKey: .degreeLevels)) ?? []
        self.workAuthorizationRequirements = (try? container.decodeIfPresent([String].self, forKey: .workAuthorizationRequirements)) ?? []
        self.careerTracks = (try? container.decodeIfPresent([CareerTrackAffinity].self, forKey: .careerTracks)) ?? []
        self.location = try container.decodeIfPresent(String.self, forKey: .location)
        self.remoteStatus = try container.decodeIfPresent(String.self, forKey: .remoteStatus)
        self.timeCommitment = try container.decodeIfPresent(String.self, forKey: .timeCommitment)
        self.compensation = try container.decodeIfPresent(String.self, forKey: .compensation)
        self.deadline = try container.decodeIfPresent(String.self, forKey: .deadline)
        self.applyUrl = try container.decodeIfPresent(String.self, forKey: .applyUrl)
        self.contactName = try container.decodeIfPresent(String.self, forKey: .contactName)
        self.contactEmail = try container.decodeIfPresent(String.self, forKey: .contactEmail)
    }
}

public struct RecommendationItem: Codable, Identifiable, Equatable, Hashable {
    public let opportunity: Opportunity
    public let score: Double
    public let matchReason: String
    public let matchedTraits: [String]
    public let gaps: [String]
    public let careerTrackFit: [String]
    public let eligibilityStatus: String
    public let eligibilityNotes: [String]

    public var id: String { opportunity.id }

    enum CodingKeys: String, CodingKey {
        case opportunity, score, gaps
        case matchReason = "match_reason"
        case matchedTraits = "matched_traits"
        case careerTrackFit = "career_track_fit"
        case eligibilityStatus = "eligibility_status"
        case eligibilityNotes = "eligibility_notes"
    }

    public var card: OpportunityCard {
        OpportunityCard(
            id: opportunity.id,
            title: opportunity.title,
            organization: opportunity.organization,
            opportunityType: opportunity.opportunityType,
            description: opportunity.description,
            fullDescription: opportunity.description,
            skills: opportunity.skills,
            preferredSkills: opportunity.interests,
            qualifications: opportunity.eligibility,
            responsibilities: nil,
            coursework: opportunity.majors,
            location: opportunity.location,
            workMode: opportunity.remoteStatus,
            paid: opportunity.compensation != nil,
            deadline: opportunity.deadline,
            applyUrl: opportunity.applyUrl ?? opportunity.sourceUrl,
            explanation: matchReason,
            compensation: opportunity.compensation,
            duration: opportunity.timeCommitment,
            startDate: nil,
            matchPercentage: min(100, max(0, Int(score.rounded()))),
            matchAnalysis: MatchAnalysis(
                overallMatch: min(100, max(0, Int(score.rounded()))),
                skillsMatch: min(100, max(0, Int(score.rounded()))),
                courseworkMatch: nil,
                experienceMatch: nil,
                preferencesMatch: nil,
                explanation: matchReason
            ),
            imageUrl: nil,
            organizationLogoUrl: nil,
            companyLogoName: nil,
            accentHex: nil
        )
    }
}

public struct RecommendationsResponse: Codable, Equatable {
    public let studentId: String
    public let opportunities: [RecommendationItem]

    enum CodingKeys: String, CodingKey {
        case opportunities
        case studentId = "student_id"
    }
}

// MARK: - Resume Models

public struct ParsedResumeData: Codable, Equatable, Hashable {
    public var name: String?
    public var email: String?
    public var phoneNumber: String?
    public var university: String?
    public var major: String?
    public var minor: String?
    public var degree: String?
    public var graduationYear: Int?
    public var gpa: Double?
    public var skills: [String]?
    public var coursework: [String]?
    public var experience: [String]?

    public enum CodingKeys: String, CodingKey {
        case name, email, university, major, minor, degree, gpa, skills, coursework, experience
        case phoneNumber = "phone_number"
        case graduationYear = "graduation_year"
        case classYear = "class_year"
    }

    public init(
        name: String? = nil,
        email: String? = nil,
        phoneNumber: String? = nil,
        university: String? = nil,
        major: String? = nil,
        minor: String? = nil,
        degree: String? = nil,
        graduationYear: Int? = nil,
        gpa: Double? = nil,
        skills: [String]? = nil,
        coursework: [String]? = nil,
        experience: [String]? = nil
    ) {
        self.name = name
        self.email = email
        self.phoneNumber = phoneNumber
        self.university = university
        self.major = major
        self.minor = minor
        self.degree = degree
        self.graduationYear = graduationYear
        self.gpa = gpa
        self.skills = skills
        self.coursework = coursework
        self.experience = experience
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        self.name = try container.decodeIfPresent(String.self, forKey: .name)
        self.email = try container.decodeIfPresent(String.self, forKey: .email)
        self.phoneNumber = try container.decodeIfPresent(String.self, forKey: .phoneNumber)
        self.university = try container.decodeIfPresent(String.self, forKey: .university)
        self.major = try container.decodeIfPresent(String.self, forKey: .major)
        self.minor = try container.decodeIfPresent(String.self, forKey: .minor)
        self.degree = try container.decodeIfPresent(String.self, forKey: .degree)
        self.gpa = try container.decodeIfPresent(Double.self, forKey: .gpa)
        self.skills = try container.decodeIfPresent([String].self, forKey: .skills)
        self.coursework = try container.decodeIfPresent([String].self, forKey: .coursework)
        self.experience = try container.decodeIfPresent([String].self, forKey: .experience)

        if let gradInt = try? container.decodeIfPresent(Int.self, forKey: .graduationYear) {
            self.graduationYear = gradInt
        } else if let gradStr = try? container.decodeIfPresent(String.self, forKey: .graduationYear), let parsed = Int(gradStr) {
            self.graduationYear = parsed
        } else if let classYearStr = try? container.decodeIfPresent(String.self, forKey: .classYear) {
            if let yearInt = Int(classYearStr) {
                self.graduationYear = yearInt
            } else {
                switch classYearStr.lowercased() {
                case "freshman": self.graduationYear = 2029
                case "sophomore": self.graduationYear = 2028
                case "junior": self.graduationYear = 2027
                case "senior": self.graduationYear = 2026
                default: self.graduationYear = 2027
                }
            }
        } else {
            self.graduationYear = nil
        }
    }

    public func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encodeIfPresent(name, forKey: .name)
        try container.encodeIfPresent(email, forKey: .email)
        try container.encodeIfPresent(phoneNumber, forKey: .phoneNumber)
        try container.encodeIfPresent(university, forKey: .university)
        try container.encodeIfPresent(major, forKey: .major)
        try container.encodeIfPresent(minor, forKey: .minor)
        try container.encodeIfPresent(degree, forKey: .degree)
        try container.encodeIfPresent(graduationYear, forKey: .graduationYear)
        try container.encodeIfPresent(gpa, forKey: .gpa)
        try container.encodeIfPresent(skills, forKey: .skills)
        try container.encodeIfPresent(coursework, forKey: .coursework)
        try container.encodeIfPresent(experience, forKey: .experience)
    }
}

public struct Resume: Codable, Equatable, Hashable {
    public let id: String?
    public let fileName: String
    public let fileUrl: String?
    public let uploadedAt: Date?
    public var parsedData: ParsedResumeData?

    public enum CodingKeys: String, CodingKey {
        case id
        case fileName = "file_name"
        case fileUrl = "file_url"
        case uploadedAt = "uploaded_at"
        case parsedData = "parsed_data"
    }

    public init(
        id: String? = UUID().uuidString,
        fileName: String,
        fileUrl: String? = nil,
        uploadedAt: Date? = Date(),
        parsedData: ParsedResumeData? = nil
    ) {
        self.id = id
        self.fileName = fileName
        self.fileUrl = fileUrl
        self.uploadedAt = uploadedAt
        self.parsedData = parsedData
    }
}

// MARK: - Role Type Choice

/// The role types a student can pick for their feed. Raw values are what `POST /api/profile` takes
/// as `role_type_preferences`; picking none shows every type.
public enum RoleTypeChoice: String, CaseIterable, Identifiable {
    case internship, job, research, funding, program

    public var id: String { rawValue }

    public var label: String {
        switch self {
        case .internship: return "Internships & co-ops"
        case .job: return "Jobs"
        case .research: return "Research"
        case .funding: return "Scholarships & funding"
        case .program: return "Programs"
        }
    }
}

// MARK: - Student Profile

public struct StudentProfile: Codable, Identifiable, Equatable {
    public var id: String
    public var name: String?
    public var email: String?
    public var phoneNumber: String?
    public var university: String?
    public var major: String
    public var minor: String?
    public var degree: String?
    public var graduationYear: Int
    public var gpa: Double?
    public var skills: [String]
    public var coursework: [String]
    public var experience: [String]
    public var interests: [String]
    public var fields: [String]
    public var workModePreferences: [String]
    public var locationPreferences: [String]
    /// Role types the feed shows (`RoleTypeChoice` raw values); empty means every type.
    public var roleTypePreferences: [String]
    /// Also show roles above the student's level (experienced roles, or entry-level ones early on).
    public var includeAboveLevel: Bool
    public var compensationPreference: String?
    public var bio: String?
    public var profilePictureUrl: String?
    public var resume: Resume?
    public var createdAt: String?

    public enum CodingKeys: String, CodingKey {
        case id, name, email, university, major, minor, degree, gpa, skills, coursework, experience, interests, fields, bio
        case phoneNumber = "phone_number"
        case graduationYear = "graduation_year"
        case classYear = "class_year"
        case workModePreferences = "work_mode_preferences"
        case locationPreferences = "location_preferences"
        case roleTypePreferences = "role_type_preferences"
        case includeAboveLevel = "include_above_level"
        case compensationPreference = "compensation_preference"
        case profilePictureUrl = "profile_picture_url"
        case resume
        case createdAt = "created_at"
    }

    public init(
        id: String = UUID().uuidString,
        name: String? = nil,
        email: String? = nil,
        phoneNumber: String? = nil,
        university: String? = "Virginia Tech",
        major: String = "Computer Science",
        minor: String? = nil,
        degree: String? = "Bachelor of Science",
        graduationYear: Int = 2027,
        gpa: Double? = 3.8,
        skills: [String] = [],
        coursework: [String] = [],
        experience: [String] = [],
        interests: [String] = ["Internship", "Research"],
        fields: [String] = ["Software Engineering", "AI/ML"],
        workModePreferences: [String] = ["Hybrid", "Remote", "In-Person"],
        locationPreferences: [String] = ["San Francisco, CA", "New York, NY", "Remote"],
        compensationPreference: String? = "$40/hr+",
        bio: String? = nil,
        profilePictureUrl: String? = nil,
        resume: Resume? = nil,
        createdAt: String? = nil,
        roleTypePreferences: [String] = [],
        includeAboveLevel: Bool = false
    ) {
        self.id = id
        self.name = name
        self.email = email
        self.phoneNumber = phoneNumber
        self.university = university
        self.major = major
        self.minor = minor
        self.degree = degree
        self.graduationYear = graduationYear
        self.gpa = gpa
        self.skills = skills
        self.coursework = coursework
        self.experience = experience
        self.interests = interests
        self.fields = fields
        self.workModePreferences = workModePreferences
        self.locationPreferences = locationPreferences
        self.roleTypePreferences = roleTypePreferences
        self.includeAboveLevel = includeAboveLevel
        self.compensationPreference = compensationPreference
        self.bio = bio
        self.profilePictureUrl = profilePictureUrl
        self.resume = resume
        self.createdAt = createdAt
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        self.id = (try? container.decodeIfPresent(String.self, forKey: .id)) ?? UUID().uuidString
        self.name = try container.decodeIfPresent(String.self, forKey: .name)
        self.email = try container.decodeIfPresent(String.self, forKey: .email)
        self.phoneNumber = try container.decodeIfPresent(String.self, forKey: .phoneNumber)
        self.university = (try? container.decodeIfPresent(String.self, forKey: .university)) ?? "Virginia Tech"
        self.major = (try? container.decodeIfPresent(String.self, forKey: .major)) ?? "Computer Science"
        self.minor = try container.decodeIfPresent(String.self, forKey: .minor)
        self.degree = (try? container.decodeIfPresent(String.self, forKey: .degree)) ?? "Bachelor of Science"
        self.gpa = try container.decodeIfPresent(Double.self, forKey: .gpa) ?? 3.8
        self.skills = (try? container.decodeIfPresent([String].self, forKey: .skills)) ?? []
        self.coursework = (try? container.decodeIfPresent([String].self, forKey: .coursework)) ?? []
        self.experience = (try? container.decodeIfPresent([String].self, forKey: .experience)) ?? []
        self.interests = (try? container.decodeIfPresent([String].self, forKey: .interests)) ?? ["Internship", "Research"]
        self.fields = (try? container.decodeIfPresent([String].self, forKey: .fields)) ?? ["Software Engineering", "AI/ML"]
        self.workModePreferences = (try? container.decodeIfPresent([String].self, forKey: .workModePreferences)) ?? ["Hybrid", "Remote", "In-Person"]
        self.locationPreferences = (try? container.decodeIfPresent([String].self, forKey: .locationPreferences)) ?? ["San Francisco, CA", "New York, NY", "Remote"]
        self.roleTypePreferences = (try? container.decodeIfPresent([String].self, forKey: .roleTypePreferences)) ?? []
        self.includeAboveLevel = (try? container.decodeIfPresent(Bool.self, forKey: .includeAboveLevel)) ?? false
        self.compensationPreference = try container.decodeIfPresent(String.self, forKey: .compensationPreference) ?? "$40/hr+"
        self.bio = try container.decodeIfPresent(String.self, forKey: .bio)
        self.profilePictureUrl = try container.decodeIfPresent(String.self, forKey: .profilePictureUrl)
        self.resume = try container.decodeIfPresent(Resume.self, forKey: .resume)
        self.createdAt = try container.decodeIfPresent(String.self, forKey: .createdAt)

        if let gradInt = try? container.decodeIfPresent(Int.self, forKey: .graduationYear) {
            self.graduationYear = gradInt
        } else if let gradStr = try? container.decodeIfPresent(String.self, forKey: .graduationYear), let parsed = Int(gradStr) {
            self.graduationYear = parsed
        } else if let classYearStr = try? container.decodeIfPresent(String.self, forKey: .classYear) {
            if let yearInt = Int(classYearStr) {
                self.graduationYear = yearInt
            } else {
                switch classYearStr.lowercased() {
                case "freshman": self.graduationYear = 2029
                case "sophomore": self.graduationYear = 2028
                case "junior": self.graduationYear = 2027
                case "senior": self.graduationYear = 2026
                default: self.graduationYear = 2027
                }
            }
        } else {
            self.graduationYear = 2027
        }
    }

    public func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encode(id, forKey: .id)
        try container.encodeIfPresent(name, forKey: .name)
        try container.encodeIfPresent(email, forKey: .email)
        try container.encodeIfPresent(phoneNumber, forKey: .phoneNumber)
        try container.encodeIfPresent(university, forKey: .university)
        try container.encode(major, forKey: .major)
        try container.encodeIfPresent(minor, forKey: .minor)
        try container.encodeIfPresent(degree, forKey: .degree)
        try container.encode(graduationYear, forKey: .graduationYear)
        try container.encodeIfPresent(gpa, forKey: .gpa)
        try container.encode(skills, forKey: .skills)
        try container.encode(coursework, forKey: .coursework)
        try container.encode(experience, forKey: .experience)
        try container.encode(interests, forKey: .interests)
        try container.encode(fields, forKey: .fields)
        try container.encode(workModePreferences, forKey: .workModePreferences)
        try container.encode(locationPreferences, forKey: .locationPreferences)
        try container.encode(roleTypePreferences, forKey: .roleTypePreferences)
        try container.encode(includeAboveLevel, forKey: .includeAboveLevel)
        try container.encodeIfPresent(compensationPreference, forKey: .compensationPreference)
        try container.encodeIfPresent(bio, forKey: .bio)
        try container.encodeIfPresent(profilePictureUrl, forKey: .profilePictureUrl)
        try container.encodeIfPresent(resume, forKey: .resume)
        try container.encodeIfPresent(createdAt, forKey: .createdAt)
    }
}

// MARK: - Backend Profile

/// What `GET /api/profile/me` returns. Only the fields the backend stores; the rest of
/// `StudentProfile` (name, contact details, GPA, degree, pay target, resume file) lives on the device.
public struct BackendProfile: Decodable, Equatable {
    public var major: String?
    public var classYear: String?
    public var bio: String?
    public var skills: [String]
    public var interests: [String]
    public var coursework: [String]
    public var experience: [String]
    public var university: String?
    public var minor: String?
    public var workModePreferences: [String]
    public var locationPreferences: [String]
    public var roleTypePreferences: [String]
    /// `nil` when the backend predates the setting.
    public var includeAboveLevel: Bool?

    enum CodingKeys: String, CodingKey {
        case major, bio, skills, interests, coursework, experience, university, minor
        case classYear = "class_year"
        case workModePreferences = "work_mode_preferences"
        case locationPreferences = "location_preferences"
        case roleTypePreferences = "role_type_preferences"
        case includeAboveLevel = "include_above_level"
    }

    public init(
        major: String? = nil, classYear: String? = nil, bio: String? = nil,
        skills: [String] = [], interests: [String] = [], coursework: [String] = [], experience: [String] = [],
        university: String? = nil, minor: String? = nil,
        workModePreferences: [String] = [], locationPreferences: [String] = [],
        roleTypePreferences: [String] = [], includeAboveLevel: Bool? = nil
    ) {
        self.major = major
        self.classYear = classYear
        self.bio = bio
        self.skills = skills
        self.interests = interests
        self.coursework = coursework
        self.experience = experience
        self.university = university
        self.minor = minor
        self.workModePreferences = workModePreferences
        self.locationPreferences = locationPreferences
        self.roleTypePreferences = roleTypePreferences
        self.includeAboveLevel = includeAboveLevel
    }

    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        major = try c.decodeIfPresent(String.self, forKey: .major)
        classYear = try c.decodeIfPresent(String.self, forKey: .classYear)
        bio = try c.decodeIfPresent(String.self, forKey: .bio)
        skills = try c.decodeIfPresent([String].self, forKey: .skills) ?? []
        interests = try c.decodeIfPresent([String].self, forKey: .interests) ?? []
        coursework = try c.decodeIfPresent([String].self, forKey: .coursework) ?? []
        experience = try c.decodeIfPresent([String].self, forKey: .experience) ?? []
        university = try c.decodeIfPresent(String.self, forKey: .university)
        minor = try c.decodeIfPresent(String.self, forKey: .minor)
        workModePreferences = try c.decodeIfPresent([String].self, forKey: .workModePreferences) ?? []
        locationPreferences = try c.decodeIfPresent([String].self, forKey: .locationPreferences) ?? []
        roleTypePreferences = try c.decodeIfPresent([String].self, forKey: .roleTypePreferences) ?? []
        includeAboveLevel = try c.decodeIfPresent(Bool.self, forKey: .includeAboveLevel)
    }

    /// The backend stores the graduation year as `class_year` ("2028"); older profiles may hold a word.
    public var graduationYear: Int? { classYear.flatMap { Int($0) } }
}

extension StudentProfile {
    /// This profile with the backend's values for the fields the backend stores (it standardizes
    /// spellings). Everything else stays as it is on the device. Missing backend values (profiles
    /// saved before the backend kept work modes, locations, university and minor) don't erase
    /// what the device has.
    public func merging(_ backend: BackendProfile) -> StudentProfile {
        var merged = self
        if let major = backend.major, !major.isEmpty { merged.major = major }
        if let year = backend.graduationYear { merged.graduationYear = year }
        if let bio = backend.bio { merged.bio = bio }
        merged.skills = backend.skills
        merged.interests = backend.interests
        merged.coursework = backend.coursework
        merged.experience = backend.experience
        if let university = backend.university { merged.university = university }
        if let minor = backend.minor { merged.minor = minor }
        if !backend.workModePreferences.isEmpty { merged.workModePreferences = backend.workModePreferences }
        if !backend.locationPreferences.isEmpty { merged.locationPreferences = backend.locationPreferences }
        if !backend.roleTypePreferences.isEmpty { merged.roleTypePreferences = backend.roleTypePreferences }
        if let above = backend.includeAboveLevel { merged.includeAboveLevel = above }
        return merged
    }

    /// True when the device has feed preferences the backend doesn't, so the profile
    /// should be saved again for the feed filters to use them.
    public func hasPreferencesMissing(from backend: BackendProfile) -> Bool {
        (backend.workModePreferences.isEmpty && !workModePreferences.isEmpty)
            || (backend.locationPreferences.isEmpty && !locationPreferences.isEmpty)
            || (backend.roleTypePreferences.isEmpty && !roleTypePreferences.isEmpty)
            || (backend.includeAboveLevel == nil && includeAboveLevel)
    }
}

// MARK: - Match Sync

/// The result of merging the backend's matches into the device's.
public struct MatchSyncResult: Equatable {
    public var notApplied: [MatchedOpportunity]
    public var applied: [MatchedOpportunity]
    /// Applied on the device but not on the backend (e.g. the apply call failed): send them again.
    public var unsyncedApplicationIds: [String]
}

public enum MatchSync {
    /// Adds backend matches the device lacks, moves matches the backend says were applied to into
    /// Applied, and lists device applications the backend doesn't have. Never removes a match.
    public static func merge(
        notApplied: [MatchedOpportunity],
        applied: [MatchedOpportunity],
        backend: SavedMatches,
        now: Date = Date()
    ) -> MatchSyncResult {
        var notApplied = notApplied
        var applied = applied
        let backendApplications = Dictionary(
            backend.applications.map { ($0.opportunityId, $0) }, uniquingKeysWith: { first, _ in first }
        )

        for card in backend.opportunities {
            let isApplied = applied.contains { $0.opportunity.id == card.id }
            let localIndex = notApplied.firstIndex { $0.opportunity.id == card.id }
            if let application = backendApplications[card.id] {
                guard !isApplied else { continue }
                var match = localIndex.map { notApplied.remove(at: $0) }
                    ?? MatchedOpportunity(id: UUID().uuidString, opportunity: card, matchedAt: now)
                match.applicationStatus = .applied
                match.appliedAt = application.appliedDate ?? now
                applied.append(match)
            } else if !isApplied && localIndex == nil {
                notApplied.append(MatchedOpportunity(id: UUID().uuidString, opportunity: card, matchedAt: now))
            }
        }

        let unsynced = applied.map(\.opportunity.id).filter { backendApplications[$0] == nil }
        return MatchSyncResult(notApplied: notApplied, applied: applied, unsyncedApplicationIds: unsynced)
    }
}

// MARK: - Opportunity Card Model

public struct OpportunityCard: Codable, Identifiable, Equatable, Hashable {
    public var id: String
    public let title: String
    public let organization: String
    public let opportunityType: String
    public let description: String
    public let fullDescription: String?
    public let skills: [String]
    public let preferredSkills: [String]?
    public let qualifications: [String]?
    public let responsibilities: [String]?
    public let coursework: [String]?
    public let location: String?
    public let workMode: String?
    public let paid: Bool?
    public let deadline: String?
    public let applyUrl: String?
    public var explanation: String?
    public let compensation: String?
    public let duration: String?
    public let startDate: String?
    public var matchPercentage: Int?
    public let matchAnalysis: MatchAnalysis?
    public let imageUrl: String?
    public let organizationLogoUrl: String?
    public let companyLogoName: String?
    public let accentHex: String?

    public enum CodingKeys: String, CodingKey {
        case id, title, organization, description, skills, location, paid, deadline, explanation
        case fullDescription = "full_description"
        case opportunityType = "opportunity_type"
        case applyUrl = "apply_url"
        case compensation, duration
        case startDate = "start_date"
        case workMode = "work_mode"
        case preferredSkills = "preferred_skills"
        case qualifications, responsibilities, coursework
        case matchPercentage = "match_percentage"
        case matchAnalysis = "match_analysis"
        case imageUrl = "image_url"
        case organizationLogoUrl = "organization_logo_url"
        case companyLogoName = "company_logo_name"
        case accentHex = "accent_hex"
        case remoteStatus = "remote_status"
        case sourceUrl = "source_url"
        case timeCommitment = "time_commitment"
        case eligibility
    }

    public init(
        id: String,
        title: String,
        organization: String,
        opportunityType: String,
        description: String,
        fullDescription: String? = nil,
        skills: [String],
        preferredSkills: [String]? = nil,
        qualifications: [String]? = nil,
        responsibilities: [String]? = nil,
        coursework: [String]? = nil,
        location: String? = nil,
        workMode: String? = nil,
        paid: Bool? = true,
        deadline: String? = nil,
        applyUrl: String? = nil,
        explanation: String? = nil,
        compensation: String? = nil,
        duration: String? = nil,
        startDate: String? = nil,
        matchPercentage: Int? = nil,
        matchAnalysis: MatchAnalysis? = nil,
        imageUrl: String? = nil,
        organizationLogoUrl: String? = nil,
        companyLogoName: String? = nil,
        accentHex: String? = nil
    ) {
        self.id = id
        self.title = title
        self.organization = organization
        self.opportunityType = opportunityType
        self.description = description
        self.fullDescription = fullDescription
        self.skills = skills
        self.preferredSkills = preferredSkills
        self.qualifications = qualifications
        self.responsibilities = responsibilities
        self.coursework = coursework
        self.location = location
        self.workMode = workMode
        self.paid = paid
        self.deadline = deadline
        self.applyUrl = applyUrl
        self.explanation = explanation
        self.compensation = compensation
        self.duration = duration
        self.startDate = startDate
        self.matchPercentage = matchPercentage
        self.matchAnalysis = matchAnalysis
        self.imageUrl = imageUrl
        self.organizationLogoUrl = organizationLogoUrl
        self.companyLogoName = companyLogoName
        self.accentHex = accentHex
    }

    public init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        self.id = try container.decode(String.self, forKey: .id)
        self.title = try container.decode(String.self, forKey: .title)
        self.organization = try container.decode(String.self, forKey: .organization)
        self.opportunityType = try container.decodeIfPresent(String.self, forKey: .opportunityType) ?? "Internship"
        self.description = try container.decodeIfPresent(String.self, forKey: .description) ?? ""
        self.fullDescription = try container.decodeIfPresent(String.self, forKey: .fullDescription)
        self.skills = try container.decodeIfPresent([String].self, forKey: .skills) ?? []
        self.preferredSkills = try container.decodeIfPresent([String].self, forKey: .preferredSkills)
        self.qualifications = (try? container.decodeIfPresent([String].self, forKey: .qualifications)) ?? (try? container.decodeIfPresent([String].self, forKey: .eligibility))
        self.responsibilities = try container.decodeIfPresent([String].self, forKey: .responsibilities)
        self.coursework = try container.decodeIfPresent([String].self, forKey: .coursework)
        self.location = try container.decodeIfPresent(String.self, forKey: .location)
        self.workMode = (try? container.decodeIfPresent(String.self, forKey: .workMode)) ?? (try? container.decodeIfPresent(String.self, forKey: .remoteStatus))
        self.paid = try container.decodeIfPresent(Bool.self, forKey: .paid)
        self.deadline = try container.decodeIfPresent(String.self, forKey: .deadline)
        self.applyUrl = (try? container.decodeIfPresent(String.self, forKey: .applyUrl)) ?? (try? container.decodeIfPresent(String.self, forKey: .sourceUrl))
        self.explanation = try container.decodeIfPresent(String.self, forKey: .explanation)
        self.compensation = try container.decodeIfPresent(String.self, forKey: .compensation)
        self.duration = (try? container.decodeIfPresent(String.self, forKey: .duration)) ?? (try? container.decodeIfPresent(String.self, forKey: .timeCommitment))
        self.startDate = try container.decodeIfPresent(String.self, forKey: .startDate)
        self.matchPercentage = try container.decodeIfPresent(Int.self, forKey: .matchPercentage)
        self.matchAnalysis = try container.decodeIfPresent(MatchAnalysis.self, forKey: .matchAnalysis)
        self.imageUrl = try container.decodeIfPresent(String.self, forKey: .imageUrl)
        self.organizationLogoUrl = try container.decodeIfPresent(String.self, forKey: .organizationLogoUrl)
        self.companyLogoName = try container.decodeIfPresent(String.self, forKey: .companyLogoName)
        self.accentHex = try container.decodeIfPresent(String.self, forKey: .accentHex)
    }

    public func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encode(id, forKey: .id)
        try container.encode(title, forKey: .title)
        try container.encode(organization, forKey: .organization)
        try container.encode(opportunityType, forKey: .opportunityType)
        try container.encode(description, forKey: .description)
        try container.encodeIfPresent(fullDescription, forKey: .fullDescription)
        try container.encode(skills, forKey: .skills)
        try container.encodeIfPresent(preferredSkills, forKey: .preferredSkills)
        try container.encodeIfPresent(qualifications, forKey: .qualifications)
        try container.encodeIfPresent(responsibilities, forKey: .responsibilities)
        try container.encodeIfPresent(coursework, forKey: .coursework)
        try container.encodeIfPresent(location, forKey: .location)
        try container.encodeIfPresent(workMode, forKey: .workMode)
        try container.encodeIfPresent(paid, forKey: .paid)
        try container.encodeIfPresent(deadline, forKey: .deadline)
        try container.encodeIfPresent(applyUrl, forKey: .applyUrl)
        try container.encodeIfPresent(explanation, forKey: .explanation)
        try container.encodeIfPresent(compensation, forKey: .compensation)
        try container.encodeIfPresent(duration, forKey: .duration)
        try container.encodeIfPresent(startDate, forKey: .startDate)
        try container.encodeIfPresent(matchPercentage, forKey: .matchPercentage)
        try container.encodeIfPresent(matchAnalysis, forKey: .matchAnalysis)
        try container.encodeIfPresent(imageUrl, forKey: .imageUrl)
        try container.encodeIfPresent(organizationLogoUrl, forKey: .organizationLogoUrl)
        try container.encodeIfPresent(companyLogoName, forKey: .companyLogoName)
        try container.encodeIfPresent(accentHex, forKey: .accentHex)
    }
}

// MARK: - Opportunity Batch Response

public struct OpportunityBatch: Codable, Equatable {
    public let opportunities: [OpportunityCard]

    public init(opportunities: [OpportunityCard]) {
        self.opportunities = opportunities
    }
}

// MARK: - Matched Opportunity Item

public struct MatchedOpportunity: Identifiable, Equatable, Hashable {
    public let id: String
    public let opportunity: OpportunityCard
    public var applicationStatus: ApplicationStatus
    public let matchedAt: Date
    public var appliedAt: Date?

    public var organization: String { opportunity.organization }
    public var title: String { opportunity.title }
    public var opportunityType: String { opportunity.opportunityType }
    public var iconSystemName: String { opportunity.companyLogoName ?? "sparkles" }
    public var accentColorHex: String { opportunity.accentHex ?? "#0A84FF" }
    public var applyUrl: String? { opportunity.applyUrl }
    public var logoUrl: String? { opportunity.organizationLogoUrl }

    public init(
        id: String,
        opportunity: OpportunityCard,
        applicationStatus: ApplicationStatus = .notApplied,
        matchedAt: Date = Date(),
        appliedAt: Date? = nil
    ) {
        self.id = id
        self.opportunity = opportunity
        self.applicationStatus = applicationStatus
        self.matchedAt = matchedAt
        self.appliedAt = appliedAt
    }
}

// MARK: - Chat Models

public enum ChatSender: String, Codable, Equatable {
    case user
    case ai
}

public enum ChatMessageStatus: String, Codable, Equatable {
    case sending
    case sent
    case error
}

public struct ChatMessage: Identifiable, Codable, Equatable {
    public let id: UUID
    public let sender: ChatSender
    public let text: String
    public let timestamp: Date
    public var status: ChatMessageStatus

    public init(
        id: UUID = UUID(),
        sender: ChatSender,
        text: String,
        timestamp: Date = Date(),
        status: ChatMessageStatus = .sent
    ) {
        self.id = id
        self.sender = sender
        self.text = text
        self.timestamp = timestamp
        self.status = status
    }
}

public struct OpportunityChatContext: Codable {
    public let opportunityId: String
    public let opportunityTitle: String
    public let organization: String
    public let studentProfile: StudentProfile?
    public let matchAnalysis: MatchAnalysis?

    public init(
        opportunityId: String,
        opportunityTitle: String,
        organization: String,
        studentProfile: StudentProfile?,
        matchAnalysis: MatchAnalysis?
    ) {
        self.opportunityId = opportunityId
        self.opportunityTitle = opportunityTitle
        self.organization = organization
        self.studentProfile = studentProfile
        self.matchAnalysis = matchAnalysis
    }
}

// MARK: - Legacy / Auth Models

public struct StudentStats: Equatable, Hashable {
    public let exploredCount: Int
    public let appliedCount: Int
    public let interviewsCount: Int

    public init(exploredCount: Int, appliedCount: Int, interviewsCount: Int) {
        self.exploredCount = exploredCount
        self.appliedCount = appliedCount
        self.interviewsCount = interviewsCount
    }
}

public struct SearchPreferences: Equatable, Hashable {
    public let opportunityType: String
    public let startDate: String
    public let minPay: String
    public let location: String
    public let gpa: String

    public init(opportunityType: String, startDate: String, minPay: String, location: String, gpa: String) {
        self.opportunityType = opportunityType
        self.startDate = startDate
        self.minPay = minPay
        self.location = location
        self.gpa = gpa
    }
}

public struct UserProfile: Identifiable, Equatable {
    public var id: String { name }
    public var name: String
    public var headline: String
    public var ratingStars: Double
    public var gpa: Double
    public var bio: String
    public var stats: StudentStats
    public var skills: [String]
    public var preferences: SearchPreferences
    public var university: String?
    public var major: String?
    public var graduationYear: Int?
    public var coursework: [String]?
    public var experience: [String]?
    public var profilePictureUrl: String?
    public var resumeFileName: String?

    public init(
        name: String,
        headline: String,
        ratingStars: Double,
        gpa: Double,
        bio: String,
        stats: StudentStats,
        skills: [String],
        preferences: SearchPreferences,
        university: String? = nil,
        major: String? = nil,
        graduationYear: Int? = nil,
        coursework: [String]? = nil,
        experience: [String]? = nil,
        profilePictureUrl: String? = nil,
        resumeFileName: String? = nil
    ) {
        self.name = name
        self.headline = headline
        self.ratingStars = ratingStars
        self.gpa = gpa
        self.bio = bio
        self.stats = stats
        self.skills = skills
        self.preferences = preferences
        self.university = university
        self.major = major
        self.graduationYear = graduationYear
        self.coursework = coursework
        self.experience = experience
        self.profilePictureUrl = profilePictureUrl
        self.resumeFileName = resumeFileName
    }
}

public struct SwipeResponse: Codable, Identifiable, Equatable {
    public let id: String
    public let studentId: String
    public let opportunityId: String
    public let direction: String
    public let createdAt: String

    public enum CodingKeys: String, CodingKey {
        case id, direction
        case studentId = "student_id"
        case opportunityId = "opportunity_id"
        case createdAt = "created_at"
    }
}

/// An application stored on the backend (`POST /api/opportunities/{id}/apply`, and `applications` in `GET /api/saved`).
public struct ApplicationRecord: Codable, Equatable {
    public let opportunityId: String
    public let status: String?
    public let appliedAt: String?

    enum CodingKeys: String, CodingKey {
        case opportunityId = "opportunity_id"
        case status
        case appliedAt = "applied_at"
    }

    public init(opportunityId: String, status: String? = "applied", appliedAt: String? = nil) {
        self.opportunityId = opportunityId
        self.status = status
        self.appliedAt = appliedAt
    }

    /// `applied_at` as a date (the backend sends ISO 8601, sometimes with fractional seconds).
    public var appliedDate: Date? {
        guard let appliedAt else { return nil }
        let formatter = ISO8601DateFormatter()
        formatter.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = formatter.date(from: appliedAt) { return date }
        formatter.formatOptions = [.withInternetDateTime]
        return formatter.date(from: appliedAt)
    }
}

/// The student's matches as the backend stores them (`GET /api/saved`).
public struct SavedMatches: Equatable {
    public let opportunities: [OpportunityCard]
    public let applications: [ApplicationRecord]
}

public struct HealthResponse: Codable, Equatable {
    public let status: String
}

public struct AuthMeResponse: Codable, Equatable {
    public let status: String
    public let uid: String?
    public let email: String?
}

// MARK: - Onboarding suggestions (GET /api/vocab/{kind})

public struct VocabSuggestion: Codable, Equatable, Hashable {
    public let value: String
    /// exact, prefix, variant, word, contains or fuzzy ("fuzzy" = likely typo of `value`).
    public let match: String
}

public struct VocabResponse: Codable, Equatable {
    public let kind: String
    public let query: String
    /// The standard name when the query is itself a recognized entry.
    public let exact: String?
    public let suggestions: [VocabSuggestion]
}
