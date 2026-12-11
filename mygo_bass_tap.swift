import Foundation
import CoreAudio
import AudioToolbox

// MARK: - Cascaded 2nd-Order Butterworth Low-Pass Filter (24 dB/oct @ 135 Hz)

final class BiquadLPF {
    private var b0: Double = 0
    private var b1: Double = 0
    private var b2: Double = 0
    private var a1: Double = 0
    private var a2: Double = 0
    private var z1: Double = 0
    private var z2: Double = 0

    init(cutoffHz: Double, sampleRate: Double) {
        configure(cutoffHz: cutoffHz, sampleRate: sampleRate)
    }

    func configure(cutoffHz: Double, sampleRate: Double) {
        let sr = max(8000.0, sampleRate)
        let fc = min(cutoffHz, sr * 0.45)
        let w0 = 2.0 * Double.pi * fc / sr
        let cosW0 = cos(w0)
        let sinW0 = sin(w0)
        let q = 1.0 / sqrt(2.0)
        let alpha = sinW0 / (2.0 * q)
        let a0 = 1.0 + alpha
        b0 = ((1.0 - cosW0) * 0.5) / a0
        b1 = (1.0 - cosW0) / a0
        b2 = ((1.0 - cosW0) * 0.5) / a0
        a1 = (-2.0 * cosW0) / a0
        a2 = (1.0 - alpha) / a0
        z1 = 0
        z2 = 0
    }

    @inline(__always)
    func process(_ x: Double) -> Double {
        let y = b0 * x + z1
        z1 = b1 * x - a1 * y + z2
        z2 = b2 * x - a2 * y
        return y
    }

    func reset() {
        z1 = 0
        z2 = 0
    }
}

final class BassAnalyzer {
    private let lpf1: BiquadLPF
    private let lpf2: BiquadLPF
    private var sampleRate: Double
    private var peakFloor: Double = 0.018
    private var envBass: Double = 0.0
    private var prevFast: Double = 0.0
    private var envPunch: Double = 0.0

    init(sampleRate: Double = 48000.0) {
        self.sampleRate = max(8000.0, sampleRate)
        self.lpf1 = BiquadLPF(cutoffHz: 135.0, sampleRate: self.sampleRate)
        self.lpf2 = BiquadLPF(cutoffHz: 135.0, sampleRate: self.sampleRate)
    }

    func updateSampleRate(_ sr: Double) {
        let clean = max(8000.0, sr)
        if abs(clean - sampleRate) > 1.0 {
            sampleRate = clean
            lpf1.configure(cutoffHz: 135.0, sampleRate: clean)
            lpf2.configure(cutoffHz: 135.0, sampleRate: clean)
        }
    }

    func processMonoSamples(_ ptr: UnsafePointer<Float>, count: Int) -> (bass: Double, punch: Double, rawEnergy: Double) {
        guard count > 0 else { return (envBass, envPunch, 0.0) }
        var sumSq: Double = 0.0
        for i in 0..<count {
            let x = Double(ptr[i])
            if !x.isFinite { continue }
            let y1 = lpf1.process(x)
            let y2 = lpf2.process(y1)
            sumSq += y2 * y2
        }
        let rms = sqrt(sumSq / Double(count))
        let dt = Double(count) / sampleRate

        // Adaptive peak tracker: fast upward, gentle decay so both quiet & loud tracks breathe well.
        if rms > peakFloor {
            peakFloor = peakFloor + (rms - peakFloor) * min(1.0, dt * 6.0)
        } else {
            let decay = exp(-dt / 4.0)
            peakFloor = max(0.012, peakFloor * decay)
        }

        let norm = rms < 0.0012 ? 0.0 : min(1.0, max(0.0, (rms - 0.0008) / max(0.012, peakFloor * 1.05)))

        // Fast attack (~20ms), smooth release (~190ms)
        let attackCoeff = 1.0 - exp(-dt / 0.020)
        let releaseCoeff = 1.0 - exp(-dt / 0.190)
        let coeff = norm > envBass ? attackCoeff : releaseCoeff
        envBass = envBass + (norm - envBass) * coeff

        // Kick-transient punch: positive derivative of bass level
        let delta = max(0.0, norm - prevFast)
        prevFast = norm
        let punchTarget = min(1.0, delta * 3.2)
        let punchDecay = exp(-dt / 0.120)
        envPunch = max(punchTarget, envPunch * punchDecay)

        return (min(1.0, max(0.0, envBass)), min(1.0, max(0.0, envPunch)), rms)
    }
}

