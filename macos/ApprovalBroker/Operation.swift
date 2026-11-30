import CryptoKit
import Darwin
import Foundation

struct Operation {
    static let limit = 4096
    static let fixtures: [String: (arguments: [String: Any], destination: String, effect: String)] = [
        "search_emails": (["query": "fictional mail", "max_results": 5], "Mock inbox",
                          "Find matching fictional message IDs."),
        "read_email": (["message_id": "fictional-id"], "Mock inbox / fictional-id",
                       "Show the fictional message in this window."),
        "create_draft": (["to": "reader@example.invalid", "subject": "Fictional draft",
                           "body": "Fictional message body."], "Mock drafts",
                         "Simulate saving one unsent draft."),
        "list_events": (["days_ahead": 5], "Mock primary calendar",
                        "Show fictional events within five days of the fixture date."),
        "find_free_slots": (["date": "2026-11-25", "duration_minutes": 30], "Mock primary calendar",
                            "Show fictional Jerusalem availability for the specified date."),
        "create_event": (["title": "Fictional event", "start": "2026-11-25T11:00:00+02:00",
                           "end": "2026-11-25T12:00:00+02:00", "description": ""],
                         "Mock primary calendar", "Simulate creating one event without notifications.")
    ]

    let name: String
    let destination: String
    let effect: String
    let arguments: String
    let bytes: Data
    let requestID: String

    static func encode(_ object: [String: Any]) throws -> Data {
        try JSONSerialization.data(withJSONObject: object, options: [.sortedKeys, .withoutEscapingSlashes])
    }

    init?(_ bytes: Data, isolated: Bool = false) {
        guard bytes.count <= Self.limit,
              let object = (try? JSONSerialization.jsonObject(with: bytes)) as? [String: Any],
              let name = object["tool"] as? String, let fixture = Self.fixtures[name],
              let preview = try? JSONSerialization.data(withJSONObject: fixture.arguments,
                  options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes])
        else { return nil }
        var envelope: [String: Any] = ["tool": name, "arguments": fixture.arguments]
        if isolated {
            guard let id = object["request_id"] as? String,
                  UUID(uuidString: id)?.uuidString.lowercased() == id
            else { return nil }
            envelope["request_id"] = id
            self.requestID = id
        } else {
            self.requestID = UUID().uuidString.lowercased()
        }
        guard let expected = try? Self.encode(envelope), bytes == expected else { return nil }
        self.name = name
        self.destination = fixture.destination
        self.effect = fixture.effect
        self.arguments = String(decoding: preview, as: UTF8.self)
        self.bytes = bytes
    }

    func mockResult() -> String {
        switch name {
        case "search_emails": return "Matching message ID: fictional-id"
        case "read_email": return "Subject: Fictional greeting\n\nHello from the offline inbox."
        case "list_events": return "Fixture date: 2026-11-25\nFictional event, 11:00–12:00 Jerusalem"
        case "find_free_slots": return "00:00–11:00 and 12:00–24:00 Jerusalem on 2026-11-25"
        case "create_draft": return "Simulated unsent draft saved."
        case "create_event": return "Simulated event created."
        default: preconditionFailure("Operation must be validated first")
        }
    }
}

enum Outcome: String {
    case approvalRequired = "approval_required"
    case rejected
    case expired
    case invalidInput = "invalid_input"
    case replayed = "request_replayed"
    case unsafeState = "unsafe_state"
    case fixtureUnavailable = "fixture_unavailable"
    case auditUnavailable = "audit_unavailable"
    case outcomeUnknown = "outcome_unknown"
    case succeeded = "mock_succeeded"
}

@MainActor
final class ApprovalSession {
    private let digest: SHA256.Digest
    private let deadline: ContinuousClock.Instant
    private var finished = false

    init(_ operation: Operation, now: ContinuousClock.Instant = .now) {
        digest = SHA256.hash(data: operation.bytes)
        deadline = now.advanced(by: .seconds(60))
    }

    func finish(_ operation: Operation, authenticated: Bool, rejected: Bool = false,
                now: () -> ContinuousClock.Instant = { .now },
                audit: (String, String) -> Bool,
                execute: () throws -> Void) -> Outcome {
        guard !finished else { return .approvalRequired }
        finished = true
        let failure: Outcome?
        if SHA256.hash(data: operation.bytes) != digest { failure = .invalidInput }
        else if now() >= deadline { failure = .expired }
        else if rejected { failure = .rejected }
        else if !authenticated { failure = .approvalRequired }
        else { failure = nil }
        if let failure {
            return audit("denied", failure.rawValue) ? failure : .auditUnavailable
        }
        guard audit("approved", "execution_pending") else { return .auditUnavailable }
        guard now() < deadline else {
            return audit("denied", Outcome.expired.rawValue) ? .expired : .auditUnavailable
        }
        do {
            try execute()
        } catch {
            _ = audit("approved", Outcome.outcomeUnknown.rawValue)
            return .outcomeUnknown
        }
        return audit("approved", "mock_succeeded") ? .succeeded : .outcomeUnknown
    }
}

struct ReplayStore {
    enum Claim { case accepted, replayed, unavailable }

    static func openPrivateDirectory(_ path: String) -> Int32? {
        let fd = open(path, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)
        guard fd >= 0 else { return nil }
        var info = stat()
        guard fstat(fd, &info) == 0, info.st_uid == getuid(),
              info.st_mode & 0o7777 == 0o700 else {
            close(fd)
            return nil
        }
        return fd
    }

    let directory: Int32

    func claim(_ operation: Operation) -> Claim {
        let fd = openat(directory, "request-" + operation.requestID,
                        O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC, 0o600)
        guard fd >= 0 else { return errno == EEXIST ? .replayed : .unavailable }
        defer { close(fd) }
        return fsync(fd) == 0 && fsync(directory) == 0 ? .accepted : .unavailable
    }
}

struct BrokerAudit {
    let path: String
    var directory: Int32 = AT_FDCWD

    func record(tool: String, approval: String, result: String, requestID: String? = nil) -> Bool {
        var fields = [
            "tool": tool, "approval": approval, "result": result,
            "timestamp": ISO8601DateFormatter().string(from: Date())
        ]
        fields["request_id"] = requestID
        guard let row = try? Operation.encode(fields) else { return false }
        let fd = openat(directory, path,
                        O_WRONLY | O_APPEND | O_CREAT | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC, 0o600)
        guard fd >= 0 else { return false }
        defer { close(fd) }
        var info = stat()
        guard fstat(fd, &info) == 0, info.st_uid == getuid(), info.st_nlink == 1,
              info.st_mode & 0o170777 == 0o100600 else { return false }
        let line = row + Data([10])
        let count = line.withUnsafeBytes { write(fd, $0.baseAddress, $0.count) }
        return count == line.count && fsync(fd) == 0
            && (directory == AT_FDCWD || fsync(directory) == 0)
    }
}
