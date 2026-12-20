import AVFoundation
import RoomPlan
import SwiftUI
import simd

// Share only the measured floor and openings. Camera images, device pose,
// captured furniture and the RoomPlan archive stay out of the file.
struct RoomScan: Encodable {
    struct Opening: Encodable {
        let type: String
        let center: [Int]
        let width, height, sill: Int
    }
    let format = "plan2tour-room-v1"
    let outline: [[Int]]
    let ceiling: Int
    let openings: [Opening]

    init(_ room: CapturedRoom) throws {
        guard room.floors.count == 1, let floor = room.floors.first,
              floor.polygonCorners.count >= 3, !room.walls.isEmpty else {
            throw ScanError("Scan one room, including all floor corners, then finish again.")
        }
        guard room.walls.allSatisfy({ $0.curve == nil }) else {
            throw ScanError("Curved walls are not supported. Scan a room with straight walls.")
        }
        let points = floor.polygonCorners.map { floor.transform * SIMD4<Float>($0, 1) }
        let origin = points[0]
        func mm(_ value: Float) -> Int { Int((value * 1000).rounded()) }
        func plan(_ p: SIMD4<Float>) -> [Int] { [mm(p.x-origin.x), mm(p.z-origin.z)] }
        outline = points.map(plan)
        let heights = room.walls.map { mm($0.dimensions.y) }.sorted()
        ceiling = heights[heights.count / 2]
        func openingsFor(_ surfaces: [CapturedRoom.Surface], _ type: String) -> [Opening] {
            surfaces.map { surface in
                let p = surface.transform.columns.3
                return Opening(type: type, center: plan(p), width: mm(surface.dimensions.x),
                               height: mm(surface.dimensions.y),
                               sill: max(0, mm(p.y - origin.y - surface.dimensions.y/2)))
            }
        }
        openings = openingsFor(room.doors, "door") + openingsFor(room.windows, "window")
            + openingsFor(room.openings, "opening")
    }
}

struct ScanError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

@main
struct ScanApp: App {
    var body: some Scene {
        WindowGroup {
            if RoomCaptureSession.isSupported {
                Scanner().ignoresSafeArea()
            } else {
                ContentUnavailableView("LiDAR required", systemImage: "viewfinder",
                    description: Text("Use Import → Scan a room in the Plan2Tour editor for photo measurement."))
            }
        }
    }
}

struct Scanner: UIViewControllerRepresentable {
    func makeUIViewController(context: Context) -> ScanController { ScanController() }
    func updateUIViewController(_ vc: ScanController, context: Context) {}
}

final class ScanController: UIViewController, RoomCaptureViewDelegate {
    private var capture: RoomCaptureView?
    private let controls = UIStackView()
    private let status = UILabel()
    private let action = UIButton(configuration: .filled())
    private let again = UIButton(configuration: .bordered())
    private var file: URL?
    private var scanning = false

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = .systemBackground
        status.numberOfLines = 0
        status.text = "Scan one room. Move slowly and include corners, doors and windows."
        action.setTitle("Start scan", for: .normal)
        action.addTarget(self, action: #selector(advance), for: .touchUpInside)
        again.setTitle("Scan again", for: .normal)
        again.addTarget(self, action: #selector(scanAgain), for: .touchUpInside)
        again.isHidden = true
        let bar = UIStackView(arrangedSubviews: [again, action])
        bar.spacing = 12
        controls.addArrangedSubview(status)
        controls.addArrangedSubview(bar)
        controls.axis = .vertical
        controls.spacing = 12
        controls.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(controls)
        let guide = view.safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            controls.bottomAnchor.constraint(equalTo: guide.bottomAnchor, constant: -16),
            controls.leadingAnchor.constraint(equalTo: guide.leadingAnchor, constant: 16),
            controls.trailingAnchor.constraint(equalTo: guide.trailingAnchor, constant: -16)
        ])
    }

    @objc private func advance() {
        if let file {
            let share = UIActivityViewController(activityItems: [file], applicationActivities: nil)
            share.popoverPresentationController?.sourceView = action
            share.popoverPresentationController?.sourceRect = action.bounds
            present(share, animated: true)
        } else if let capture, scanning {
            scanning = false
            action.isEnabled = false
            status.text = "Processing room…"
            capture.captureSession.stop()
        } else {
            action.isEnabled = false
            Task {
                guard await AVCaptureDevice.requestAccess(for: .video) else {
                    reset("Allow camera access in Settings to scan this room.")
                    return
                }
                let surface = RoomCaptureView(frame: .zero)
                capture = surface
                surface.delegate = self
                surface.translatesAutoresizingMaskIntoConstraints = false
                view.insertSubview(surface, at: 0)
                NSLayoutConstraint.activate([
                    surface.topAnchor.constraint(equalTo: view.topAnchor),
                    surface.leadingAnchor.constraint(equalTo: view.leadingAnchor),
                    surface.trailingAnchor.constraint(equalTo: view.trailingAnchor),
                    surface.bottomAnchor.constraint(equalTo: controls.topAnchor, constant: -12)
                ])
                scanning = true
                surface.captureSession.run(configuration: .init())
                action.setTitle("Finish scan", for: .normal)
                action.isEnabled = true
                status.text = "Follow the scan prompts. Finish when the whole room is visible in the model."
            }
        }
    }

    @objc private func scanAgain() { reset("Ready to scan a new room.") }

    private func reset(_ message: String) {
        capture?.delegate = nil
        capture?.removeFromSuperview()
        capture = nil
        if let file { try? FileManager.default.removeItem(at: file) }
        file = nil
        scanning = false
        status.text = message
        action.setTitle("Start scan", for: .normal)
        action.isEnabled = true
        again.isHidden = true
    }

    nonisolated func captureView(shouldPresent roomDataForProcessing: CapturedRoomData, error: Error?) -> Bool {
        if let error {
            Task { @MainActor in self.reset(error.localizedDescription) }
            return false
        }
        return true
    }

    nonisolated func captureView(didPresent processedResult: CapturedRoom, error: Error?) {
        Task { @MainActor in
            do {
                if let error { throw error }
                let scan = try RoomScan(processedResult)
                let url = FileManager.default.temporaryDirectory.appendingPathComponent("Room-\(UUID()).json")
                try JSONEncoder().encode(scan).write(to: url, options: .atomic)
                file = url
                status.text = "\(scan.outline.count) corners · \(scan.openings.count) openings. Save the JSON to Files, then use Import → Scan a room in Plan2Tour."
                action.setTitle("Share scan", for: .normal)
                action.isEnabled = true
                again.isHidden = false
            } catch { reset(error.localizedDescription) }
        }
    }
}
