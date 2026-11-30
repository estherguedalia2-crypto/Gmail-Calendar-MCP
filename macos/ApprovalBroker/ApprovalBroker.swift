import AppKit
import CryptoKit
import LocalAuthentication
import SwiftUI

struct GoogleFixtures {
    let python: String
    let script: String

    enum Failure: Error { case unavailable }

    func run(_ mode: [String], input: Data) throws -> Data {
        let process = Process()
        let stdin = Pipe()
        let stdout = Pipe()
        process.executableURL = URL(fileURLWithPath: python)
        process.arguments = ["-I", "-S", "-B", script] + mode
        process.standardInput = stdin
        process.standardOutput = stdout
        process.standardError = FileHandle.nullDevice
        process.environment = [:]
        try process.run()
        defer { if process.isRunning { process.terminate() } }
        try stdin.fileHandleForWriting.write(contentsOf: input)
        try stdin.fileHandleForWriting.close()
        let limit = 65_536
        var data = Data()
        while data.count <= limit,
              let chunk = try stdout.fileHandleForReading.read(upToCount: limit + 1 - data.count),
              !chunk.isEmpty {
            data.append(chunk)
        }
        guard data.count <= limit else { throw Failure.unavailable }
        process.waitUntilExit()
        guard process.terminationStatus == 0, !data.isEmpty,
              String(data: data, encoding: .utf8) != nil else { throw Failure.unavailable }
        return data
    }
}

@MainActor
final class Review: ObservableObject {
    let operation: Operation
    let wirePreview: String?
    private let audit: BrokerAudit
    private let session: ApprovalSession
    private let execute: () throws -> String
    private var context: LAContext?
    @Published private(set) var result: String?
    @Published private(set) var outcome: Outcome?

    init(operation: Operation, audit: BrokerAudit, wirePreview: String?,
         execute: @escaping () throws -> String) {
        self.operation = operation
        self.audit = audit
        self.session = ApprovalSession(operation)
        self.wirePreview = wirePreview
        self.execute = execute
    }

    func approve() {
        guard outcome == nil, context == nil else { return }
        let authentication = LAContext()
        authentication.touchIDAuthenticationAllowableReuseDuration = 0
        context = authentication
        authentication.evaluatePolicy(.deviceOwnerAuthentication,
            localizedReason: "Approve this fictional operation once") { success, _ in
            Task { @MainActor in self.finish(authenticated: success) }
        }
    }

    func finish(authenticated: Bool = false, rejected: Bool = false) {
        guard outcome == nil else { return }
        context?.invalidate()
        context = nil
        let decision = session.finish(operation, authenticated: authenticated, rejected: rejected,
            audit: { audit.record(tool: operation.name, approval: $0, result: $1,
                                  requestID: operation.requestID) },
            execute: { result = try execute() })
        outcome = decision
        print(decision.rawValue)
        fflush(stdout)
        if result == nil && decision != .outcomeUnknown {
            NSApplication.shared.terminate(nil)
        } else {
            DispatchQueue.main.asyncAfter(deadline: .now() + 20) {
                NSApplication.shared.terminate(nil)
            }
        }
    }
}

struct ReviewView: View {
    @ObservedObject var review: Review

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Review requested action").font(.title2.bold())
            Text("Offline simulation · Google disabled").foregroundStyle(.secondary)
            Divider()
            LabeledContent("Tool", value: review.operation.name)
            LabeledContent("Request ID", value: review.operation.requestID)
            LabeledContent("Destination", value: review.operation.destination)
            LabeledContent("Effect", value: review.operation.effect)
            Text("Parameters").font(.headline)
            ScrollView {
                Text(verbatim: review.operation.arguments)
                    .font(.system(.body, design: .monospaced))
                    .textSelection(.enabled)
                if let preview = review.wirePreview {
                    Text("Google request preview · simulation")
                    Text(verbatim: preview)
                        .font(.system(.body, design: .monospaced))
                        .textSelection(.enabled)
                }
            }
            .frame(minHeight: 120)
            if review.result != nil || review.outcome == .outcomeUnknown {
                Divider()
                if let result = review.result {
                    Text("Simulation result").font(.headline)
                    ScrollView { Text(verbatim: result).textSelection(.enabled) }
                }
                if review.outcome == .outcomeUnknown {
                    Text("The simulation outcome could not be confirmed.").foregroundStyle(.secondary)
                }
                Button("Close") { NSApplication.shared.terminate(nil) }
            } else {
                HStack {
                    Text("This request expires after 60 seconds.").foregroundStyle(.secondary)
                    Spacer()
                    Button("Reject") { review.finish(rejected: true) }
                    Button("Approve once…") { review.approve() }.buttonStyle(.borderedProminent)
                }
            }
        }
        .padding(24)
        .frame(minWidth: 580, minHeight: 400)
    }
}