func emitJSON(bass: Double, punch: Double, status: String, code: Int32? = nil) {
    let bStr = String(format: "%.3f", bass)
    let pStr = String(format: "%.3f", punch)
    if let code = code {
        print("{\"b\":\(bStr),\"p\":\(pStr),\"s\":\"\(status)\",\"code\":\(code)}")
    } else {
        print("{\"b\":\(bStr),\"p\":\(pStr),\"s\":\"\(status)\"}")
    }
    fflush(stdout)
}

func runSelfTest() -> Int32 {
    let sr = 48000.0
    let block = 1024
    var buf = [Float](repeating: 0, count: block)

    // 1. 80 Hz bass tone
    let lowAnalyzer = BassAnalyzer(sampleRate: sr)
    var lowBass = 0.0
    var sampleIdx = 0
    for _ in 0..<28 {
        for i in 0..<block {
            buf[i] = Float(0.35 * sin(2.0 * Double.pi * 80.0 * Double(sampleIdx) / sr))
            sampleIdx += 1
        }
        let res = buf.withUnsafeBufferPointer { ptr in
            lowAnalyzer.processMonoSamples(ptr.baseAddress!, count: block)
        }
        lowBass = res.bass
    }

    // 2. 2000 Hz high tone (should be rejected by 135 Hz cascaded LPF)
    let highAnalyzer = BassAnalyzer(sampleRate: sr)
    var highBass = 0.0
    sampleIdx = 0
    for _ in 0..<28 {
        for i in 0..<block {
            buf[i] = Float(0.35 * sin(2.0 * Double.pi * 2000.0 * Double(sampleIdx) / sr))
            sampleIdx += 1
        }
        let res = buf.withUnsafeBufferPointer { ptr in
            highAnalyzer.processMonoSamples(ptr.baseAddress!, count: block)
        }
        highBass = res.bass
    }

    guard lowBass > 0.45 && highBass < 0.05 else {
        fputs("SELF_TEST_FAILED lowBass=\(lowBass) highBass=\(highBass)\n", stderr)
        return 1
    }
    print("SELF_TEST_OK lowBass=\(String(format: "%.3f", lowBass)) highBass=\(String(format: "%.4f", highBass))")
    fflush(stdout)
    return 0
}

// MARK: - Live CoreAudio Process Tap

@available(macOS 14.2, *)
final class ProcessTapRunner {
    private var tapID: AudioObjectID = AudioObjectID(kAudioObjectUnknown)
    private var aggDeviceID: AudioObjectID = AudioObjectID(kAudioObjectUnknown)
    private var ioProcID: AudioDeviceIOProcID?
    private let analyzer = BassAnalyzer(sampleRate: 48000.0)
    private let lock = NSLock()
    private var latestBass: Double = 0.0
    private var latestPunch: Double = 0.0
    private var lastNonZeroTime: CFAbsoluteTime = 0
    private var sawAnyFrames = false
    private var stopped = false
    private var monoScratch = [Float]()

