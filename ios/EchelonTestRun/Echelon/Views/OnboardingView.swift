import SwiftUI
import UniformTypeIdentifiers

/// Resume-first onboarding: 1) upload a resume (or skip), 2) review what was found or enter it
/// manually, 3) preferences. Parsing never saves; the reviewed profile is saved at the end.
struct OnboardingView: View {
    @EnvironmentObject var appState: AppState
    @ObservedObject private var matchStore = MatchStore.shared

    // Step index: 1 to 3
    @State private var currentStep: Int = 1
    private let totalSteps = 3

    // Step 1: Resume upload & parsing
    @State private var showDocumentPicker: Bool = false
    @State private var uploadedFileName: String? = nil
    @State private var isParsingResume: Bool = false
    @State private var parsedResumeData: ParsedResumeData? = nil
    /// Shown when the resume couldn't be read (the review step then starts empty).
    @State private var parseFailureMessage: String? = nil
    private let maxResumeBytes = 10 * 1024 * 1024

    // Step 2: Review (education, skills, coursework, experience)
    @State private var name: String = ""
    @State private var university: String = ""
    @State private var degree: String = ""
    @State private var major: String = ""
    @State private var minor: String = ""
    /// Set by ProgramField once the major/minor is a VT program or the student kept it anyway.
    @State private var majorAccepted: String? = nil
    @State private var minorAccepted: String? = nil
    @State private var graduationYear: String = ""
    @State private var gpa: String = ""
    @State private var skills: [String] = []
    @State private var coursework: [String] = []
    @State private var experiences: [String] = []

    // Step 3: Preferences
    @State private var selectedWorkModes: Set<String> = []
    let allWorkModes = ["In-Person", "Hybrid", "Remote"]
    @State private var locationPreferences: [String] = []
    @State private var selectedRoleTypes: Set<String> = []
    @State private var includeAboveLevel: Bool = false
    @State private var compensationTarget: String = ""

    var body: some View {
        ZStack {
            AppTheme.SwiftUIColors.background
                .ignoresSafeArea()

            VStack(spacing: 0) {
                onboardingHeader

                ScrollView(showsIndicators: false) {
                    VStack(alignment: .leading, spacing: 22) {
                        switch currentStep {
                        case 1:
                            step1ResumeUpload
                        case 2:
                            step2Review
                        case 3:
                            step3Preferences
                        default:
                            EmptyView()
                        }
                    }
                    .padding(.horizontal, 24)
                    .padding(.top, 20)
                    .padding(.bottom, 100)
                }

                bottomNavigation
            }
        }
        .sheet(isPresented: $showDocumentPicker) {
            DocumentPickerView { url in
                handleResumeUploaded(url: url)
            }
        }
        .onAppear {
            if name.isEmpty, let userDisp = AuthService.shared.userDisplayName, !userDisp.isEmpty {
                self.name = userDisp
            }
        }
    }

    // MARK: - Header
    private var onboardingHeader: some View {
        VStack(spacing: 12) {
            HStack {
                if currentStep > 1 {
                    Button(action: {
                        withAnimation {
                            currentStep -= 1
                        }
                    }) {
                        Image(systemName: "arrow.left")
                            .font(.system(size: 16, weight: .semibold))
                            .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
                    }
                } else {
                    Spacer().frame(width: 24)
                }
                
                Spacer()
                
                Text("Step \(currentStep) of \(totalSteps)")
                    .font(.system(size: 13, weight: .bold))
                    .foregroundColor(AppTheme.SwiftUIColors.cyan)
                
                Spacer()
                
                HStack(spacing: 12) {
                    if currentStep == 1 && !isParsingResume {
                        Button("Skip") {
                            goToNextStep()
                        }
                        .font(.system(size: 13, weight: .medium))
                        .foregroundColor(AppTheme.SwiftUIColors.textTertiary)
                    }
                    
                    Button("Skip All") {
                        skipOnboarding()
                    }
                    .font(.system(size: 13, weight: .semibold))
                    .foregroundColor(AppTheme.SwiftUIColors.cyan)
                }
            }
            .padding(.horizontal, 24)
            .padding(.top, 16)
            
            // Progress Track
            GeometryReader { geo in
                ZStack(alignment: .leading) {
                    RoundedRectangle(cornerRadius: 3)
                        .fill(Color(hex: "#161D2A"))
                        .frame(height: 5)
                    
                    RoundedRectangle(cornerRadius: 3)
                        .fill(
                            LinearGradient(
                                colors: [AppTheme.SwiftUIColors.blue, AppTheme.SwiftUIColors.cyan],
                                startPoint: .leading,
                                endPoint: .trailing
                            )
                        )
                        .frame(width: geo.size.width * (CGFloat(currentStep) / CGFloat(totalSteps)), height: 5)
                        .animation(.easeInOut(duration: 0.3), value: currentStep)
                }
            }
            .frame(height: 5)
            .padding(.horizontal, 24)
        }
    }
    
