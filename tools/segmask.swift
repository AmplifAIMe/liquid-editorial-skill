// segmask <in.mp4> <out_mask.mp4> [accurate|balanced] — writes a grayscale person mask video (same size/fps) using Apple Vision.
import AVFoundation
import Vision
import CoreImage
import VideoToolbox
import Metal
import CoreML

let args = CommandLine.arguments
let inURL = URL(fileURLWithPath: args[1]), outURL = URL(fileURLWithPath: args[2])
let quality: VNGeneratePersonSegmentationRequest.QualityLevel = (args.count > 3 && args[3] == "balanced") ? .balanced : .accurate
try? FileManager.default.removeItem(at: outURL)
let asset = AVURLAsset(url: inURL)
let track = asset.tracks(withMediaType: .video)[0]
let size = track.naturalSize
let reader = try! AVAssetReader(asset: asset)
let rout = AVAssetReaderTrackOutput(track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
reader.add(rout)
let writer = try! AVAssetWriter(outputURL: outURL, fileType: .mp4)
let win = AVAssetWriterInput(mediaType: .video, outputSettings: [AVVideoCodecKey: AVVideoCodecType.h264, AVVideoWidthKey: Int(size.width), AVVideoHeightKey: Int(size.height),
  AVVideoCompressionPropertiesKey: [AVVideoAverageBitRateKey: 12_000_000]])
win.expectsMediaDataInRealTime = false
let adaptor = AVAssetWriterInputPixelBufferAdaptor(assetWriterInput: win, sourcePixelBufferAttributes: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
  kCVPixelBufferWidthKey as String: Int(size.width), kCVPixelBufferHeightKey as String: Int(size.height)])
writer.add(win)
reader.startReading(); writer.startWriting(); writer.startSession(atSourceTime: .zero)
let req = VNGeneratePersonSegmentationRequest(); req.qualityLevel = quality; req.outputPixelFormat = kCVPixelFormatType_OneComponent8
if args.count > 4 { if let dev = (try? req.supportedComputeStageDevices)?[.main]?.first(where: { if case .gpu = $0 { return true }; return false }) { try! req.setComputeDevice(dev, for: .main); print("using", dev) } }
let ctx = CIContext()
var n = 0; let t0 = Date()
while let sb = rout.copyNextSampleBuffer() {
  guard let pb = CMSampleBufferGetImageBuffer(sb) else { continue }
  let pts = CMSampleBufferGetPresentationTimeStamp(sb)
  do { try VNImageRequestHandler(cvPixelBuffer: pb, options: [:]).perform([req]) } catch { if n == 0 { print("err", error) }; n += 0 }
  guard let m = req.results?.first?.pixelBuffer else { print("nores"); exit(1) }
  var mask = CIImage(cvPixelBuffer: m)
  mask = mask.transformed(by: CGAffineTransform(scaleX: size.width / mask.extent.width, y: size.height / mask.extent.height))
  let gray = mask.applyingFilter("CIColorMatrix", parameters: ["inputRVector": CIVector(x: 1, y: 0, z: 0, w: 0), "inputGVector": CIVector(x: 1, y: 0, z: 0, w: 0),
    "inputBVector": CIVector(x: 1, y: 0, z: 0, w: 0), "inputAVector": CIVector(x: 0, y: 0, z: 0, w: 1)])
  var out: CVPixelBuffer?
  CVPixelBufferPoolCreatePixelBuffer(nil, adaptor.pixelBufferPool!, &out)
  ctx.render(gray, to: out!)
  while !win.isReadyForMoreMediaData { usleep(1000) }
  adaptor.append(out!, withPresentationTime: pts)
  n += 1
  if n % 300 == 0 { print("frames \(n)  \(String(format: "%.1f", Double(n) / Date().timeIntervalSince(t0))) fps"); fflush(stdout) }
}
win.markAsFinished()
let sem = DispatchSemaphore(value: 0); writer.finishWriting { sem.signal() }; sem.wait()
print("done \(n) frames in \(String(format: "%.1f", Date().timeIntervalSince(t0)))s")
