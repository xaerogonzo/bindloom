; Bindloom runtime library. Hand written; the generated main.ahk only makes calls into it.
;
; Protocol (newline-delimited JSON, version 1)
;   stdin  app -> script: {"v":1,"cmd":"arm|stop|release_all|ping|state"}
;   stdout script -> app: {"v":1,"type":...}   nothing else is written to stdout
;
; Command line: main.ahk [parent_pid]
;   With a parent PID the script starts disarmed and exits when the parent goes away.
;   Without one (run by hand) it is armed immediately.

class BL {
    static armed := false
    static current := ""          ; id of the active profile
    static globalId := ""
    static profiles := []         ; {id, win} strongest first
    static bindings := []
    static owners := Map()        ; output -> {ids: Map, name, mode, delay, trigger}
    static parent := 0            ; process handle of the app
    static stdin := 0
    static pending := ""
    static lastCommand := 0
    static heartbeatMs := 10000
    static warned := Map()

    ; ---- registration, called by main.ahk ---------------------------------

    static Emergency(hotkeys) {
        HotIf((*) => BL.armed)
        for name in hotkeys
            Hotkey(name, (*) => BL.EmergencyRelease())
        HotIf()
    }

    static Profile(id, win) => this.profiles.Push({id: id, win: win})

    static Global(id) => this.globalId := id

    static Binding(b) {
        live := Map()
        for id in b.live
            live[id] := true
        b.live := live
        b.on := false             ; toggle state
        b.pressed := false        ; trigger is physically down
        b.timer := () => BL.PulseEnd(b)
        this.bindings.Push(b)

        HotIf((*) => BL.armed && b.live.Has(BL.current))
        Hotkey(b.hotkey, (*) => BL.Down(b))
        if !b.wheelTrigger {
            HotIf((*) => BL.armed && b.pressed)
            Hotkey(b.hotkey " up", (*) => BL.Up(b))
        }
        HotIf()
    }

    static Start() {
        InstallKeybdHook()
        InstallMouseHook()
        for b in this.bindings
            if !b.wheelOutput
                this.WatchOutput(b.output)

        OnExit((*) => BL.ReleaseAll())
        OnError((err, *) => BL.Fail(err))

        if A_Args.Length {
            this.parent := DllCall("OpenProcess", "uint", 0x100000, "int", 0, "uint", Integer(A_Args[1]), "ptr")
            if !this.parent
                ExitApp(3)
            this.stdin := DllCall("GetStdHandle", "int", -10, "ptr")
            this.lastCommand := A_TickCount
            SetTimer(() => BL.Poll(), 15)
        } else {
            this.armed := true
        }

        ; EVENT_SYSTEM_FOREGROUND, delivered out of context through the message loop.
        callback := CallbackCreate((*) => SetTimer(() => BL.Sync(), -1), , 7)
        DllCall("SetWinEventHook", "uint", 3, "uint", 3, "ptr", 0, "ptr", callback
            , "uint", 0, "uint", 0, "uint", 0, "ptr")
        SetTimer(() => BL.Sync(), 100)   ; backup, and catches title changes
        this.Sync()
        Persistent()
        this.Emit('"type":"ready","ahk":' this.Quote(A_AhkVersion))
    }

    ; If the user physically releases a key Bindloom is also holding, Windows lets
    ; go of it entirely. Press it again.
    static WatchOutput(key) {
        static seen := Map()
        if seen.Has(key)
            return
        seen[key] := true
        HotIf((*) => BL.owners.Has(key))
        Hotkey("~*" key " up", (*) => SetTimer(() => BL.Reassert(key), -1))
        HotIf()
    }

    static Reassert(key) {
        Critical
        if this.owners.Has(key) {
            entry := this.owners[key]
            this.SendKey(key, "down", entry.mode, entry.delay)
        }
    }

    ; ---- profile context ---------------------------------------------------

    static Sync() {
        Critical
        context := this.globalId
        for p in this.profiles {
            hwnd := 0
            try hwnd := WinActive(p.win)
            if hwnd {
                context := p.id
                this.CheckElevation(hwnd)
                break
            }
        }
        if context == this.current
            return
        this.current := context
        for b in this.bindings {
            if b.live.Has(context)
                continue
            b.pressed := false
            if b.policy != "continue" || b.kind != "toggle"
                this.Reset(b)
        }
        this.Emit('"type":"profile","id":' this.Quote(context))
    }

    static CheckElevation(hwnd) {
        if A_IsAdmin
            return
        pid := 0
        try pid := WinGetPID(hwnd)
        if !pid || this.warned.Has(pid)
            return
        this.warned[pid] := true
        process := DllCall("OpenProcess", "uint", 0x1000, "int", 0, "uint", pid, "ptr")
        if !process
            return
        token := 0, elevated := 0, size := 0
        if DllCall("advapi32\OpenProcessToken", "ptr", process, "uint", 8, "ptr*", &token) {
            DllCall("advapi32\GetTokenInformation", "ptr", token, "int", 20
                , "uint*", &elevated, "uint", 4, "uint*", &size)
            DllCall("CloseHandle", "ptr", token)
        } else {
            elevated := 1
        }
        DllCall("CloseHandle", "ptr", process)
        if elevated
            this.Emit('"type":"warning","code":"elevated_window"')
    }

    ; ---- actions -------------------------------------------------------------

