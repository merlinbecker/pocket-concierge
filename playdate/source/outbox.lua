-- Store-and-forward: Aufnahmen und Interaktionen werden gespeichert und
-- bei Verbindung schrittweise hochgeladen. Überlebt App-Neustarts (datastore).
-- Ohne Netz bleibt alles im Puffer; jeder erfolglose Versuch verlängert die Pause (2 s bis 60 s).
-- Gesendet wird im Hintergrund, höchstens eine Anfrage gleichzeitig, nie während der Aufnahme.
-- Doppelte Uploads erkennt der Server an der Aufnahme-ID (GET /rec/{id}, done idempotent).
-- Spec 047: Chunks zu 32 KB (Server nimmt bis 64 KB); die Größe steht je Eintrag in size, damit
-- Einträge aus älteren Versionen (ohne size) mit 8 KB weiter richtig hochladen. Dauer, Zahl der
-- Chunks und Größe gehen als Diagnose client im done mit (wie beim R1, server/main.py client_diag).

Outbox = { items = {}, retryAt = 0, backoff = 2, info = "" }

local CHUNK <const> = 32 * 1024
local LEGACY_CHUNK <const> = 8 * 1024
Outbox.CHUNK = CHUNK

local upload = {}   -- Aufnahme-ID → {started, fails} (nur im Speicher, für die Diagnose)

local function chunkSize(item) return item.size or LEGACY_CHUNK end

local function save() playdate.datastore.write(Outbox.items, "outbox") end

function Outbox.load()
  Outbox.items = playdate.datastore.read("outbox") or {}
end

function Outbox.addRecording(id, bytes, rate)
  local chunks = math.max(1, math.ceil(bytes / CHUNK))
  table.insert(Outbox.items, { kind = "rec", id = id, chunks = chunks, rate = rate, next = nil, bytes = bytes, size = CHUNK })
  save()
end

function Outbox.addChoice(cardId, value)
  local id = string.format("i%x%04x", playdate.getSecondsSinceEpoch(), math.random(0, 0xffff))
  table.insert(Outbox.items, { kind = "choice", id = id, card = cardId, value = value })
  save()
end

-- Abhaken bzw. wieder öffnen eines Checklistenpunkts (Spec 006/012): action = "check"|"uncheck"
function Outbox.addCheck(cardId, itemId, action)
  local id = string.format("i%x%04x", playdate.getSecondsSinceEpoch(), math.random(0, 0xffff))
  table.insert(Outbox.items, { kind = "choice", id = id, card = cardId, action = action, item = itemId })
  save()
end

-- Interaktion aus einem Fokusziel des Rasters (Spec 042): a geht unverändert an POST /interaction,
-- ergänzt um eine neue id und die Fassung der Karte (Vertrag § 2, Regel 3)
function Outbox.addInteraction(cardId, a)
  local id = string.format("i%x%04x", playdate.getSecondsSinceEpoch(), math.random(0, 0xffff))
  local copy = {}
  for k, v in pairs(a or {}) do copy[k] = v end
  table.insert(Outbox.items, { kind = "choice", id = id, card = cardId, a = copy })
  save()
end

function Outbox.pending() return #Outbox.items end

-- Wartet eine Aufnahme im Puffer? (Spec 047: dann fragt die Inbox seltener)
function Outbox.hasRecording()
  for _, it in ipairs(Outbox.items) do
    if it.kind == "rec" then return true end
  end
  return false
end

-- Wartende Aufnahmen im Puffer (ohne die gerade laufende)
function Outbox.waiting()
  local n = 0
  for i, it in ipairs(Outbox.items) do
    if it.kind == "rec" and not (i == 1 and Outbox.sending) then n = n + 1 end
  end
  return n
end

-- Fortschritt der laufenden Aufnahme: gesendete und gesamte Bytes, sonst nil
function Outbox.progress()
  local it = Outbox.items[1]
  if not Outbox.sending or not it or it.kind ~= "rec" then return nil end
  local size = chunkSize(it)
  local total = it.bytes or it.chunks * size
  return math.min(total, (it.next or 0) * size), total
end

