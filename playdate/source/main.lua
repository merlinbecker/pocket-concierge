-- Pocket Concierge: Playdate-Client (Karten, Diktat)
-- Spec 042 (Tile-Raster, view.lua): Tageskarte als Basis, andere Karten als Fenster darüber.
-- A = Fokusziel aktivieren (abhaken, wieder offen, wählen), ▲ ▼ und Kurbel = Fokus (läuft um),
-- hohe Fenster scrollen. B kurz = Fenster schließen. B halten (0,4 s) = Aufnahme starten; sie läuft
-- nach dem Loslassen weiter, B noch einmal beendet sie und stellt sie in den Puffer (Spec 047).
-- Danach zeigt dasselbe Fenster das Senden, bis der Server bestätigt oder es scheitert; B schließt es
-- jederzeit, gesendet wird trotzdem.
-- Rückfall für alte Server ohne tiles-1 (bis Paket G): renderer.lua mit Overlay „Aktionen“,
-- ◀ ▶ = Karten blättern (Spec 012, Kurbel mit Rastung Spec 028 A).
-- Ohne Schlüssel zuerst die Kopplung am Gerät (Spec 037): Adresse eingeben, Code auf /karten/ bestätigen.
-- Systemmenü: „Neu koppeln“, „Server ändern“, „Netztest“ (Spec 048; das SDK erlaubt höchstens drei
-- eigene Einträge, deshalb schaltet A im Ergebnis des Netztests den Upload über TCP um).

import "CoreLibs/graphics"
import "CoreLibs/timer"
import "CoreLibs/keyboard"
-- Kern (Spec 053): source/kern ist ein Link auf ../kern/lua; kernsetup.lua konfiguriert ihn für diese App
import "kern/kern"
import "kernsetup"
import "kern/settings"   -- statt import "config": pdc bricht bei fehlenden Imports ab (Spec 037)
import "kern/net"
import "kern/nettcp"     -- Spec 048: Upload über die TCP-API mit echtem Fortschritt
import "kern/netztest"   -- Spec 048: Netztest aus dem Systemmenü
import "kern/pairing"
import "kern/opus"       -- Spec 049: Opus über den C-Teil, Absturzmarke, C-Netztest
import "kern/recorder"
import "kern/outbox"
import "inbox"
import "tiles"
import "view"
import "renderer"   -- Rückfall für alte Server (Paket G entfernt ihn)

local HOLD_MS <const> = 400   -- B so lange halten startet die Aufnahme (Spec 047)
local CRANK_STEP <const> = 40   -- Grad je Rastschritt (9 Schritte je Umdrehung)
local SCROLL_STEP <const> = 20

local index = 0           -- aktuell angezeigte Karte (0 = keine)
local state = { scroll = 0, focus = 1, actions = nil, pending = {} }
local layout = { focusables = {}, focusY = {}, actions = {}, contentHeight = 0 }
local pendingByCard = {}  -- Karten-ID → {Eintrags-ID → "check"|"uncheck"} (vorgemerkt, Spec 006)
local bDownAt = nil       -- B gedrückt seit (ms); nil = nicht gedrückt bzw. schon verbraucht
local bStarted = false    -- dieser Druck hat die Aufnahme gestartet
local upWin = false       -- Fenster „Aufnahme“/„Senden“ offen (Spec 047)
local closeAt = nil       -- Fenster schließt dann von selbst (nach „bestätigt“ bzw. „wird später gesendet“)
local DONE_MS <const>, LATER_MS <const> = 2000, 3000   -- so lange stehen „bestätigt“ bzw. „wird später gesendet“
local crankAcc = 0

local function current() return Inbox.cards[index] end

-- Tile-Modus: Tilemap geladen und der Server liefert tiles-1 (oder hat noch nicht geantwortet)
local function tileMode() return Tiles.ready and Inbox.format ~= "alt" end