    static Down(b) {
        Critical
        this.Sync()
        if !b.live.Has(this.current)
            return
        repeat := b.pressed
        if !b.wheelTrigger
            b.pressed := true
        if repeat {
            if b.kind == "remap" && this.owners.Has(b.output)
                this.SendKey(b.output, "down", b.mode, b.delay)
            return
        }
        switch b.kind {
            case "toggle":
                b.on := !b.on
                if b.on
                    this.Press(b)
                else
                    this.Release(b)
                this.EmitToggle(b)
            case "hold", "remap":
                this.Press(b)
            case "pulse":
                if b.wheelOutput {
                    this.SendRaw("{Blind}{" b.output "}", b.mode, b.delay)
                } else {
                    this.Press(b)
                    SetTimer(b.timer, -b.press)
                }
        }
    }

    static Up(b) {
        Critical
        b.pressed := false
        if b.kind == "hold" || b.kind == "remap"
            this.Release(b)
    }

    static PulseEnd(b) {
        Critical
        this.Release(b)
    }

    static Reset(b) {
        SetTimer(b.timer, 0)
        wasOn := b.on
        b.on := false
        this.Release(b)
        if wasOn
            this.EmitToggle(b)
    }

    ; ---- the ledger: a key is up only when no binding still wants it -------------

    static Press(b) {
        if !this.owners.Has(b.output) {
            this.owners[b.output] := {ids: Map(), name: b.outputName, mode: b.mode
                , delay: b.delay, trigger: b.trigger}
            ; Report before pressing, so a crash in between errs toward releasing.
            this.EmitOutput(b.outputName, "true")
            this.SendKey(b.output, "down", b.mode, b.delay)
        }
        this.owners[b.output].ids[b.id] := true
    }

    static Release(b) {
        if !this.owners.Has(b.output)
            return
        entry := this.owners[b.output]
        if !entry.ids.Has(b.id)
            return
        entry.ids.Delete(b.id)
        if !entry.ids.Count
            this.Drop(b.output)
    }

    static Drop(key) {
        entry := this.owners.Delete(key)
        ; Leave the key down if the user is physically holding it themselves.
        if key == entry.trigger || !GetKeyState(key, "P")
            this.SendKey(key, "up", entry.mode, entry.delay)
        this.EmitOutput(entry.name, "false")
    }

    static ReleaseAll() {
        Critical
        for b in this.bindings {
            b.pressed := false
            this.Reset(b)
        }
        held := []
        for key in this.owners
            held.Push(key)
        for key in held
            this.Drop(key)
    }

    static EmergencyRelease() {
        Critical
        this.ReleaseAll()
        this.Emit('"type":"emergency"')
    }

    static SendKey(key, state, mode, delay) => this.SendRaw("{Blind}{" key " " state "}", mode, delay)

    static SendRaw(keys, mode, delay) {
        if mode == "event" {
            SetKeyDelay(delay ? delay : -1, -1)
            SetMouseDelay(delay ? delay : -1)
            SendEvent(keys)
        } else {
            SendInput(keys)
        }
    }

    ; ---- protocol ---------------------------------------------------------------

    static Poll() {
        if DllCall("WaitForSingleObject", "ptr", this.parent, "uint", 0) == 0
            || A_TickCount - this.lastCommand > this.heartbeatMs
            this.Shutdown()
        ; PeekNamedPipe never blocks; a failure means the app closed its end.
        available := 0
        if !DllCall("PeekNamedPipe", "ptr", this.stdin, "ptr", 0, "uint", 0, "ptr", 0
            , "uint*", &available, "ptr", 0)
            this.Shutdown()
        if !available
            return
        data := Buffer(available), count := 0
        if !DllCall("ReadFile", "ptr", this.stdin, "ptr", data, "uint", available, "uint*", &count, "ptr", 0)
            this.Shutdown()
        this.pending .= StrGet(data, count, "UTF-8")
        while newline := InStr(this.pending, "`n") {
            line := SubStr(this.pending, 1, newline - 1)
            this.pending := SubStr(this.pending, newline + 1)
            if RegExMatch(line, '"cmd"\s*:\s*"(\w+)"', &match)
                this.Command(match[1])
        }
    }

    static Command(cmd) {
        Critical
        this.lastCommand := A_TickCount
        switch cmd {
            case "arm":
                this.armed := true
                this.Emit('"type":"armed"')
            case "stop":
                this.Shutdown()
            case "release_all":
                this.EmergencyRelease()
            case "state":
                held := ""
                for key, entry in this.owners
                    held .= (held ? "," : "") this.Quote(entry.name)
                this.Emit('"type":"state","armed":' (this.armed ? "true" : "false")
                    . ',"profile":' this.Quote(this.current) ',"held":[' held ']')
            case "ping":
                this.Emit('"type":"pong"')
        }
    }

    static Shutdown() {
        this.armed := false
        this.ReleaseAll()
        this.Emit('"type":"stopping"')
        ExitApp(0)
    }

    static Fail(err) {
        this.ReleaseAll()
        this.Emit('"type":"error","message":' this.Quote(err.Message))
        return 1                   ; no dialog; only the failing thread ends
    }

    static EmitOutput(name, down) =>
        this.Emit('"type":"output","key":' this.Quote(name) ',"down":' down)

    static EmitToggle(b) =>
        this.Emit('"type":"toggle","binding":' this.Quote(b.id) ',"active":' (b.on ? "true" : "false"))

    static Emit(body) {
        try FileAppend('{"v":1,' body "}`n", "*", "UTF-8-RAW")
    }

    static Quote(text) {
        text := StrReplace(text, "\", "\\")
        text := StrReplace(text, '"', '\"')
        text := StrReplace(text, "`r", "\r")
        text := StrReplace(text, "`n", "\n")
        text := StrReplace(text, "`t", "\t")
        return '"' text '"'
    }
}