    // MARK: - Step 1: Resume Upload
    private var step1ResumeUpload: some View {
        VStack(alignment: .leading, spacing: 18) {
            stepTitle(
                icon: "doc.text.fill",
                title: "Upload Your Resume",
                subtitle: "We'll read your skills, coursework, and experience from it. You'll review everything before it's saved."
            )

            // Upload Box
            VStack(spacing: 16) {
                if let fileName = uploadedFileName {
                    VStack(spacing: 10) {
                        Image(systemName: "checkmark.circle.fill")
                            .font(.system(size: 44))
                            .foregroundColor(AppTheme.SwiftUIColors.green)
                        
                        Text(fileName)
                            .font(.system(size: 15, weight: .bold))
                            .foregroundColor(AppTheme.SwiftUIColors.textPrimary)
                        
                        Button("Upload Different File") {
                            showDocumentPicker = true
                        }
                        .font(.system(size: 12, weight: .semibold))
                        .foregroundColor(AppTheme.SwiftUIColors.cyan)
                    }
                    .padding(24)
                } else {
                    Button(action: {
                        showDocumentPicker = true
                    }) {
                        VStack(spacing: 12) {
                            Circle()
                                .fill(AppTheme.SwiftUIColors.blue.opacity(0.15))
                                .frame(width: 64, height: 64)
                                .overlay(
                                    Image(systemName: "arrow.up.doc.fill")
                                        .font(.system(size: 26))
                                        .foregroundColor(AppTheme.SwiftUIColors.cyan)
                                )
                            
                            Text("Tap to select PDF resume")
                                .font(.system(size: 15, weight: .bold))
                                .foregroundColor(AppTheme.SwiftUIColors.textPrimary)
                            
                            Text("Supports standard PDF files up to 10MB")
                                .font(.system(size: 12))
                                .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
                        }
                        .frame(maxWidth: .infinity)
                        .padding(.vertical, 36)
                    }
                }
            }
            .frame(maxWidth: .infinity)
            .background(AppTheme.SwiftUIColors.glass)
            .clipShape(RoundedRectangle(cornerRadius: AppTheme.Radii.r22))
            .overlay(
                RoundedRectangle(cornerRadius: AppTheme.Radii.r22)
                    .stroke(
                        uploadedFileName != nil ? AppTheme.SwiftUIColors.green.opacity(0.5) : AppTheme.SwiftUIColors.border,
                        style: StrokeStyle(lineWidth: 1.5, dash: uploadedFileName != nil ? [] : [6, 4])
                    )
            )
            
            // Parsing Loading Indicator
            if isParsingResume {
                HStack(spacing: 10) {
                    ProgressView()
                        .progressViewStyle(CircularProgressViewStyle(tint: AppTheme.SwiftUIColors.cyan))
                    Text("Reading your resume. This can take up to a minute...")
                        .font(.system(size: 13, weight: .medium))
                        .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
                }
                .padding(14)
                .frame(maxWidth: .infinity)
                .background(AppTheme.SwiftUIColors.glass)
                .clipShape(RoundedRectangle(cornerRadius: 12))
            }
            
            if let parsed = parsedResumeData, !isParsingResume {
                resultCard(
                    icon: "checkmark.seal.fill",
                    tint: AppTheme.SwiftUIColors.green,
                    title: "Resume read",
                    message: foundSummary(parsed) + " You'll review it on the next step."
                )
            } else if let parseFailureMessage, !isParsingResume {
                resultCard(
                    icon: "exclamationmark.triangle.fill",
                    tint: AppTheme.SwiftUIColors.orange,
                    title: "We couldn't read your resume",
                    message: parseFailureMessage + " You can enter your details on the next step."
                )
            }

            if uploadedFileName == nil && !isParsingResume {
                Button(action: { goToNextStep() }) {
                    Text("I don't have a resume")
                        .font(.system(size: 13.5, weight: .semibold))
                        .foregroundColor(AppTheme.SwiftUIColors.cyan)
                        .frame(maxWidth: .infinity)
                }
            }
        }
    }

