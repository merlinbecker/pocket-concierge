-- Generischer Renderer für die Karten-DSL (docs/karten-dsl.md), Kartenprofil playdate-400x240.
-- choices erscheinen nicht im Inhalt, sondern als Overlay „Aktionen“ (Spec 012); Punkte einer
-- checklist sind Fokusziele (Spec 028 A). Layout-Karten (`layout: "day"`, Spec 013) zeigt der
-- Playdate über ihre Rückfall-elements (Kopfzeile Datum/Phase, Termine, To-dos als checklist).
local gfx <const> = playdate.graphics

Renderer = {}

local W <const>, H <const> = 400, 240
local HEADER <const>, FOOTER <const>, PAD <const> = 24, 20, 8
local ROW <const> = 22                     -- Zeilenhöhe eines Checklistenpunkts
local GLYPHS <const> = { "i", "v", "x", "o", "f", "g", "@", "?" }
local KIND_TILE <const> = { status = 4, result = 2, question = 8, error = 3 }
local HINT <const>, HINT_OPEN <const> = "A Aktionen", "Kreuz/Kurbel wählen · A ok · B zurück"
local OV_X <const>, OV_W <const>, OV_ROW <const>, OV_TOP <const>, OV_GAP <const> = 24, 352, 22, 24, 6

Renderer.CONTENT = H - HEADER - FOOTER

local function icon(tile, x, y)
  gfx.drawRoundRect(x, y, 16, 16, 3)
  gfx.drawTextAligned(GLYPHS[tile] or "·", x + 8, y + 1, kTextAlignment.center)
end

-- Kästchen: offen, erledigt (gefüllt) oder vorgemerkt (Haken im offenen Kasten)
local function checkbox(state, x, y)
  gfx.drawRect(x, y, 14, 14)
  if state == "done" then
    gfx.fillRect(x + 3, y + 3, 8, 8)
  elseif state == "pending" then
    gfx.drawLine(x + 3, y + 7, x + 6, y + 10)
    gfx.drawLine(x + 6, y + 10, x + 11, y + 3)
  end
end