local function show(i)
  index = math.max(1, math.min(i, #Inbox.cards))
  local c = current()
  state = { scroll = 0, focus = 1, actions = nil, pending = c and pendingByCard[c.id] or {} }
  crankAcc = 0
end

Inbox.onNew = function()
  if tileMode() then
    View.dirty = true
    playdate.sound.synth.new(playdate.sound.kWaveSine):playNote(880, 0.3, 0.08)
    return
  end
  local old, focus = current(), state.focus
  show(#Inbox.cards) -- neueste Karte anzeigen
  local c = current()
  if old and c and old.key and c.key == old.key then state.focus = focus end -- neue Fassung: Fokus bleibt
  playdate.sound.synth.new(playdate.sound.kWaveSine):playNote(880, 0.3, 0.08)
end

Inbox.onDrop = function(card) pendingByCard[card.id] = nil end

-- Spec 044: Karten, die der Server nicht mehr hat, sind weg (Bestand bzw. 410)
Inbox.onGone = function()
  View.dirty = true
  if not tileMode() then show(index) end
end

Inbox.onFormat = function()
  pendingByCard, index = {}, 0
  state = { scroll = 0, focus = 1, actions = nil, pending = {} }
  View.dirty = true
end

local function scrollBy(dy)
  local max = math.max(0, (layout.contentHeight or 0) - Renderer.CONTENT + 6)
  state.scroll = math.max(0, math.min(max, state.scroll + dy))
end

-- Fokussierten Eintrag in den sichtbaren Bereich holen
local function keepVisible()
  local y = layout.focusY[state.focus]
  if not y then return end
  if y < state.scroll then
    state.scroll = math.max(0, y - 4)
  elseif y + 22 > state.scroll + Renderer.CONTENT then
    state.scroll = y + 22 - Renderer.CONTENT + 4
  end
end

-- Ein Schritt nach oben (-1) oder unten (+1): im Overlay die Auswahl, sonst der Fokus, ohne Einträge scrollen
local function step(d)
  if state.actions then
    local n = #layout.actions
    state.actions.focus = math.max(1, math.min(n, state.actions.focus + d))
    return
  end
  local n = #layout.focusables
  if n == 0 then scrollBy(d * SCROLL_STEP); return end
  local f = state.focus + d
  if f < 1 or f > n then scrollBy(d * SCROLL_STEP) end -- am Rand: Rest der Karte zeigen
  state.focus = math.max(1, math.min(n, f))
  keepVisible()
end

local function confirm()
  local c = current()
  local a = state.actions and layout.actions[state.actions.focus]
  state.actions = nil
  if not c or not a then return end
  if a.type == "choice" then
    Outbox.addChoice(c.id, a.choice.value)
  else
    local marks = pendingByCard[c.id] or {}
    pendingByCard[c.id] = marks
    marks[a.item.id] = a.action       -- sofort „vorgemerkt“ (Spec 006, FR-016)
    state.pending = marks
    Outbox.addCheck(c.id, a.item.id, a.action)
  end
end

-- A tippen: Aktionen öffnen bzw. im offenen Overlay bestätigen (Spec 012)
local function activate()
  if state.actions then confirm(); return end
  if current() and #layout.actions > 0 then state.actions = { focus = 1 } end
end

-- A wählt nur noch (Spec 047): beim Loslassen aktivieren, während der Aufnahme nichts
function playdate.AButtonUp()
  if Pairing.active then Pairing.onA(); return end
  if Netztest.active then Netztest.onA(); View.dirty = true; return end
  if Recorder.recording then return end
  if tileMode() then View.activate() else activate() end
end

-- B: während der Aufnahme beendet ein Druck sie (Aufnahme geht in den Puffer). Sonst entscheidet die
-- Dauer: gehalten ab HOLD_MS startet buttonHold() in playdate.update die Aufnahme, kurz schließt
-- beim Loslassen das oberste Fenster.
function playdate.BButtonDown()
  if Pairing.active then return end
  if Netztest.active then         -- Netztest schließen bzw. abbrechen
    Netztest.close()
    View.dirty = true
    bDownAt, bStarted = nil, false
    return
  end
  if Recorder.recording then
    Recorder.stop()            -- Fenster bleibt und zeigt das Senden
    bDownAt, bStarted = nil, false
    return
  end
  if upWin then                -- Fenster „Senden“ schließen, der Upload läuft weiter
    upWin = false
    View.dirty = true
    bDownAt, bStarted = nil, false
    return
  end
  bDownAt, bStarted = playdate.getCurrentTimeMilliseconds(), false
end

function playdate.BButtonUp()
  if Pairing.active or not bDownAt then return end
  local started = bStarted
  bDownAt, bStarted = nil, false
  if started then return end   -- Aufnahme läuft weiter (eingerastet)
  if tileMode() then View.close() else state.actions = nil end
end

-- Aus playdate.update: recordToSample darf hier nach der Mikrofon-Erlaubnis fragen (nicht im Tasten-Callback)
local function buttonHold()
  if not bDownAt or bStarted or Pairing.active or Netztest.active then return end
  if playdate.getCurrentTimeMilliseconds() - bDownAt >= HOLD_MS then
    bStarted = true
    Recorder.start()
    upWin, closeAt = Recorder.recording, nil
    View.dirty = true
  end
end

-- Inhalt des Fensters (View.recRaster): Aufnahme mit Pegel, danach die Phasen des Sendens.
-- Einen echten Fortschritt zeigt der Balken nur, wenn http:getProgress während des Sendens die Größe
-- des Körpers als Gesamt meldet (laut SDK-Doku zählt es nur die Antwort; auf Hardware prüfen).
-- Sonst läuft ein Block durch den Balken: Zeichen „es tut sich was“, kein Prozentwert.
local HINT_SEND <const> = "B: schließen, sendet weiter"
local function recState()
  local t = playdate.getCurrentTimeMilliseconds()
  if Recorder.recording then
    return { title = "Aufnahme", info = string.format("%d / %d s", math.floor(Recorder.seconds()), Recorder.maxSeconds()),
             fill = Recorder.level(), text = "B: beenden und senden" }
  end
  if not upWin then return nil end
  if closeAt and t >= closeAt then upWin = false; View.dirty = true; return nil end
  if Recorder.processing then
    return { title = "Senden", text = "verarbeite Aufnahme …", run = t // 150, hint = HINT_SEND }
  end
  local st = Outbox.status(Recorder.lastId)
  if not st then upWin = false; View.dirty = true; return nil end
  local kb = math.ceil((st.bytes or 0) / 1024)
  local w = { title = "Senden", info = string.format("%d KB", kb), hint = HINT_SEND, fill = 0 }
  local age = t - st.at
  if st.state == "done" or st.state == "later" then closeAt = closeAt or (st.at + (st.state == "done" and DONE_MS or LATER_MS)) end
  if st.state == "queued" then
    w.text = "wartet auf Senden …"
  elseif st.state == "connect" then
    w.text, w.run, w.fill = "verbinde …", t // 150, nil
  elseif st.state == "send" then
    local read, total, status = Net.progress()
    local p, sent, all = nil, nil, nil
    if st.tcp then p, sent, all = NetTcp.progress() end
    if p then   -- Spec 048: TCP-API, echter Fortschritt aus getSentBytesPending
      w.fill = p
      w.text = string.format("TCP %d%% · %d/%d KB", math.floor(p * 100), math.ceil(sent / 1024), math.ceil(all / 1024))
    elseif st.tcp then
      w.fill, w.run = nil, t // 150
      w.text = "TCP: verbinde …"
    elseif total and st.body and total == st.body and read and read > 0 and (status == nil or status == 0) then
      w.fill = read / total
      w.text = string.format("sende %d/%d KB", math.ceil(read / 1024), kb)
    else
      w.fill, w.run = nil, t // 150
      w.text = string.format("sende %d KB … %d s", kb, age // 1000)
    end
  elseif st.state == "confirm" then
    w.text, w.fill = "warte auf Bestätigung …", 1
  elseif st.state == "done" then
    w.text, w.fill = Recorder.lastCodec == "pcm" and "ohne Opus gesendet" or "bestätigt", 1   -- Spec 049
  else   -- later
    w.text = "wird später gesendet"
  end
  return w
end
local function legacy() return not Pairing.active and not tileMode() end
function playdate.leftButtonDown() if legacy() and not state.actions then show(index - 1) end end
function playdate.rightButtonDown() if legacy() and not state.actions then show(index + 1) end end
local function move(d)
  if Pairing.active then return end
  if tileMode() then View.step(d) else step(d) end
end
function playdate.upButtonDown() move(-1) end
function playdate.downButtonDown() move(1) end

-- Kurbel: je CRANK_STEP Grad ein Schritt wie ▲ ▼; ohne Einträge und ohne Overlay stufenlos scrollen
local function crank()
  local change = playdate.getCrankChange()
  if change == 0 or Recorder.recording or Pairing.active then return end
  if not tileMode() and not state.actions and #layout.focusables == 0 then
    scrollBy(change)
    return
  end
  if (crankAcc > 0 and change < 0) or (crankAcc < 0 and change > 0) then crankAcc = 0 end -- Richtungswechsel
  crankAcc = crankAcc + change
  while crankAcc >= CRANK_STEP do crankAcc = crankAcc - CRANK_STEP; move(1) end
  while crankAcc <= -CRANK_STEP do crankAcc = crankAcc + CRANK_STEP; move(-1) end
end

local function footer()
  if Recorder.recording then return string.format("● Aufnahme %.1f s", Recorder.seconds()) end
  if Recorder.processing then return "verarbeite Aufnahme …" end
  -- Puffer (Wunsch des Nutzers 01.12.): „sende 12/48 KB · 2 warten“ bzw. „offline, … · 2 warten“
  local wait = Outbox.waiting()
  local waitText = wait > 0 and string.format("%d warten", wait) or nil
  local sent, total = Outbox.progress()
  if sent then
    local s = sent == 0 and string.format("sende %d KB", math.ceil(total / 1024))
      or string.format("sende %d/%d KB", math.ceil(sent / 1024), math.ceil(total / 1024))
    return waitText and (s .. " · " .. waitText) or s
  end
  if Outbox.pending() > 0 then
    local parts = {}
    if Outbox.info ~= "" then parts[#parts + 1] = Outbox.info end
    parts[#parts + 1] = waitText or string.format("%d ausstehend", Outbox.pending())
    return table.concat(parts, " · ")
  end
  if Net.unauthorized then return "Schlüssel ungültig: Menü > Neu koppeln" end
  if not Net.enabled then return "kein Netz" end
  return "bereit"
end

-- Systemmenü (Spec 037): Kartenspeicher und Schlüssel löschen, bei „Server ändern“ auch die Adresse.
-- Der Puffer (outbox) bleibt und geht an den neu gekoppelten Server.
local function repair(changeServer)
  if Recorder.recording then Recorder.stop() end
  Net.drop()   -- Spec 047: gemerkte Verbindung gehört zum alten Server bzw. Schlüssel
  if changeServer then Settings.forgetServer() else Settings.forgetKey() end
  Inbox.reset()
  pendingByCard, index = {}, 0
  state = { scroll = 0, focus = 1, actions = nil, pending = {} }
  Net.unauthorized = false
  View.dirty = true
  Pairing.begin(changeServer)
end

Pairing.onDone = function()
  Inbox.nextPoll = 0   -- gleich die Karten des neuen Geräts holen
  View.dirty = true
end

-- nach Systemmenü bzw. Pause neu zeichnen
function playdate.gameWillResume() View.dirty = true end

-- Beenden mitten in der Aufnahme (Spec 049): Opus-Datei abschließen, in den Puffer, Marke weg
function playdate.gameWillTerminate() if Recorder.recording then Recorder.stop() end end

local function init()
  math.randomseed(playdate.getSecondsSinceEpoch())
  Settings.load()
  Outbox.load()
  Opus.load()          -- Spec 049: Absturzmarke auswerten (vor recover: offene Opus-Datei gehört zur Marke)
  Recorder.recover()   -- Spec 047: nach einem Absturz liegengebliebene Aufnahmen wieder in den Puffer
  Inbox.load()
  if not Tiles.load() then print("Tiles: " .. tostring(Tiles.error)) end
  Inbox.wantTiles = Tiles.ready
  if #Inbox.cards > 0 and not tileMode() then show(#Inbox.cards) end
  local menu = playdate.getSystemMenu()
  menu:addMenuItem("Neu koppeln", function() repair(false) end)
  menu:addMenuItem("Server ändern", function() repair(true) end)
  menu:addMenuItem("Netztest", function()
    if not Recorder.recording and Netztest.start() then View.dirty = true end
  end)
  Net.init()
  if not Settings.paired() then Pairing.begin(false) end
end

function playdate.update()
  playdate.timer.updateTimers()
  Net.update()
  NetTcp.update()
  buttonHold()
  Recorder.update()
  if Pairing.active then
    Pairing.update()
    Pairing.draw()
    return
  end
  Netztest.update()
  -- Spec 048: Vorwärmen. Während der Aufnahme und dem Herunterrechnen Verbindung aufbauen und warm halten,
  -- damit nach dem Ende sofort gesendet wird (Bewertung in specs/048-playdate-netz/spec.md)
  if (Recorder.recording or Recorder.processing) and not Netztest.running and Settings.paired() then Net.keepWarm() end
  if not Recorder.recording and not Netztest.running then
    Inbox.update()    -- zuerst: wenn fällig, bekommt der Abruf die Leitung (Spec 047, sonst gewinnt der Upload)
    Outbox.update()
    Opus.update()     -- Spec 049: Absturz- und Netztest-Berichte an /rec/diag
  end
  crank()
  local rec = Netztest.active and Netztest.window() or recState()
  if tileMode() then
    View.update(footer(), rec)
    return
  end
  layout = Renderer.draw(current(), state, { index = index, total = #Inbox.cards, info = footer() })
  if rec and Tiles.ready then View.drawRecording(rec) end
  if state.actions and #layout.actions == 0 then state.actions = nil end
  if #layout.focusables > 0 and state.focus > #layout.focusables then state.focus = #layout.focusables end
end

init()
