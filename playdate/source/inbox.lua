-- Holt neue Karten vom Server und hält einen lokalen Cache für die Offline-Ansicht.

Inbox = { cards = {}, since = 0, nextPoll = 0, onNew = nil, onDrop = nil }

local MAX_CARDS <const> = 30

function Inbox.load()
  local s = playdate.datastore.read("inbox") or {}
  Inbox.cards = s.cards or {}
  Inbox.since = s.since or 0
end

local function save()
  playdate.datastore.write({ cards = Inbox.cards, since = Inbox.since }, "inbox")
end

-- Neu koppeln bzw. Server ändern (Spec 037): Karten und Abrufstand gehören zum alten Gerät
function Inbox.reset()
  Inbox.cards, Inbox.since, Inbox.nextPoll = {}, 0, 0
  playdate.datastore.delete("inbox")
end

-- Neue Karte einsortieren wie die Web-UI: gleicher Schlüssel ersetzt (neue Fassung, z. B. nach dem
-- Abhaken), ein Ergebnis ersetzt die Statuskarten seines Jobs. false = schon vorhanden bzw. überholt.
function Inbox.add(card)
  if type(card) ~= "table" or card.id == nil then return false end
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

function Inbox.update()
  if Net.busy then return end
  local now = playdate.getCurrentTimeMilliseconds()
  if now < Inbox.nextPoll then return end
  Inbox.nextPoll = now + Config.pollSeconds * 1000
  Net.request("GET", "/inbox?since=" .. Inbox.since, nil, function(ok, _, body)
    if not ok then return end
    local res = json.decode(body)
    if not res or not res.cards then return end
    local added = 0
    for _, c in ipairs(res.cards) do
      if Inbox.add(c) then added = added + 1 end
    end
    while #Inbox.cards > MAX_CARDS do table.remove(Inbox.cards, 1) end
    Inbox.since = res.next or Inbox.since
    if added > 0 then
      save()
      if Inbox.onNew then Inbox.onNew(added) end
      if added >= 10 then Inbox.nextPoll = 0 end -- es gibt wohl noch mehr
    end
  end)
end