@MainActor
final class WindowDelegate: NSObject, NSWindowDelegate {
    let review: Review
    init(_ review: Review) { self.review = review }

    func windowWillClose(_ notification: Notification) {
        review.finish(rejected: true)
        NSApplication.shared.terminate(nil)
    }
}

@main
struct ApprovalBroker {
    @MainActor
    static func main() throws {
        let args = Array(CommandLine.arguments.dropFirst())
        let fixtures: GoogleFixtures?
        if args.count == 2, args[0] == "--google-fixtures", args[1].hasPrefix("/") {
            let script = URL(fileURLWithPath: CommandLine.arguments[0]).resolvingSymlinksInPath()
                .deletingLastPathComponent().deletingLastPathComponent()
                .appendingPathComponent("gmail_calendar/operator_fixture.py")
            fixtures = GoogleFixtures(python: args[1], script: script.path)
        } else {
            fixtures = nil
        }
        let isolated = args == ["--isolated-mock"] || fixtures != nil
        guard args.isEmpty || isolated else {
            print(Outcome.invalidInput.rawValue)
            return
        }
        var audit = BrokerAudit(path: "broker-audit.jsonl")
        if isolated {
            guard let directory = ReplayStore.openPrivateDirectory(".") else {
                print(Outcome.unsafeState.rawValue)
                return
            }
            audit.directory = directory
        }
        defer { if isolated { close(audit.directory) } }
        var bytes = Data()
        while bytes.count <= Operation.limit {
            guard let chunk = try FileHandle.standardInput.read(upToCount: Operation.limit + 1 - bytes.count),
                  !chunk.isEmpty else { break }
            bytes.append(chunk)
        }
        guard let operation = Operation(bytes, isolated: isolated) else {
            print(audit.record(tool: "unknown_tool", approval: "not_requested", result: "invalid_input")
                  ? "invalid_input" : "audit_unavailable")
            return
        }
        if isolated {
            switch ReplayStore(directory: audit.directory).claim(operation) {
            case .accepted: break
            case .unavailable:
                _ = audit.record(tool: operation.name, approval: "denied",
                                 result: "audit_unavailable", requestID: operation.requestID)
                print(Outcome.auditUnavailable.rawValue)
                return
            case .replayed:
                let logged = audit.record(tool: operation.name, approval: "denied",
                                          result: "request_replayed", requestID: operation.requestID)
                print(logged ? Outcome.replayed.rawValue : Outcome.auditUnavailable.rawValue)
                return
            }
        }
        var wirePreview: String?
        var execute: () throws -> String = { operation.mockResult() }
        if let fixtures {
            do {
                let preview = try fixtures.run(["preview"], input: operation.bytes)
                wirePreview = String(decoding: preview, as: UTF8.self)
                let digest = SHA256.hash(data: preview).map { String(format: "%02x", $0) }.joined()
                execute = {
                    let result = try fixtures.run(["execute", digest], input: operation.bytes)
                    return String(decoding: result, as: UTF8.self)
                }
            } catch {
                let logged = audit.record(tool: operation.name, approval: "not_requested",
                                          result: Outcome.fixtureUnavailable.rawValue,
                                          requestID: operation.requestID)
                print(logged ? Outcome.fixtureUnavailable.rawValue : Outcome.auditUnavailable.rawValue)
                return
            }
        }
        guard audit.record(tool: operation.name, approval: "pending", result: "awaiting_approval",
                           requestID: operation.requestID) else {
            print("audit_unavailable")
            return
        }
        let app = NSApplication.shared
        let review = Review(operation: operation, audit: audit, wirePreview: wirePreview,
                            execute: execute)
        let delegate = WindowDelegate(review)
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 620, height: 440),
                              styleMask: [.titled, .closable, .resizable],
                              backing: .buffered, defer: false)
        window.title = "Gmail and Calendar Approval"
        window.contentView = NSHostingView(rootView: ReviewView(review: review))
        window.delegate = delegate
        window.center()
        app.setActivationPolicy(.regular)
        window.makeKeyAndOrderFront(nil)
        app.activate()
        DispatchQueue.main.asyncAfter(deadline: .now() + 60) { review.finish() }
        withExtendedLifetime((window, delegate)) { app.run() }
    }
}
