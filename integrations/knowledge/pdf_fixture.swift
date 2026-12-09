import Foundation
import CoreGraphics
import CoreText
let url = URL(fileURLWithPath: CommandLine.arguments[1])
var box = CGRect(x: 0, y: 0, width: 612, height: 792)
guard let context = CGContext(url as CFURL, mediaBox: &box, nil) else { fatalError("PDF context") }
let lines = ["שלום עולם לימוד תורה", "Local document extraction test"]
let font = CTFontCreateWithName("Arial" as CFString, 28, nil)
context.beginPDFPage(nil)
for (i, text) in lines.enumerated() {
    let attrs = [kCTFontAttributeName: font] as CFDictionary
    let line = CTLineCreateWithAttributedString(CFAttributedStringCreate(nil, text as CFString, attrs))
    let width = CTLineGetTypographicBounds(line, nil, nil, nil)
    context.textPosition = CGPoint(x: i == 0 ? 550 - width : 60, y: 680 - CGFloat(i)*90)
    CTLineDraw(line, context)
}
context.endPDFPage()
context.closePDF()