    private func resultCard(icon: String, tint: Color, title: String, message: String) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 8) {
                Image(systemName: icon)
                    .foregroundColor(tint)
                Text(title)
                    .font(.system(size: 15, weight: .bold))
                    .foregroundColor(AppTheme.SwiftUIColors.textPrimary)
            }
            Text(message)
                .font(.system(size: 13))
                .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
                .lineSpacing(2)
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Color(hex: "#101622"))
        .clipShape(RoundedRectangle(cornerRadius: AppTheme.Radii.r18))
        .overlay(RoundedRectangle(cornerRadius: AppTheme.Radii.r18).stroke(tint.opacity(0.4), lineWidth: 1))
    }

    private func foundSummary(_ parsed: ParsedResumeData) -> String {
        var parts: [String] = []
        func add(_ count: Int, _ noun: String) {
            if count > 0 { parts.append("\(count) \(noun)\(count == 1 ? "" : "s")") }
        }
        add(parsed.skills?.count ?? 0, "skill")
        add(parsed.coursework?.count ?? 0, "course")
        add(parsed.experience?.count ?? 0, "experience")
        return parts.isEmpty
            ? "We didn't find skills, coursework, or experience listed."
            : "Found " + parts.joined(separator: ", ") + "."
    }

    // MARK: - Step 2: Review
    private var step2Review: some View {
        VStack(alignment: .leading, spacing: 18) {
            if parsedResumeData != nil {
                stepTitle(
                    icon: "checklist",
                    title: "Review What We Found",
                    subtitle: "Remove anything that's wrong and add anything we missed."
                )
            } else {
                stepTitle(
                    icon: "person.text.rectangle.fill",
                    title: "Tell Us About Yourself",
                    subtitle: "Add your major and graduation year, plus any skills, courses, and experience."
                )
            }

            VStack(spacing: 14) {
                fieldInput(title: "Full Name", text: $name, placeholder: "e.g. Jordan Lee")
                fieldInput(title: "University", text: $university, placeholder: "e.g. Virginia Tech")
                ProgramField(
                    title: "Major (required)", placeholder: "Start typing, e.g. Biological Sciences",
                    kind: "majors", text: $major, acceptedValue: $majorAccepted
                )
                ProgramField(
                    title: "Minor (optional)", placeholder: "e.g. Chemistry",
                    kind: "minors", text: $minor, acceptedValue: $minorAccepted
                )

                // Bottom-aligned so the boxes line up even if a label wraps on a narrow screen.
                HStack(alignment: .bottom, spacing: 12) {
                    fieldInput(title: "Grad Year (required)", text: $graduationYear, placeholder: "2028")
                        .keyboardType(.numberPad)
                    fieldInput(title: "GPA (optional)", text: $gpa, placeholder: "3.6")
                        .keyboardType(.decimalPad)
                }
            }
            .padding(18)
            .background(AppTheme.SwiftUIColors.glass)
            .clipShape(RoundedRectangle(cornerRadius: AppTheme.Radii.r20))
            .overlay(RoundedRectangle(cornerRadius: AppTheme.Radii.r20).stroke(AppTheme.SwiftUIColors.border, lineWidth: 1))

            ChipGroupEditor(
                title: "Skills",
                icon: "hammer.fill",
                placeholder: "Add a skill (e.g. Excel, PCR, Python)",
                tint: AppTheme.SwiftUIColors.cyan,
                emptyHint: "No skills yet. Add tools, techniques, or languages you know.",
                validation: .vocab("skills"),
                noun: "skill",
                items: $skills
            )
            ChipGroupEditor(
                title: "Coursework",
                icon: "books.vertical.fill",
                placeholder: "Add a course (e.g. CS 3114, Organic Chemistry)",
                tint: AppTheme.SwiftUIColors.blue,
                emptyHint: "No courses yet. Add relevant courses you've taken.",
                validation: .courseCode,
                noun: "course",
                items: $coursework
            )
            ChipGroupEditor(
                title: "Experience & Projects",
                icon: "briefcase.fill",
                placeholder: "e.g. Research Assistant @ VT Biology Lab",
                tint: AppTheme.SwiftUIColors.green,
                showsRows: true,
                maxLength: 200,
                emptyHint: "No experience yet. Jobs, research, clubs, and projects all count.",
                items: $experiences
            )
        }
    }

    private func collapsed(_ value: String) -> String {
        value.split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    /// A confirmed major (VT program or kept anyway), a confirmed minor if one is entered, and a
    /// plausible graduation year are required to save a profile.
    private var reviewIsComplete: Bool {
        let majorText = collapsed(major)
        let minorText = collapsed(minor)
        guard !majorText.isEmpty, majorAccepted == majorText,
              minorText.isEmpty || minorAccepted == minorText,
              let year = Int(graduationYear.trimmingCharacters(in: .whitespacesAndNewlines)) else {
            return false
        }
        let current = Calendar.current.component(.year, from: Date())
        return (current - 10)...(current + 8) ~= year
    }

    // MARK: - Step 3: Preferences
    private var step3Preferences: some View {
        VStack(alignment: .leading, spacing: 18) {
            stepTitle(
                icon: "slider.horizontal.3",
                title: "Interests & Work Mode",
                subtitle: "Choose what you're looking for, your work style, target locations, and compensation."
            )

            VStack(alignment: .leading, spacing: 16) {
                RoleTypeLevelPicker(roleTypes: $selectedRoleTypes, includeAboveLevel: $includeAboveLevel)

                // Work Modes
                VStack(alignment: .leading, spacing: 8) {
                    Text("Work Mode")
                        .font(.system(size: 13, weight: .semibold))
                        .foregroundColor(AppTheme.SwiftUIColors.textPrimary)
                    
                    HStack(spacing: 8) {
                        ForEach(allWorkModes, id: \.self) { mode in
                            let isSelected = selectedWorkModes.contains(mode)
                            Button(action: {
                                if isSelected { selectedWorkModes.remove(mode) }
                                else { selectedWorkModes.insert(mode) }
                            }) {
                                Text(mode)
                                    .font(.system(size: 12, weight: .semibold))
                                    .foregroundColor(isSelected ? .white : AppTheme.SwiftUIColors.textSecondary)
                                    .padding(.horizontal, 14)
                                    .padding(.vertical, 7)
                                    .background(isSelected ? AppTheme.SwiftUIColors.blue : AppTheme.SwiftUIColors.pillBackground)
                                    .clipShape(Capsule())
                                    .overlay(Capsule().stroke(isSelected ? AppTheme.SwiftUIColors.blue : AppTheme.SwiftUIColors.border, lineWidth: 1))
                            }
                        }
                    }
                }
                
                // Desired Compensation
                compensationDropdown(title: "Target Compensation", selection: $compensationTarget)
                
            }
            .padding(18)
            .background(AppTheme.SwiftUIColors.glass)
            .clipShape(RoundedRectangle(cornerRadius: AppTheme.Radii.r20))
            .overlay(RoundedRectangle(cornerRadius: AppTheme.Radii.r20).stroke(AppTheme.SwiftUIColors.border, lineWidth: 1))

            ChipGroupEditor(
                title: "Preferred Locations",
                icon: "mappin.and.ellipse",
                placeholder: "Add a city or \"Remote\"",
                tint: AppTheme.SwiftUIColors.purple,
                emptyHint: "Optional. Leave empty to see opportunities anywhere.",
                validation: .location,
                noun: "place",
                items: $locationPreferences
            )
        }
    }

    // MARK: - Bottom Navigation Bar
    private var bottomNavigation: some View {
        VStack(spacing: 10) {
            if currentStep == 2 && !reviewIsComplete {
                Text("Choose your major (or keep it anyway) and add your graduation year to continue.")
                    .font(.system(size: 12.5))
                    .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
            }
            HStack {
                if currentStep < totalSteps {
                    let enabled = !isParsingResume && (currentStep != 2 || reviewIsComplete)
                    Button(action: { goToNextStep() }) {
                        HStack(spacing: 6) {
                            Text("Continue")
                            Image(systemName: "arrow.right")
                        }
                        .font(.system(size: 15, weight: .bold))
                        .foregroundColor(.white)
                        .frame(maxWidth: .infinity)
                        .frame(height: 50)
                        .background(
                            LinearGradient(
                                colors: [AppTheme.SwiftUIColors.blue, AppTheme.SwiftUIColors.cyan],
                                startPoint: .leading,
                                endPoint: .trailing
                            )
                        )
                        .clipShape(RoundedRectangle(cornerRadius: AppTheme.Radii.r16))
                        .opacity(enabled ? 1 : 0.45)
                    }
                    .disabled(!enabled)
                } else {
                    VStack(spacing: 12) {
                        Button(action: { completeOnboarding() }) {
                            HStack(spacing: 8) {
                                Image(systemName: "sparkles")
                                Text("Complete Setup & Start Matching")
                            }
                            .font(.system(size: 15, weight: .bold))
                            .foregroundColor(.white)
                            .frame(maxWidth: .infinity)
                            .frame(height: 52)
                            .background(
                                LinearGradient(
                                    colors: [AppTheme.SwiftUIColors.green, AppTheme.SwiftUIColors.cyan],
                                    startPoint: .leading,
                                    endPoint: .trailing
                                )
                            )
                            .clipShape(RoundedRectangle(cornerRadius: AppTheme.Radii.r16))
                            .shadow(color: AppTheme.SwiftUIColors.green.opacity(0.4), radius: 10, x: 0, y: 4)
                        }

                        Button(action: { skipOnboarding() }) {
                            Text("Skip & Continue Offline")
                                .font(.system(size: 13.5, weight: .medium))
                                .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
                        }
                    }
                }
            }
        }
        .padding(.horizontal, 24)
        .padding(.vertical, 16)
        .background(Color(hex: "#090D14").opacity(0.95))
    }

    // MARK: - UI Helpers
    private func stepTitle(icon: String, title: String, subtitle: String) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 8) {
                Image(systemName: icon)
                    .foregroundColor(AppTheme.SwiftUIColors.cyan)
                Text(title)
                    .font(.system(size: 22, weight: .bold))
                    .foregroundColor(AppTheme.SwiftUIColors.textPrimary)
            }
            Text(subtitle)
                .font(.system(size: 13.5))
                .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
                .lineSpacing(3)
        }
    }
    
    private let compensationOptions: [String] = {
        var options: [String] = []
        for rate in stride(from: 15, through: 100, by: 5) {
            options.append("$\(rate)/hr")
        }
        for rate in stride(from: 105, through: 150, by: 5) {
            options.append("$\(rate)/hr")
        }
        options.append("$150+/hr")
        return options
    }()
    
    private func compensationDropdown(title: String, selection: Binding<String>) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(title)
                .font(.system(size: 12, weight: .medium))
                .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
            
            Menu {
                ForEach(compensationOptions, id: \.self) { option in
                    Button(action: {
                        selection.wrappedValue = option
                    }) {
                        HStack {
                            Text(option)
                            if selection.wrappedValue == option || "\(selection.wrappedValue)/hr" == option || selection.wrappedValue == "\(option)+" {
                                Image(systemName: "checkmark")
                            }
                        }
                    }
                }
            } label: {
                HStack {
                    Text(selection.wrappedValue.isEmpty ? "Select hourly compensation" : selection.wrappedValue)
                        .font(.system(size: 14))
                        .foregroundColor(selection.wrappedValue.isEmpty ? AppTheme.SwiftUIColors.textTertiary : AppTheme.SwiftUIColors.textPrimary)
                    
                    Spacer()
                    
                    Image(systemName: "chevron.up.chevron.down")
                        .font(.system(size: 12, weight: .medium))
                        .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
                }
                .padding(10)
                .background(Color(hex: "#0E131E"))
                .clipShape(RoundedRectangle(cornerRadius: 8))
                .overlay(RoundedRectangle(cornerRadius: 8).stroke(AppTheme.SwiftUIColors.border, lineWidth: 1))
            }
        }
    }
    
    private func fieldInput(title: String, text: Binding<String>, placeholder: String) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(title)
                .font(.system(size: 12, weight: .medium))
                .foregroundColor(AppTheme.SwiftUIColors.textSecondary)
            TextField(placeholder, text: text)
                .font(.system(size: 14))
                .padding(10)
                .background(Color(hex: "#0E131E"))
                .clipShape(RoundedRectangle(cornerRadius: 8))
                .overlay(RoundedRectangle(cornerRadius: 8).stroke(AppTheme.SwiftUIColors.border, lineWidth: 1))
        }
    }
    
    // MARK: - Actions
    private func goToNextStep() {
        if currentStep < totalSteps {
            withAnimation {
                currentStep += 1
            }
        }
    }

    private func handleResumeUploaded(url: URL) {
        let accessing = url.startAccessingSecurityScopedResource()
        defer {
            if accessing {
                url.stopAccessingSecurityScopedResource()
            }
        }

        let fileName = url.lastPathComponent
        self.uploadedFileName = fileName
        self.parsedResumeData = nil
        self.parseFailureMessage = nil

        guard let data = try? Data(contentsOf: url) else {
            self.parseFailureMessage = "We couldn't open that file."
            return
        }
        guard data.count <= maxResumeBytes else {
            self.parseFailureMessage = "That file is larger than 10 MB."
            return
        }
        self.isParsingResume = true

        Task {
            do {
                let parsed = try await APIService.shared.parseResume(pdfData: data, fileName: fileName)
                await MainActor.run {
                    self.isParsingResume = false
                    self.parsedResumeData = parsed
                    self.applyParsedDataToFields(parsed)
                }
            } catch {
                await MainActor.run {
                    self.isParsingResume = false
                    self.parseFailureMessage = Self.friendlyParseError(error)
                }
            }
        }
    }

    /// The backend's message for errors it explains (busy, too large); a generic one otherwise.
    private static func friendlyParseError(_ error: Error) -> String {
        if case APIError.requestFailed(let code, let message) = error, [400, 413, 503].contains(code) {
            return message
        }
        if (error as? URLError)?.code == .timedOut {
            return "Reading your resume took too long."
        }
        return "Something went wrong while reading it."
    }

    /// Fills the review step from a parsed resume. Lists are replaced (not merged), so uploading a
    /// different resume doesn't mix the two.
    private func applyParsedDataToFields(_ parsed: ParsedResumeData) {
        if let n = parsed.name, !n.isEmpty { self.name = n }
        if let u = parsed.university, !u.isEmpty { self.university = u }
        if let m = parsed.major, !m.isEmpty { self.major = m }
        if let mi = parsed.minor, !mi.isEmpty { self.minor = mi }
        if let y = parsed.graduationYear { self.graduationYear = "\(y)" }
        self.skills = parsed.skills ?? []
        self.coursework = parsed.coursework ?? []
        self.experiences = parsed.experience ?? []
    }

    private func saveLocalProfile() {
        var profile = matchStore.studentProfile
        if !name.isEmpty { profile.name = name }
        if !university.isEmpty { profile.university = university }
        profile.degree = degree.isEmpty ? nil : degree
        if !major.isEmpty { profile.major = major.trimmingCharacters(in: .whitespacesAndNewlines) }
        profile.minor = minor.isEmpty ? nil : minor
        if let gradYearInt = Int(graduationYear.trimmingCharacters(in: .whitespacesAndNewlines)) {
            profile.graduationYear = gradYearInt
        }
        profile.gpa = Double(gpa)
        profile.coursework = coursework
        profile.skills = skills
        profile.experience = experiences
        profile.workModePreferences = Array(selectedWorkModes)
        profile.locationPreferences = locationPreferences
        profile.roleTypePreferences = RoleTypeChoice.allCases.map(\.rawValue).filter(selectedRoleTypes.contains)
        profile.includeAboveLevel = includeAboveLevel
        profile.compensationPreference = compensationTarget.isEmpty ? nil : compensationTarget

        if let fileName = uploadedFileName {
            profile.resume = Resume(fileName: fileName, parsedData: parsedResumeData)
        } else {
            profile.resume = nil
        }

        matchStore.updateProfile(profile)
    }

    private func skipOnboarding() {
        saveLocalProfile()
        withAnimation {
            self.appState.hasCompletedOnboarding = true
        }
    }

    private func completeOnboarding() {
        saveLocalProfile()
        let profile = matchStore.studentProfile

        // Navigate right away so the student is never stuck on a slow connection.
        withAnimation {
            self.appState.hasCompletedOnboarding = true
        }

        // Save the reviewed profile; the backend standardizes spelling when it saves.
        Task {
            do {
                try await APIService.shared.updateStudentProfile(studentId: profile.id, profile: profile)
                print("PROFILE SYNC: onboarding profile saved")
            } catch {
                print("PROFILE SYNC: onboarding save failed: \(error.localizedDescription)")
            }
        }
    }
}
