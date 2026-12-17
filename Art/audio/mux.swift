// Replace a video's audio with an audio file: video stream copied as is, audio as given (use AAC .m4a).
// usage: swift mux.swift <video.mp4> <audio.m4a> <out.mp4>
import AVFoundation

let args = CommandLine.arguments
let video = AVURLAsset(url: URL(fileURLWithPath: args[1]))
let audio = AVURLAsset(url: URL(fileURLWithPath: args[2]))
let out = URL(fileURLWithPath: args[3])
try? FileManager.default.removeItem(at: out)

let comp = AVMutableComposition()
let sem = DispatchSemaphore(value: 0)
Task {
    do {
        let vTrack = try await video.loadTracks(withMediaType: .video)[0]
        let aTrack = try await audio.loadTracks(withMediaType: .audio)[0]
        let vDur = try await video.load(.duration)
        let aDur = try await audio.load(.duration)
        let cv = comp.addMutableTrack(withMediaType: .video, preferredTrackID: kCMPersistentTrackID_Invalid)!
        try cv.insertTimeRange(CMTimeRange(start: .zero, duration: vDur), of: vTrack, at: .zero)
        cv.preferredTransform = try await vTrack.load(.preferredTransform)
        let ca = comp.addMutableTrack(withMediaType: .audio, preferredTrackID: kCMPersistentTrackID_Invalid)!
        try ca.insertTimeRange(CMTimeRange(start: .zero, duration: CMTimeMinimum(vDur, aDur)), of: aTrack, at: .zero)
        let exp = AVAssetExportSession(asset: comp, presetName: AVAssetExportPresetPassthrough)!
        exp.outputURL = out
        exp.outputFileType = .mp4
        await exp.export()
        print(exp.status == .completed ? "ok \(vDur.seconds)s" : "failed: \(String(describing: exp.error))")
    } catch { print("error: \(error)") }
    sem.signal()
}
sem.wait()
