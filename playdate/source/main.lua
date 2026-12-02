-- Pocket Concierge: Playdate-Client (Karten, Diktat)
-- Spec 042 (Tile-Raster, view.lua): Tageskarte als Basis, andere Karten als Fenster darüber.
-- A halten = sprechen, A tippen = Fokusziel aktivieren (abhaken, wieder offen, wählen),
-- B = Fenster schließen bzw. Diktat beenden, ▲ ▼ und Kurbel = Fokus (läuft um), hohe Fenster scrollen.
-- Rückfall für alte Server ohne tiles-1 (bis Paket G): renderer.lua mit Overlay „Aktionen“,
-- ◀ ▶ = Karten blättern (Spec 012, Kurbel mit Rastung Spec 028 A).
-- Ohne Schlüssel zuerst die Kopplung am Gerät (Spec 037): Adresse eingeben, Code auf /karten/ bestätigen.
-- Systemmenü: „Neu koppeln“, „Server ändern“.

import "CoreLibs/graphics"
import "CoreLibs/timer"
import "CoreLibs/keyboard"
import "settings"   -- statt import "config": pdc bricht bei fehlenden Imports ab (Spec 037)
import "net"
import "pairing"
import "recorder"
import "outbox"
import "inbox"
import "tiles"
import "view"
import "renderer"   -- Rückfall für alte Server (Paket G entfernt ihn)

local HOLD_MS <const> = 250
local CRANK_STEP <const> = 40   -- Grad je Rastschritt (9 Schritte je Umdrehung)
local SCROLL_STEP <const> = 20

local index = 0           -- aktuell angezeigte Karte (0 = keine)
local state = { scroll = 0, focus = 1, actions = nil, pending = {} }
local layout = { focusables = {}, focusY = {}, actions = {}, contentHeight = 0 }
local pendingByCard = {}  -- Karten-ID → {Eintrags-ID → "check"|"uncheck"} (vorgemerkt, Spec 006)
local holdTimer = nil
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

local aInOverlay = false   -- A wurde bei offenem Overlay gedrückt: Loslassen bestätigt, keine Aufnahme

function playdate.AButtonDown()
  if Pairing.active then return end
  aInOverlay = not tileMode() and state.actions ~= nil
  if aInOverlay then return end
  holdTimer = playdate.timer.performAfterDelay(HOLD_MS, function()
    holdTimer = nil
    Recorder.start()
  end)
end

function playdate.AButtonUp()
  if Pairing.active then Pairing.onA(); return end
  if aInOverlay then
    aInOverlay = false
    activate()
  elseif holdTimer then -- kurzer Tipp
    holdTimer:remove()
    holdTimer = nil
    if tileMode() then View.activate() else activate() end
  else
    Recorder.stop()
  end
end

-- B beendet ein laufendes Diktat immer (Vorgabe des Nutzers 01.12.); die Aufnahme geht in den Puffer
function playdate.BButtonDown()
  if holdTimer then holdTimer:remove(); holdTimer = nil end
  if Recorder.recording then Recorder.stop(); return end
  if Pairing.active then return end
  if tileMode() then View.close() else state.actions = nil end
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
    local s = string.format("sende %d/%d KB", math.ceil(sent / 1024), math.ceil(total / 1024))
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

local function init()
  math.randomseed(playdate.getSecondsSinceEpoch())
  Settings.load()
  Outbox.load()
  Inbox.load()
  if not Tiles.load() then print("Tiles: " .. tostring(Tiles.error)) end
  Inbox.wantTiles = Tiles.ready
  if #Inbox.cards > 0 and not tileMode() then show(#Inbox.cards) end
  local menu = playdate.getSystemMenu()
  menu:addMenuItem("Neu koppeln", function() repair(false) end)
  menu:addMenuItem("Server ändern", function() repair(true) end)
  Net.init()
  if not Settings.paired() then Pairing.begin(false) end
end

function playdate.update()
  playdate.timer.updateTimers()
  Recorder.update()
  if Pairing.active then
    Pairing.update()
    Pairing.draw()
    return
  end
  if not Recorder.recording then
    Outbox.update()
    Inbox.update()
  end
  crank()
  if tileMode() then
    View.update(footer())
    return
  end
  layout = Renderer.draw(current(), state, { index = index, total = #Inbox.cards, info = footer() })
  if state.actions and #layout.actions == 0 then state.actions = nil end
  if #layout.focusables > 0 and state.focus > #layout.focusables then state.focus = #layout.focusables end
end

init()