-- Aktionen einer Karte (wie render.js actionsFor): zuerst Abhaken bzw. Wieder offen für den
-- fokussierten Checklistenpunkt, dann die choices in ihrer Reihenfolge.
function Renderer.actionsFor(card, focused, pending)
  local out = {}
  if not card then return out end
  if focused then
    local p = (pending or {})[focused.id]
    local done
    if p then done = (p == "check") else done = (focused.done == true) end
    out[#out + 1] = { type = "item", item = focused, action = done and "uncheck" or "check",
      label = (done and "Wieder offen: " or "Abhaken: ") .. tostring(focused.s or "") }
  end
  for _, ch in ipairs(card.choices or {}) do
    if type(ch) == "table" then
      out[#out + 1] = { type = "choice", choice = ch, label = tostring(ch.label or ch.value or "") }
    end
  end
  return out
end

-- Jede Funktion zeichnet ein Element ab y und gibt die neue Höhe zurück; ctx sammelt Fokusziele.
local draw = {}

function draw.text(e, y)
  local _, h = gfx.drawTextInRect(tostring(e.s or ""), PAD, y, W - 2 * PAD, 200)
  return y + math.max(h, 18) + 2
end

function draw.list(e, y)
  for i, item in ipairs(e.items or {}) do
    if i > 6 then break end
    gfx.fillCircleAtPoint(PAD + 3, y + 9, 2)
    gfx.drawTextInRect(tostring(item), PAD + 12, y, W - 2 * PAD - 12, 20, 0, "...")
    y = y + 20
  end
  return y
end

function draw.icon(e, y)
  icon(e.tile, PAD, y)
  return y + 20
end

function draw.bar(e, y)
  local v = math.max(0, math.min(1, tonumber(e.value) or 0))
  if e.label then gfx.drawText(tostring(e.label), PAD, y); y = y + 18 end
  gfx.drawRect(PAD, y, W - 2 * PAD, 10)
  gfx.fillRect(PAD + 2, y + 2, math.floor((W - 2 * PAD - 4) * v), 6)
  return y + 16
end

function draw.kv(e, y)
  gfx.drawText(tostring(e.k or ""), PAD, y)
  gfx.drawTextAligned("*" .. tostring(e.val or "") .. "*", W - PAD, y, kTextAlignment.right)
  return y + 20
end

function draw.sep(_, y)
  gfx.drawLine(PAD, y + 4, W - PAD, y + 4)
  return y + 10
end

-- Checkliste (Spec 006/012): fokussierter Punkt invertiert, vorgemerkte Punkte mit Uhr rechts
function draw.checklist(e, y, ctx)
  for i, it in ipairs(e.items or {}) do
    if i > 6 then break end
    if type(it) == "table" then
      local f = #ctx.focusables + 1
      ctx.focusables[f] = it
      ctx.focusY[f] = y
      local p = ctx.pending[it.id]
      local done
      if p then done = (p == "check") else done = (it.done == true) end
      local focused = (ctx.focus == f)
      if focused then
        gfx.fillRoundRect(PAD - 2, y, W - 2 * PAD + 4, 20, 4)
        gfx.setColor(gfx.kColorWhite)
        gfx.setImageDrawMode(gfx.kDrawModeFillWhite)
      end
      local state = "open"
      if p == "check" then state = "pending" elseif done and not p then state = "done" end
      checkbox(state, PAD, y + 3)
      local tw = W - 2 * PAD - 44
      gfx.drawTextInRect(tostring(it.s or ""), PAD + 20, y + 2, tw, 18, 0, "...")
      if done then
        local w = math.min(gfx.getTextSize(tostring(it.s or "")), tw)
        gfx.drawLine(PAD + 20, y + 10, PAD + 20 + w, y + 10)
      end
      if p then icon(4, W - PAD - 18, y + 2) end -- vorgemerkt: Uhr rechts
      if focused then
        gfx.setColor(gfx.kColorBlack)
        gfx.setImageDrawMode(gfx.kDrawModeCopy)
      end
      y = y + ROW
    end
  end
  return y
end

-- Overlay „Aktionen“: Kasten mit Schatten, unten bündig über der Fußzeile
local function overlay(actions, focus)
  local h = OV_TOP + 2 + #actions * OV_ROW + 2
  local x, y = OV_X, H - FOOTER - OV_GAP - h
  gfx.fillRoundRect(x + 2, y + 2, OV_W, h, 4)
  gfx.setColor(gfx.kColorWhite)
  gfx.fillRoundRect(x, y, OV_W, h, 4)
  gfx.setColor(gfx.kColorBlack)
  gfx.drawRoundRect(x, y, OV_W, h, 4)
  gfx.drawText("*Aktionen*", x + 8, y + 3)
  gfx.drawLine(x + 1, y + OV_TOP - 2, x + OV_W - 2, y + OV_TOP - 2)
  for i, a in ipairs(actions) do
    local ry = y + OV_TOP + 2 + (i - 1) * OV_ROW
    if i == focus then
      gfx.fillRoundRect(x + 4, ry, OV_W - 8, 20, 4)
      gfx.setImageDrawMode(gfx.kDrawModeFillWhite)
    end
    gfx.drawTextInRect(a.label, x + 10, ry + 2, OV_W - 20, 18, 0, "...")
    gfx.setImageDrawMode(gfx.kDrawModeCopy)
  end
end

-- card: Karte; state: {scroll, focus, actions = nil|{focus}, pending = {itemId = "check"|"uncheck"}};
-- nav: {index, total, info}. Rückgabe: {focusables, focusY, actions, contentHeight}
function Renderer.draw(card, state, nav)
  gfx.clear(gfx.kColorWhite)
  local ctx = { focusables = {}, focusY = {}, focus = state.focus or 1, pending = state.pending or {} }
  local out = { focusables = ctx.focusables, focusY = {}, actions = {}, contentHeight = 0 }
  if not card then
    gfx.drawTextAligned("*Halte A gedrückt und sprich*", W / 2, 100, kTextAlignment.center)
    gfx.drawTextAligned(nav.info or "", W / 2, 130, kTextAlignment.center)
    return out
  end

  -- Inhalt (scrollbar); choices nicht im Inhalt, sondern als Aktionen (Spec 012)
  local scroll = state.scroll or 0
  gfx.setClipRect(0, HEADER, W, H - HEADER - FOOTER)
  local y = HEADER + 6 - scroll
  for _, e in ipairs(card.elements or {}) do
    local f = type(e) == "table" and draw[e.t]
    if f then y = f(e, y, ctx) end -- unbekannte Typen überspringen
  end
  out.contentHeight = y + scroll - HEADER
  for i, fy in pairs(ctx.focusY) do out.focusY[i] = fy + scroll - HEADER end -- Lage im Inhalt
  gfx.clearClipRect()

  -- Kopfzeile
  gfx.fillRect(0, 0, W, HEADER)
  gfx.setImageDrawMode(gfx.kDrawModeFillWhite)
  gfx.drawTextInRect("*" .. tostring(card.title or "") .. "*", 28, 4, W - 28 - 56, 20, 0, "...")
  gfx.drawTextAligned(string.format("%d/%d", nav.index, nav.total), W - PAD, 4, kTextAlignment.right)
  gfx.setImageDrawMode(gfx.kDrawModeCopy)
  gfx.setColor(gfx.kColorWhite)
  gfx.fillRoundRect(5, 3, 18, 18, 3)
  gfx.setColor(gfx.kColorBlack)
  icon(KIND_TILE[card.kind] or 1, 6, 4)

  -- Aktionen und Overlay
  out.actions = Renderer.actionsFor(card, ctx.focusables[ctx.focus], ctx.pending)
  local open = state.actions and #out.actions > 0
  if open then overlay(out.actions, state.actions.focus or 1) end

  -- Fußzeile: links Status, rechts Hinweis auf die Aktionen
  gfx.setColor(gfx.kColorWhite)
  gfx.fillRect(0, H - FOOTER, W, FOOTER)
  gfx.setColor(gfx.kColorBlack)
  gfx.drawLine(0, H - FOOTER, W, H - FOOTER)
  if open then
    gfx.drawText(HINT_OPEN, PAD, H - FOOTER + 2)
  else
    local hw = 0
    if #out.actions > 0 then
      hw = gfx.getTextSize(HINT)
      gfx.drawText(HINT, W - PAD - hw, H - FOOTER + 2)
    end
    gfx.drawTextInRect(nav.info or "", PAD, H - FOOTER + 2, W - 3 * PAD - hw, 18, 0, "...")
  end
  return out
end

-- Rückfall ohne Tilemap: Bildschirm aus Textblöcken mit der Systemschrift (Kopplung, Spec 037).
-- spec = {title, cols, blocks = {{s, bold} | {big}}} wie Tiles.screen; entfällt mit Paket G.
local bigCache = { text = nil, img = nil, scale = 1 }

local function drawBig(text, cy)
  if bigCache.text ~= text then
    local font = gfx.getSystemFont(gfx.font.kVariantBold)
    local w, h = font:getTextWidth(text), font:getHeight()
    local img = gfx.image.new(w, h)
    gfx.pushContext(img)
    font:drawText(text, 0, 0)
    gfx.popContext()
    bigCache = { text = text, img = img, scale = math.max(1, math.min(3, math.floor((W - 2 * PAD) / w))) }
  end
  local img, s = bigCache.img, bigCache.scale
  local w, h = img:getSize()
  img:drawScaled(math.floor((W - w * s) / 2), math.floor(cy - h * s / 2), s)
end

function Renderer.screen(spec)
  gfx.clear(gfx.kColorWhite)
  gfx.fillRect(0, 0, W, HEADER)
  gfx.setImageDrawMode(gfx.kDrawModeFillWhite)
  gfx.drawText("*" .. (spec.title or "") .. "*", PAD, 4)
  gfx.setImageDrawMode(gfx.kDrawModeCopy)
  local width = spec.cols and spec.cols * 8 or W - 2 * PAD
  local y = HEADER + 10
  for _, b in ipairs(spec.blocks or {}) do
    if b.big then
      drawBig(b.big, y + 30)
      y = y + 64
    elseif b.s and b.s ~= "" then
      local s = b.bold and ("*" .. b.s .. "*") or b.s
      local _, h = gfx.drawTextInRect(s, PAD, y, width, 80)
      y = y + math.max(h, 18) + 4
    end
  end
end
