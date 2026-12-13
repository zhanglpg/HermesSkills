#!/bin/bash
# Report the active display link and every timing macOS is willing to offer.
# Run before/after moving the cable between ports: the max refresh at 5120x2880
# is the number that matters. Compares the OS budget against the panel spec.
set -euo pipefail
SRC="$(mktemp /tmp/displink.XXXXXX.swift)"
trap 'rm -f "$SRC"' EXIT
cat > "$SRC" <<'SWIFT'
import CoreGraphics
import Foundation

let d = CGMainDisplayID()
func hz(_ m: CGDisplayMode) -> String { String(format: "%.0f", m.refreshRate) }

if let cur = CGDisplayCopyDisplayMode(d) {
    print("CURRENT   \(cur.width)x\(cur.height) points  ->  \(cur.pixelWidth)x\(cur.pixelHeight) pixels  @ \(hz(cur)) Hz")
    print("HIDPI     \(cur.pixelWidth == cur.width * 2 ? "yes (2x)" : "no (1:1 or scaled)")")
}
print("")
print("5K timings offered:")
var best = 0.0
if let modes = CGDisplayCopyAllDisplayModes(d, nil) as? [CGDisplayMode] {
    var seen = Set<String>()
    for m in modes where m.pixelWidth >= 5120 && m.pixelHeight >= 2880 {
        let k = "\(m.width)x\(m.height)@\(hz(m))"
        guard seen.insert(k).inserted else { continue }
        let kind = m.pixelWidth == m.width * 2 ? "HiDPI" : "1:1"
        print(String(format: "  %5dx%-5d -> %5dx%-5d  %3@ Hz  %@",
                     m.width, m.height, m.pixelWidth, m.pixelHeight, hz(m) as NSString, kind))
        best = max(best, m.refreshRate)
    }
}
print("")
print(String(format: "MAX 5K REFRESH: %.0f Hz", best))
SWIFT
swift "$SRC"
