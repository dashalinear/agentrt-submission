// macOS only. Snapshot a native log viewer from the archived CLI transcript, no live terminal access.
// From the repository root: swift demo/capture.swift
import AppKit
import Foundation

let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
let file = "demo_recorded_output.txt"
let source = try String(contentsOfFile: file, encoding: .utf8)
let lines = source.components(separatedBy: "\n")
let starts = lines.indices.filter { lines[$0].hasPrefix("[") && lines[$0].contains("/8] ") }
precondition(starts.count == 8 && lines.contains(where: { $0.hasPrefix("PASS | stage=all") }))
let recordings = [
    ("01-checkpoints", "Job creation, restart and approval", 0, 3),
    ("02-events", "Correlated logs, late approvals and a lost ACK", 3, 6),
    ("03-load", "Scheduling order and admission rejections", 6, 8)
]
let size = NSSize(width: 1600, height: 900)
let frame = NSRect(origin: .zero, size: size)
let window = NSWindow(contentRect: frame, styleMask: [.borderless], backing: .buffered, defer: false)
let canvas = window.contentView!
let font = NSFont.monospacedSystemFont(ofSize: 26, weight: .regular)
let strong = NSFont.monospacedSystemFont(ofSize: 26, weight: .bold)
func color(_ hex: Int) -> NSColor {
    return NSColor(srgbRed: CGFloat((hex >> 16) & 255) / 255,
                   green: CGFloat((hex >> 8) & 255) / 255,
                   blue: CGFloat(hex & 255) / 255, alpha: 1)
}
func row(_ text: String, _ top: Int, _ font: NSFont, _ ink: NSColor) {
    let v = NSTextField(labelWithString: text)
    v.font = font
    v.textColor = ink
    v.sizeToFit()
    precondition(v.frame.width <= size.width - 96, "Line too wide: " + text)
    v.setFrameOrigin(NSPoint(x: 48, y: size.height - CGFloat(top) - v.frame.height))
    canvas.addSubview(v)
}
window.backgroundColor = color(0x102336)
canvas.wantsLayer = true
canvas.layer?.backgroundColor = color(0x102336).cgColor
for (name, title, first, last) in recordings {
    canvas.subviews.forEach { $0.removeFromSuperview() }
    row("AGENTRT    /    RECORDED RUN    /    OFFLINE REPLAY", 38, strong, color(0xF5C677))
    row(title, 82, NSFont.systemFont(ofSize: 44, weight: .bold), color(0xFFFFFF))
    var top = 174
    let end = last == 8 ? lines.count : starts[last]
    for line in lines[starts[first]..<end] {
        if line.isEmpty { top += 20; continue }
        let heading = line.hasPrefix("[") || line.hasPrefix("PASS |")
        row(line, top, heading ? strong : font, heading ? color(0x68E2C0) : color(0xE2E9F1))
        top += 42
    }
    precondition(top < 815, "Content overflow")
    row(file + "   /   " + (lines.first { $0.hasPrefix("Darwin |") } ?? "CLI"), 821,
        NSFont.monospacedSystemFont(ofSize: 22, weight: .regular), color(0xA8BFCE))
    canvas.layoutSubtreeIfNeeded()
    canvas.displayIfNeeded()
    guard let rep = canvas.bitmapImageRepForCachingDisplay(in: frame) else { fatalError("No bitmap") }
    canvas.cacheDisplay(in: frame, to: rep)
    guard let data = rep.representation(using: .png, properties: [:]) else { fatalError("PNG encoding") }
    try data.write(to: URL(fileURLWithPath: "demo/screenshots/" + name + ".png"))
}
