; Test helper: two windows to switch between, and input sent as if by someone else.
; Reads one command per line on stdin and answers "ok" on stdout.
#Requires AutoHotkey v2.0
#SingleInstance Off
#NoTrayIcon

windows := Map()
for name in ["A", "B"] {
    windows[name] := Gui("+AlwaysOnTop", "Bindloom Test " name)
    windows[name].Add("Text", "w260 h40", "Bindloom automated test window " name ".`nIt closes by itself.")
    windows[name].Show("NoActivate x" (name = "A" ? 40 : 340) " y40")
}
SendMode("Event")
SendLevel(1)          ; so Bindloom's hotkeys treat this as input from outside
SetKeyDelay(20, 20)
pipe := DllCall("GetStdHandle", "int", -10, "ptr")
pending := ""
FileAppend("ok`n", "*")

; ReadFile returns as soon as anything is there; AutoHotkey's ReadLine waits for more.
loop {
    chunk := Buffer(4096), count := 0
    if !DllCall("ReadFile", "ptr", pipe, "ptr", chunk, "uint", chunk.Size, "uint*", &count, "ptr", 0) || !count
        ExitApp()
    pending .= StrGet(chunk, count, "UTF-8")
    while newline := InStr(pending, "`n") {
        parts := StrSplit(Trim(SubStr(pending, 1, newline - 1), "`r"), " ", , 2)
        pending := SubStr(pending, newline + 1)
        switch parts[1] {
            case "activate":
                WinActivate("ahk_id " windows[parts[2]].Hwnd)
                WinWaitActive("ahk_id " windows[parts[2]].Hwnd, , 2)
            case "send":
                Send(parts[2])
        }
        Sleep(30)
        FileAppend("ok`n", "*")
    }
}