    func start() -> Int32 {
        let tapDesc = CATapDescription(stereoGlobalTapButExcludeProcesses: [])
        tapDesc.name = "SynapseMyGoBassTap"
        tapDesc.uuid = UUID()
        tapDesc.isPrivate = true
        tapDesc.muteBehavior = .unmuted

        var createdTapID: AudioObjectID = AudioObjectID(kAudioObjectUnknown)
        let tapStatus = AudioHardwareCreateProcessTap(tapDesc, &createdTapID)
        guard tapStatus == noErr, createdTapID != AudioObjectID(kAudioObjectUnknown) else {
            emitJSON(bass: 0, punch: 0, status: "permission", code: tapStatus)
            return 2
        }
        tapID = createdTapID

        // Query tap UID
        var uidRef: Unmanaged<CFString>?
        var uidSize = UInt32(MemoryLayout<Unmanaged<CFString>?>.size)
        var uidAddr = AudioObjectPropertyAddress(
            mSelector: kAudioTapPropertyUID,
            mScope: kAudioObjectPropertyScopeGlobal,
            mElement: kAudioObjectPropertyElementMain
        )
        let uidStatus = AudioObjectGetPropertyData(tapID, &uidAddr, 0, nil, &uidSize, &uidRef)
        guard uidStatus == noErr, let tapUID = uidRef?.takeRetainedValue() as String? else {
            cleanup()
            emitJSON(bass: 0, punch: 0, status: "error", code: uidStatus)
            return 3
        }

        // Query tap stream format for sample rate
        var asbd = AudioStreamBasicDescription()
        var asbdSize = UInt32(MemoryLayout<AudioStreamBasicDescription>.size)
        var fmtAddr = AudioObjectPropertyAddress(
            mSelector: kAudioTapPropertyFormat,
            mScope: kAudioObjectPropertyScopeGlobal,
            mElement: kAudioObjectPropertyElementMain
        )
        if AudioObjectGetPropertyData(tapID, &fmtAddr, 0, nil, &asbdSize, &asbd) == noErr, asbd.mSampleRate > 0 {
            analyzer.updateSampleRate(asbd.mSampleRate)
        }

        let aggUID = "dev.synapse.mygo.tap.\(UUID().uuidString)"
        let aggDesc: [String: Any] = [
            kAudioAggregateDeviceNameKey: "SynapseMyGoBassAggregate",
            kAudioAggregateDeviceUIDKey: aggUID,
            kAudioAggregateDeviceIsPrivateKey: true,
            kAudioAggregateDeviceTapAutoStartKey: true,
            kAudioAggregateDeviceTapListKey: [
                [
                    kAudioSubTapUIDKey: tapUID,
                    kAudioSubTapDriftCompensationKey: true
                ]
            ]
        ]

        var createdAggID: AudioObjectID = AudioObjectID(kAudioObjectUnknown)
        let aggStatus = AudioHardwareCreateAggregateDevice(aggDesc as CFDictionary, &createdAggID)
        guard aggStatus == noErr, createdAggID != AudioObjectID(kAudioObjectUnknown) else {
            cleanup()
            emitJSON(bass: 0, punch: 0, status: "permission", code: aggStatus)
            return 4
        }
        aggDeviceID = createdAggID

        // Refresh sample rate from aggregate device if available
        var nomSR: Float64 = 0
        var nomSize = UInt32(MemoryLayout<Float64>.size)
        var srAddr = AudioObjectPropertyAddress(
            mSelector: kAudioDevicePropertyNominalSampleRate,
            mScope: kAudioObjectPropertyScopeGlobal,
            mElement: kAudioObjectPropertyElementMain
        )
        if AudioObjectGetPropertyData(aggDeviceID, &srAddr, 0, nil, &nomSize, &nomSR) == noErr, nomSR > 0 {
            analyzer.updateSampleRate(nomSR)
        }

        let ioQueue = DispatchQueue(label: "dev.synapse.mygo.io", qos: .userInteractive)
        var procID: AudioDeviceIOProcID?
        let procStatus = AudioDeviceCreateIOProcIDWithBlock(&procID, aggDeviceID, ioQueue) { [weak self] _, inInputData, _, _, _ in
            self?.handleAudio(inInputData)
        }
        guard procStatus == noErr, let validProcID = procID else {
            cleanup()
            emitJSON(bass: 0, punch: 0, status: "error", code: procStatus)
            return 5
        }
        ioProcID = validProcID

        let startStatus = AudioDeviceStart(aggDeviceID, validProcID)
        guard startStatus == noErr else {
            cleanup()
            emitJSON(bass: 0, punch: 0, status: "permission", code: startStatus)
            return 6
        }

        lastNonZeroTime = CFAbsoluteTimeGetCurrent()
        return 0
    }

