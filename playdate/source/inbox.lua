-- Holt neue Karten vom Server und hält einen lokalen Cache für die Offline-Ansicht.
-- Spec 042: Mit geladener Tilemap fragt die App mit „X-PDC-Format: tiles-1“ und bekommt Hüllen
-- {id, key, job, ansicht, r}. Antwortet der Server ohne diesen Kopf (alter Server), bleibt sie beim
-- alten Karten-JSON und zeichnet mit renderer.lua (Rückfall bis Paket G).
-- Wechselt das Format, wird der Stapel verworfen und von vorn geholt.

-- Spec 044: Die Antwort trägt „bestand“ (gültige Fassungen dieses Geräts); alles andere fliegt raus.

Inbox = { cards = {}, since = 0, nextPoll = 0, format = nil, wantTiles = false,
  onNew = nil, onDrop = nil, onFormat = nil, onGone = nil }

local MAX_CARDS <const> = 30
local STORE_VERSION <const> = 2   -- 1: Karten ohne Format (bis 0.4); 2: mit format, Hüllen möglich
local TILES <const> = "tiles-1"

function Inbox.load()
  local s = playdate.datastore.read("inbox") or {}
  if s.v ~= STORE_VERSION then s = {} end   -- alter Stapel: verwerfen, neu holen
  Inbox.cards = s.cards or {}
  Inbox.since = s.since or 0
  Inbox.format = s.format
end

function Inbox.save()
  playdate.datastore.write({ v = STORE_VERSION, format = Inbox.format, cards = Inbox.cards, since = Inbox.since }, "inbox")
end

-- Neu koppeln bzw. Server ändern (Spec 037): Karten und Abrufstand gehören zum alten Gerät
function Inbox.reset()
  Inbox.cards, Inbox.since, Inbox.nextPoll, Inbox.format = {}, 0, 0, nil
  playdate.datastore.delete("inbox")
end

function Inbox.tiles() return Inbox.format == TILES end

-- Eine Karte bzw. Hülle aus dem Stapel nehmen (Fenster geschlossen, Spec 033)
function Inbox.remove(card)
  for i = #Inbox.cards, 1, -1 do
    if Inbox.cards[i] == card then table.remove(Inbox.cards, i) end
  end
  Inbox.save()
end

-- Spec 044: Karten verwerfen, die der Server nicht mehr hat. keep(c) = true behält die Karte.
-- Rückgabe: Zahl der verworfenen Karten; onGone meldet der App, dass sich die Ansicht ändert.
local function dropUnless(keep)
  local n = 0
  for i = #Inbox.cards, 1, -1 do
    local c = Inbox.cards[i]
    if not keep(c) then
      table.remove(Inbox.cards, i)
      n = n + 1
      if Inbox.onDrop then Inbox.onDrop(c) end
    end
  end
  if n > 0 then
    Inbox.save()
    if Inbox.onGone then Inbox.onGone(n) end
  end
  return n
end

-- Bestand aus GET /inbox: nur diese Fassungen (IDs) bleiben. Ohne Feld (alter Server) bleibt alles.
function Inbox.applyBestand(ids)
  if type(ids) ~= "table" then return 0 end
  local set = {}
  for _, id in ipairs(ids) do set[id] = true end
  return dropUnless(function(c) return set[c.id] == true end)
end

-- Antwort 410 auf eine Interaktion: diese Fassung gibt es nicht mehr
function Inbox.forget(id)
  return dropUnless(function(c) return c.id ~= id end)
end

-- Hülle (tiles-1) einsortieren: gleicher Schlüssel ersetzt (neue Fassung), gleicher Job ersetzt
-- (Status → Antwort), eine neue Basis ersetzt die alte. false = schon vorhanden oder unbrauchbar.
local function addEnvelope(env)
  if type(env.r) ~= "table" or type(env.r.t) ~= "table" or not env.r.w or not env.r.h then return false end
  for _, c in ipairs(Inbox.cards) do
    if c.id == env.id then return false end
  end
  local basis = env.ansicht == "basis"
  for i = #Inbox.cards, 1, -1 do
    local c = Inbox.cards[i]
    if (env.key and c.key == env.key) or (env.job and c.job == env.job) or (basis and c.ansicht == "basis") then
      table.remove(Inbox.cards, i)
      if Inbox.onDrop then Inbox.onDrop(c) end
    end
  end
  table.insert(Inbox.cards, env)
  return true
