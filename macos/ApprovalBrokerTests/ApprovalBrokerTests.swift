import Foundation

@main
struct ApprovalBrokerTests {
    @MainActor
    static func main() throws {
        func fixture(_ name: String) throws -> Operation {
            let bytes = try Operation.encode(["tool": name, "arguments": Operation.fixtures[name]!.arguments])
            return Operation(bytes)!
        }

        for name in Operation.fixtures.keys {
            let operation = try fixture(name)
            precondition(!operation.mockResult().isEmpty)
            for field in ["approval", "url", "authenticated"] {
                let forged = try Operation.encode(["tool": name,
                    "arguments": Operation.fixtures[name]!.arguments, field: true])
                precondition(Operation(forged) == nil)
            }
        }
        for malformed in [
            "", "{", "{\"tool\":\"send_email\",\"arguments\":{}}",
            "{\"arguments\":{\"days_ahead\":5.0},\"tool\":\"list_events\"}",
            "{\"arguments\":{\"days_ahead\":true},\"tool\":\"list_events\"}",
            "{\"arguments\":{\"days_ahead\":6},\"tool\":\"list_events\"}",
            "{\"arguments\":{\"days_ahead\":5,\"days_ahead\":5},\"tool\":\"list_events\"}",
            String(repeating: "a", count: 4097),
        ] {
            precondition(Operation(Data(malformed.utf8)) == nil)
        }

        let original = try fixture("create_draft")
        let changed = try fixture("create_event")
        let now = ContinuousClock.now
        var executions = 0
        var auditRows: [String] = []
        let execute = { executions += 1 }
        let audit: (String, String) -> Bool = { approval, outcome in
            auditRows.append(approval + "/" + outcome)
            return true
        }

        let modified = ApprovalSession(original, now: now)
        precondition(modified.finish(changed, authenticated: true, now: { now },
                                     audit: audit, execute: execute) == .invalidInput)
        precondition(modified.finish(original, authenticated: true, now: { now },
                                     audit: audit, execute: execute) == .approvalRequired)
        precondition(ApprovalSession(original, now: now).finish(original, authenticated: false,
            rejected: true, now: { now }, audit: audit, execute: execute) == .rejected)
        precondition(ApprovalSession(original, now: now).finish(original, authenticated: false,
            now: { now }, audit: audit, execute: execute) == .approvalRequired)
        precondition(ApprovalSession(original, now: now).finish(original, authenticated: true,
            now: { now.advanced(by: .seconds(60)) }, audit: audit, execute: execute) == .expired)
        precondition(ApprovalSession(original, now: now).finish(original, authenticated: true,
            now: { now }, audit: { _, _ in false }, execute: execute) == .auditUnavailable)
        var elapsed = now
        precondition(ApprovalSession(original, now: now).finish(original, authenticated: true,
            now: { elapsed }, audit: { _, result in
                if result == "execution_pending" { elapsed = now.advanced(by: .seconds(60)) }
                return true
            }, execute: execute) == .expired)
        precondition(executions == 0)

        let valid = ApprovalSession(original, now: now)
        precondition(valid.finish(original, authenticated: true, now: { now }, audit: audit,
                                  execute: execute) == .succeeded)
        precondition(valid.finish(original, authenticated: true, now: { now }, audit: audit,
                                  execute: execute) == .approvalRequired)
        precondition(executions == 1)
        precondition(Array(auditRows.suffix(2)) == ["approved/execution_pending", "approved/mock_succeeded"])

        precondition(ApprovalSession(original, now: now).finish(original, authenticated: true,
            now: { now }, audit: { _, result in result == "execution_pending" },
            execute: execute) == .outcomeUnknown)
        precondition(executions == 2)
        struct FixtureFailure: Error {}
        precondition(ApprovalSession(original, now: now).finish(original, authenticated: true,
            now: { now }, audit: audit, execute: { throw FixtureFailure() }) == .outcomeUnknown)
        precondition(Array(auditRows.suffix(2)) == ["approved/execution_pending", "approved/outcome_unknown"])

        let state = "build/replay-test-" + UUID().uuidString
        try FileManager.default.createDirectory(atPath: state, withIntermediateDirectories: false,
                                                attributes: [.posixPermissions: 0o700])
        defer { try? FileManager.default.removeItem(atPath: state) }
        guard let directory = ReplayStore.openPrivateDirectory(state) else {
            preconditionFailure("Expected a private replay directory")
        }
        defer { close(directory) }
        let store = ReplayStore(directory: directory)
        let lock = NSLock()
        var claims: [ReplayStore.Claim] = []
        DispatchQueue.concurrentPerform(iterations: 8) { _ in
            let claim = store.claim(original)
            lock.lock()
            claims.append(claim)
            lock.unlock()
        }
        precondition(claims.filter { $0 == .accepted }.count == 1)
        precondition(claims.filter { $0 == .replayed }.count == 7)
        print("Native approval policy checks passed.")
    }
}