    private func handleAudio(_ bufferListPtr: UnsafePointer<AudioBufferList>?) {
        guard let bufferListPtr = bufferListPtr else { return }
        let abl = UnsafeMutableAudioBufferListPointer(UnsafeMutablePointer(mutating: bufferListPtr))
        guard abl.count > 0 else { return }

        // Find first buffer with valid Float32 frames and average across buffers/channels to mono.
        var totalFrames = 0
        for buf in abl {
            let ch = max(1, Int(buf.mNumberChannels))
            let frames = Int(buf.mDataByteSize) / (MemoryLayout<Float>.size * ch)
            if frames > totalFrames { totalFrames = frames }
        }
        guard totalFrames > 0 else { return }
        if monoScratch.count < totalFrames {
            monoScratch = [Float](repeating: 0, count: totalFrames)
        }
        for i in 0..<totalFrames { monoScratch[i] = 0 }

        var totalChannels = 0
        for buf in abl {
            guard let mData = buf.mData else { continue }
            let ch = max(1, Int(buf.mNumberChannels))
            let frames = min(totalFrames, Int(buf.mDataByteSize) / (MemoryLayout<Float>.size * ch))
            let samples = mData.assumingMemoryBound(to: Float.self)
            for f in 0..<frames {
                var acc: Float = 0
                let base = f * ch
                for c in 0..<ch {
                    acc += samples[base + c]
                }
                monoScratch[f] += acc
            }
            totalChannels += ch
        }
        guard totalChannels > 0 else { return }
        let invCh = 1.0 / Float(totalChannels)
        var maxSample: Float = 0
        for i in 0..<totalFrames {
            let v = monoScratch[i] * invCh
            monoScratch[i] = v
            let av = abs(v)
            if av > maxSample { maxSample = av }
        }

        let res = monoScratch.withUnsafeBufferPointer { ptr in
            analyzer.processMonoSamples(ptr.baseAddress!, count: totalFrames)
        }
        let now = CFAbsoluteTimeGetCurrent()
        lock.lock()
        sawAnyFrames = true
        latestBass = res.bass
        latestPunch = res.punch
        if maxSample > 0.00015 {
            lastNonZeroTime = now
        }
        lock.unlock()
    }

    func snapshot() -> (bass: Double, punch: Double, status: String) {
        lock.lock()
        let b = latestBass
        let p = latestPunch
        let age = CFAbsoluteTimeGetCurrent() - lastNonZeroTime
        let seen = sawAnyFrames
        lock.unlock()
        if !seen || age > 2.5 {
            return (b, p, "idle")
        }
        return (b, p, "active")
    }

    func cleanup() {
        lock.lock()
        if stopped {
            lock.unlock()
            return
        }
        stopped = true
        lock.unlock()

        if aggDeviceID != AudioObjectID(kAudioObjectUnknown) {
            if let proc = ioProcID {
                AudioDeviceStop(aggDeviceID, proc)
                AudioDeviceDestroyIOProcID(aggDeviceID, proc)
                ioProcID = nil
            }
            AudioHardwareDestroyAggregateDevice(aggDeviceID)
            aggDeviceID = AudioObjectID(kAudioObjectUnknown)
        }
        if tapID != AudioObjectID(kAudioObjectUnknown) {
            AudioHardwareDestroyProcessTap(tapID)
            tapID = AudioObjectID(kAudioObjectUnknown)
        }
    }
}

// MARK: - Main Entry

if CommandLine.arguments.contains("--self-test") {
    exit(runSelfTest())
}

guard #available(macOS 14.2, *) else {
    emitJSON(bass: 0, punch: 0, status: "unsupported", code: -1)
    exit(1)
}

let runner = ProcessTapRunner()
let startCode = runner.start()
if startCode != 0 {
    exit(startCode)
}

var shouldRun = true
signal(SIGINT, SIG_IGN)
signal(SIGTERM, SIG_IGN)

let sigIntSrc = DispatchSource.makeSignalSource(signal: SIGINT, queue: .main)
sigIntSrc.setEventHandler {
    shouldRun = false
}
sigIntSrc.resume()

let sigTermSrc = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
sigTermSrc.setEventHandler {
    shouldRun = false
}
sigTermSrc.resume()

// Exit cleanly as soon as parent closes stdin pipe
DispatchQueue.global(qos: .utility).async {
    while true {
        let data = FileHandle.standardInput.availableData
        if data.isEmpty {
            DispatchQueue.main.async {
                shouldRun = false
            }
            break
        }
    }
}

let timer = DispatchSource.makeTimerSource(queue: .main)
timer.schedule(deadline: .now(), repeating: .milliseconds(33))
timer.setEventHandler {
    if !shouldRun {
        timer.cancel()
        runner.cleanup()
        exit(0)
    }
    let snap = runner.snapshot()
    emitJSON(bass: snap.bass, punch: snap.punch, status: snap.status)
}
timer.resume()

dispatchMain()
