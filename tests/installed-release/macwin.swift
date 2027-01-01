import AppKit
import ApplicationServices
let pid = pid_t(CommandLine.arguments[1])!
let action = CommandLine.arguments[2]
let app = NSRunningApplication(processIdentifier: pid)!
let options:CGWindowListOption = [.optionOnScreenOnly,.excludeDesktopElements]
func rect()->CGRect? {
 let list = CGWindowListCopyWindowInfo(options, kCGNullWindowID) as? [[String:Any]] ?? []
 for w in list where (w[kCGWindowOwnerPID as String] as? Int32) == pid && (w[kCGWindowLayer as String] as? Int) == 0 {
    if let bounds = w[kCGWindowBounds as String] as? NSDictionary,
       let r = CGRect(dictionaryRepresentation:bounds as CFDictionary),r.width>300,r.height>240 {return r}
 }
 return nil
}
if action=="cover" {
 let application = NSApplication.shared
 application.setActivationPolicy(.accessory)
 guard let r = rect() else { exit(3) }
 let area = NSRect(x:r.minX-4,y:NSScreen.screens[0].frame.height-r.maxY-4,width:r.width+8,height:r.height+8)
 let panel = NSPanel(contentRect:area,styleMask:[.borderless,.nonactivatingPanel],backing:.buffered,defer:false)
 panel.isOpaque = true
 panel.backgroundColor = .windowBackgroundColor
 panel.level = .floating
 panel.ignoresMouseEvents = true
 let text = NSTextField(labelWithString:"FrameViz 0.7.1 · 后台截图验收")
 text.frame = NSRect(x:32,y:area.height/2,width:400,height:32)
 panel.contentView?.addSubview(text)
 panel.orderFrontRegardless()
 DispatchQueue.main.asyncAfter(deadline:.now()+0.25){
    print("covered",panel.isVisible); fflush(stdout)
 }
 DispatchQueue.main.asyncAfter(deadline:.now()+30){application.terminate(nil)}
 application.run()
} else if action=="min" || action=="restore" {
 guard AXIsProcessTrusted() else { print("no AX permission"); exit(2) }
 let ax = AXUIElementCreateApplication(pid)
 var data: CFTypeRef?
 let result = AXUIElementCopyAttributeValue(ax,kAXWindowsAttribute as CFString,&data)
 guard result == .success, let windows = data as? [AXUIElement] else { exit(3) }
 for w in windows {
   var s:CFTypeRef?
   AXUIElementCopyAttributeValue(w,kAXTitleAttribute as CFString,&s)
   if (s as? String)?.contains("FrameViz 070 package check")==true {
     let b:CFBoolean = action=="min" ? kCFBooleanTrue : kCFBooleanFalse
     guard AXUIElementSetAttributeValue(w,kAXMinimizedAttribute as CFString,b)==AXError.success else {exit(4)}
     Thread.sleep(forTimeInterval:0.65)
     var v:CFTypeRef?
     AXUIElementCopyAttributeValue(w,kAXMinimizedAttribute as CFString,&v)
     guard (v as? Bool)==(action=="min") else { exit(5) }
     print(action,"verified")
     exit(0)
   }
 }
 exit(6)
} else if action=="hide" { print(app.hide()) }
else if action=="unhide" { print(app.unhide()) }
else { print("onscreen",rect() != nil) }