end

-- Neue Karte einsortieren wie die Web-UI: gleicher Schlüssel ersetzt (neue Fassung, z. B. nach dem
-- Abhaken), ein Ergebnis ersetzt die Statuskarten seines Jobs. false = schon vorhanden bzw. überholt.
function Inbox.add(card)
  if type(card) ~= "table" or card.id == nil then return false end
  if Inbox.tiles() then return addEnvelope(card) end
  for _, c in ipairs(Inbox.cards) do
    if c.id == card.id then return false end
    if card.kind == "status" and card.job and c.job == card.job and c.kind ~= "status" then return false end
  end
  for i = #Inbox.cards, 1, -1 do
    local c = Inbox.cards[i]
    if (card.key and c.key == card.key) or (card.kind ~= "status" and card.job and c.job == card.job and c.kind == "status") then
      table.remove(Inbox.cards, i)
      if Inbox.onDrop then Inbox.onDrop(c) end
    end
  end
  table.insert(Inbox.cards, card)
  return true
end

-- Antwort von GET /inbox verarbeiten (auch für Tests ohne Netz)
function Inbox.receive(body, headers)
  local fmt = Net.header(headers, "X-PDC-Format") == TILES and TILES or "alt"
  if Inbox.format ~= fmt then
    local first = Inbox.format == nil and Inbox.since == 0 and #Inbox.cards == 0
    Inbox.format = fmt
    if Inbox.onFormat then Inbox.onFormat(fmt) end
    if not first then
      -- Server umgestellt: alten Stapel verwerfen und von vorn holen
      Inbox.cards, Inbox.since, Inbox.nextPoll = {}, 0, 0
      Inbox.save()
      return 0
    end
  end
  local ok, res = pcall(json.decode, body or "")
  if not ok or type(res) ~= "table" or type(res.cards) ~= "table" then return 0 end
  local added = 0
  for _, c in ipairs(res.cards) do
    if Inbox.add(c) then added = added + 1 end
  end
  while #Inbox.cards > MAX_CARDS do table.remove(Inbox.cards, 1) end
  Inbox.since = res.next or Inbox.since
  Inbox.applyBestand(res.bestand)
  if added > 0 then
    Inbox.save()
    if Inbox.onNew then Inbox.onNew(added) end
    if added >= 10 then Inbox.nextPoll = 0 end -- es gibt wohl noch mehr
  end
  return added
end

-- Spec 047: Wartet eine Aufnahme auf den Upload, fragt die Inbox höchstens alle BUSY_POLL_MS
-- (statt alle pollSeconds), damit die Chunks die Leitung bekommen und trotzdem Karten ankommen.
-- Spec 048: 25 s statt 30 s, damit das WLAN (aus nach 30 s Leerlauf) auch in langen Pausen warm bleibt.
-- Ein erzwungener Abruf (nextPoll = 0, z. B. nach der Kopplung) geht immer.
local BUSY_POLL_MS <const> = 25000
Inbox.lastPoll = nil

function Inbox.update()
  if Net.busy then return end
  local now = playdate.getCurrentTimeMilliseconds()
  if now < Inbox.nextPoll then return end
  -- Spec 048: Will eine Aufnahme gerade senden, bekommt sie den Platz (außer bei erzwungenem Abruf);
  -- in der Pause nach einem Fehler fragt die Inbox höchstens alle BUSY_POLL_MS.
  if Inbox.nextPoll ~= 0 and Outbox and Outbox.uploading and Outbox.uploading() then return end
  if Inbox.nextPoll ~= 0 and Inbox.lastPoll and now - Inbox.lastPoll < BUSY_POLL_MS
      and Outbox and Outbox.hasRecording and Outbox.hasRecording() then
    return
  end
  Inbox.lastPoll = now
  Inbox.nextPoll = now + Config.pollSeconds * 1000
  local extra = Inbox.wantTiles and { ["X-PDC-Format"] = TILES } or nil
  Net.request("GET", "/inbox?since=" .. Inbox.since, nil, function(ok, _, body, headers)
    if ok then Inbox.receive(body, headers) end
  end, extra)
end
