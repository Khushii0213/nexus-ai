import Foundation
import FoundationModels

struct Turn: Decodable {
    let role: String
    let content: String
}

@main
struct LocalChat {
    static func main() async throws {
        let model = SystemLanguageModel.default
        guard case .available = model.availability else {
            print("Unavailable: \(model.availability)")
            Foundation.exit(2)
        }
        if CommandLine.arguments.contains("--check") { print("Available"); return }
        let data = FileHandle.standardInput.readDataToEndOfFile()
        let turns = try JSONDecoder().decode([Turn].self, from: data)
        let instruction = turns.filter { $0.role == "system" }.map(\.content).joined(separator: "\n")
        let conversation = turns.filter { $0.role != "system" }.map { "\($0.role): \($0.content)" }.joined(separator: "\n\n")
        let session = LanguageModelSession(model: model, instructions: instruction)
        var previous = ""
        for try await snapshot in session.streamResponse(to: conversation) {
            let current = snapshot.content
            guard current.hasPrefix(previous) else { continue }
            let delta = String(current.dropFirst(previous.count))
            if !delta.isEmpty {
                var frame = try JSONEncoder().encode(delta)
                frame.append(10)
                try FileHandle.standardOutput.write(contentsOf: frame)
            }
            previous = current
        }
    }
}
