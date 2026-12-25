import CoreML
import Vision

var onlyProcessor = false

/// Analiza una foto con el acelerador que elija macOS. Si falla (en una máquina virtual, por ejemplo), la repite en el procesador.
func analyze(_ path: String, _ requests: [VNRequest]) throws {
    let photo = URL(fileURLWithPath: path)
    if !onlyProcessor, (try? VNImageRequestHandler(url: photo).perform(requests)) != nil { return }
    for request in requests {
        for (stage, devices) in try request.supportedComputeStageDevices {
            let processor = devices.first { if case .cpu = $0 { return true } else { return false } }
            if let processor { request.setComputeDevice(processor, for: stage) }
        }
    }
    try VNImageRequestHandler(url: photo).perform(requests)
    onlyProcessor = true
}