local function fail()
  local it = Outbox.items[1]
  if it and upload[it.id] then upload[it.id].fails = upload[it.id].fails + 1 end
  Outbox.sending = false
  Outbox.retryAt = playdate.getCurrentTimeMilliseconds() + Outbox.backoff * 1000
  Outbox.backoff = math.min(Outbox.backoff * 2, 60)
  Outbox.info = "offline, neuer Versuch …"
end

local function success()
  Outbox.backoff = 2
  Outbox.info = ""
end

local function readChunk(id, n, size)
  local f = playdate.file.open("rec/" .. id .. ".raw", playdate.file.kFileRead)
  if not f then return nil end
  f:seek(n * size)
  local d = f:read(size)
  f:close()
  return d
end

-- Diagnose für done: Dauer seit dem ersten Schritt in diesem Lauf, Chunks, KB, Chunkgröße, Fehlversuche
local function diag(item)
  local u = upload[item.id]
  local d = { chunks = item.chunks, kb = math.ceil((item.bytes or 0) / 1024), chunk_kb = chunkSize(item) // 1024 }
  if u then
    d.up_ms = playdate.getCurrentTimeMilliseconds() - u.started
    d.fails = u.fails
  end
  return d
end

local function stepRecording(item)
  if not upload[item.id] then upload[item.id] = { started = playdate.getCurrentTimeMilliseconds(), fails = 0 } end
  if item.next == nil then
    -- Server fragen, welche Chunks er schon hat (Wiederaufnahme)
    Net.request("GET", "/rec/" .. item.id, nil, function(ok, _, body)
      if not ok then return fail() end
      success()
      local res = json.decode(body) or {}
      if res.status and res.status ~= "uploading" then
        item.next = item.chunks -- schon fertig verarbeitet
      else
        local have = {}
        for _, n in ipairs(res.have or {}) do have[n] = true end
        item.next = 0
        while have[item.next] do item.next = item.next + 1 end
      end
      save()
    end)
  elseif item.next < item.chunks then
    local n = item.next
    Outbox.sending = true
    Net.request("PUT", "/rec/" .. item.id .. "/chunk/" .. n, readChunk(item.id, n, chunkSize(item)), function(ok)
      if not ok then return fail() end
      success()
      item.next = n + 1
      save()
    end)
  else
    local meta = json.encode({ rate = item.rate, chunks = item.chunks, signed = Config.signed, client = diag(item) })
    Net.request("POST", "/rec/" .. item.id .. "/done", meta, function(ok, status)
      if not ok and status ~= 409 then return fail() end
      success()
      if status == 409 then item.next = nil else -- Server fehlt etwas: neu abgleichen
        playdate.file.delete("rec/" .. item.id .. ".raw")
        upload[item.id] = nil
        table.remove(Outbox.items, 1)
        Outbox.sending = false
        Outbox.info = "gesendet"
      end
      save()
    end)
  end
end

local function stepChoice(item)
  local body
  if item.a then
    local msg = {}
    for k, v in pairs(item.a) do msg[k] = v end
    msg.id, msg.card = item.id, item.card
    body = json.encode(msg)
  elseif item.action then
    body = json.encode({ id = item.id, card = item.card, action = item.action, item = item.item })
  else
    body = json.encode({ id = item.id, card = item.card, value = item.value })
  end
  Net.request("POST", "/interaction", body, function(ok, status)
    -- Spec 044: 410 = Karte gibt es nicht mehr: verwerfen, nicht wiederholen. Andere 4xx (außer 408/429)
    -- ändern sich durch Wiederholen nicht und blockierten sonst den ganzen Puffer.
    local final = status and status >= 400 and status < 500 and status ~= 408 and status ~= 429
    if not ok and not final then return fail() end
    success()
    table.remove(Outbox.items, 1)
    if status == 410 then
      Outbox.info = "Karte nicht mehr aktuell"
      if Inbox and Inbox.forget then Inbox.forget(item.card) end
    elseif not ok then
      Outbox.info = "nicht gesendet (" .. tostring(status) .. ")"
    end
    save()
  end)
end

-- Wird jeden Frame aufgerufen; startet höchstens eine Anfrage.
function Outbox.update()
  if Net.busy or #Outbox.items == 0 then return end
  if playdate.getCurrentTimeMilliseconds() < Outbox.retryAt then return end
  local item = Outbox.items[1]
  if item.kind == "rec" then stepRecording(item) else stepChoice(item) end
end
