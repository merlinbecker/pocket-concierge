-- Tile-Zeichner (Spec 042, Vertrag specs/042-tilemap-raster/contracts/tile-raster.md).
-- Zeichnet Raster {v, w, h, t, f, st, fix} aus der Tilemap „pocket“ (Zellen 8×16) mit gfx.tilemap.
--   Bildtabelle images/pocket (= assets/tilemap/pocket-table-8-16.png, kopiert die CI ins pdx),
--   Beschreibung pocket.json (Schriften und Zeichen für eigenen Text des Clients).
-- Kombinierte Tabelle mit 2·N Bildern, N = Zellen + 1:
--   Index 1 = leere Zelle (Zell-ID 0), Index n + 1 = Zelle n, bei Bit 12 zusätzlich + N (invertiert).
-- Eigener Text (Status, Leerlauf, Kopplung) entsteht nur aus Schrift-Glyphs, nie mit gfx-Text.
local gfx <const> = playdate.graphics

Tiles = { ready = false, error = nil, CW = 8, CH = 16, COLS = 50, ROWS = 15 }

local INV <const> = 0x1000
local CELL <const> = 0x0FFF

local combined, N, cells = nil, 0, 0
local meta = nil
local charIds = {}          -- Codepoint → Stelle in chars (ab 0)
local maps = {}             -- wiederverwendete gfx.tilemap je Ebene

-- Grundbuchstaben für häufige Akzente (Vertrag: Grundbuchstabe ohne Akzent, sonst U+FFFD)
local BASE <const> = {
  [0xC0] = 65, [0xC1] = 65, [0xC2] = 65, [0xC3] = 65, [0xC5] = 65, [0xC7] = 67,
  [0xC8] = 69, [0xC9] = 69, [0xCA] = 69, [0xCB] = 69, [0xCC] = 73, [0xCD] = 73, [0xCE] = 73, [0xCF] = 73,
  [0xD1] = 78, [0xD2] = 79, [0xD3] = 79, [0xD4] = 79, [0xD5] = 79, [0xD8] = 79,
  [0xD9] = 85, [0xDA] = 85, [0xDB] = 85, [0xDD] = 89,
  [0xE0] = 97, [0xE1] = 97, [0xE2] = 97, [0xE3] = 97, [0xE5] = 97, [0xE7] = 99,
  [0xE8] = 101, [0xE9] = 101, [0xEA] = 101, [0xEB] = 101, [0xEC] = 105, [0xED] = 105, [0xEE] = 105, [0xEF] = 105,
  [0xF1] = 110, [0xF2] = 111, [0xF3] = 111, [0xF4] = 111, [0xF5] = 111, [0xF8] = 111,
  [0xF9] = 117, [0xFA] = 117, [0xFB] = 117, [0xFD] = 121, [0xFF] = 121,
  [0x25CF] = 0x2022,  -- ● → •
}

-- UTF-8 → Liste von Codepoints (ohne utf8-Bibliothek; kaputte Folgen werden U+FFFD)
local function codepoints(s)
  local out, i, n = {}, 1, #s
  while i <= n do
    local c = s:byte(i)
    local cp, len
    if c < 0x80 then cp, len = c, 1
    elseif c >= 0xF0 then cp, len = c & 0x07, 4
    elseif c >= 0xE0 then cp, len = c & 0x0F, 3
    elseif c >= 0xC0 then cp, len = c & 0x1F, 2
    else cp, len = 0xFFFD, 1 end
    for k = 1, len - 1 do
      local b = s:byte(i + k)
      if not b or (b & 0xC0) ~= 0x80 then cp, len = 0xFFFD, k; break end
      cp = (cp << 6) | (b & 0x3F)
    end
    out[#out + 1] = cp
    i = i + len
  end
  return out
end

-- Tilemap laden und die invertierte zweite Hälfte einmal erzeugen. false + Tiles.error bei Fehlern.
function Tiles.load()
  if Tiles.ready then return true end
  local ok, m = pcall(json.decodeFile, "pocket.json")
  if not ok or type(m) ~= "table" or type(m.chars) ~= "string" or type(m.fonts) ~= "table" then
    Tiles.error = "pocket.json fehlt"
    return false
  end
  local src, err = gfx.imagetable.new("images/pocket")
  if not src then
    Tiles.error = "Tilemap fehlt: " .. tostring(err)
    return false
  end
  cells = src:getLength()
  N = cells + 1
  combined = gfx.imagetable.new(2 * N)
  for n = 0, cells do
    -- auf Papier flachrechnen: durchsichtige Pixel der PNG werden weiß, invertiert schwarz
    local img = gfx.image.new(Tiles.CW, Tiles.CH, gfx.kColorWhite)
    if n > 0 then
      gfx.pushContext(img)
      src:getImage(n):draw(0, 0)
      gfx.popContext()
    end
    combined:setImage(n + 1, img)
    combined:setImage(N + n + 1, img:invertedImage())
  end
  meta = m
  charIds = {}
  for i, cp in ipairs(codepoints(m.chars)) do charIds[cp] = i - 1 end
  Tiles.ready = true
  return true
end

-- Tile-ID (16 Bit) → Index in der kombinierten Tabelle. Unbekannte Zellen bleiben leer.
function Tiles.index(id)
  id = type(id) == "number" and math.tointeger(id) or 0
  local cell = id & CELL
  if cell > cells then cell = 0 end
  if id & INV ~= 0 then return N + cell + 1 end
  return cell + 1
end

-- Zell-ID eines benannten Glyphs aus pocket.json (z. B. "bar-8", "frame-tl"), 0 wenn unbekannt
function Tiles.glyph(name)
  local g = meta and meta.glyphs and meta.glyphs[name]
  local first = type(g) == "table" and g[1]
  return type(first) == "table" and math.tointeger(first[1]) or 0
end

-- Text → Tile-IDs aus der Schrift regular bzw. bold (Zeichen fonts[s] + Stelle in chars)
function Tiles.text(s, bold)
  local base = meta and meta.fonts[bold and "bold" or "regular"] or 0
  local out = {}
  local bad = charIds[0xFFFD] or charIds[63] or 0
  for _, cp in ipairs(codepoints(tostring(s or ""))) do
    local i = charIds[cp] or charIds[BASE[cp] or -1] or bad
    out[#out + 1] = base + i
  end
  return out
end

-- Codepoint → UTF-8 (für wrap)
local function utf8char(cp)
  if cp < 0x80 then return string.char(cp) end
  if cp < 0x800 then return string.char(0xC0 | (cp >> 6), 0x80 | (cp & 0x3F)) end
  if cp < 0x10000 then
    return string.char(0xE0 | (cp >> 12), 0x80 | ((cp >> 6) & 0x3F), 0x80 | (cp & 0x3F))
  end
  return string.char(0xF0 | (cp >> 18), 0x80 | ((cp >> 12) & 0x3F), 0x80 | ((cp >> 6) & 0x3F), 0x80 | (cp & 0x3F))
end

-- Text in Zeilen zu höchstens cols Zeichen (an Leerzeichen, zu lange Wörter hart getrennt)
function Tiles.wrap(s, cols)
  local lines, line = {}, {}
  local cps = codepoints(tostring(s or ""))
  local word = {}
  local function flushWord()
    if #word == 0 then return end
    local need = #line + (#line > 0 and 1 or 0) + #word
    if need > cols and #line > 0 then lines[#lines + 1] = line; line = {} end
    if #line > 0 then line[#line + 1] = 32 end
    for _, c in ipairs(word) do
      if #line >= cols then lines[#lines + 1] = line; line = {} end
      line[#line + 1] = c
    end
    word = {}
  end
  for _, c in ipairs(cps) do
    if c == 32 then flushWord() elseif c == 10 then flushWord(); lines[#lines + 1] = line; line = {} else word[#word + 1] = c end
  end
  flushWord()
  if #line > 0 or #lines == 0 then lines[#lines + 1] = line end
  local out = {}
  for i, l in ipairs(lines) do
    local parts = {}
    for k, c in ipairs(l) do parts[k] = utf8char(c) end
    out[i] = table.concat(parts)
  end
  return out
end

-- Leeres Raster w×h, optional ganz in Tinte
function Tiles.raster(w, h, fill)
  local t = {}
  for i = 1, w * h do t[i] = fill or 0 end
  return { v = 1, w = w, h = h, t = t }
end

-- ids ab (x, y) ins Raster schreiben, höchstens n Zellen; inv setzt Bit 12
function Tiles.put(r, x, y, ids, n, inv)
  n = math.min(n or #ids, r.w - x)
  for i = 1, math.min(#ids, n) do
    local id = ids[i]
    if inv then id = id | INV end
    r.t[y * r.w + x + i] = id
  end
end

-- Text zentriert in Zeile y
function Tiles.center(r, y, s, bold)
  local ids = Tiles.text(s, bold)
  if #ids > r.w then ids = { table.unpack(ids, 1, r.w) } end
  Tiles.put(r, (r.w - #ids) // 2, y, ids)
end

-- Sichtbare Zeilen eines Rasters bei vis Bildschirmzeilen: Zeilen aus fix oben und unten
-- bleiben stehen, dazwischen ab scroll. Rückgabe: Zeilenliste, größtes scroll, scroll (begrenzt).
function Tiles.rows(r, vis, scroll)
  local rows, h = {}, r.h
  if h <= vis then
    for y = 0, h - 1 do rows[#rows + 1] = y end
    return rows, 0, 0
  end
  local fix = type(r.fix) == "table" and r.fix or {}
  local top, bot = fix[1] or 0, fix[2] or 0
  local mid = vis - top - bot
  if mid < 1 then top, bot, mid = 0, 0, vis end
  local max = h - top - bot - mid
  scroll = math.max(0, math.min(max, scroll or 0))
  for y = 0, top - 1 do rows[#rows + 1] = y end
  for y = top + scroll, top + scroll + mid - 1 do rows[#rows + 1] = y end
  for y = h - bot, h - 1 do rows[#rows + 1] = y end
  return rows, max, scroll
end

-- Indizes für die Tilemap: rows (sichtbare Rasterzeilen), focus = Fokusziel {y, x, w} (XOR Bit 12),
-- status = Tile-IDs für das Feld st. Rückgabe: flache Liste (Breite r.w).
function Tiles.compose(r, rows, focus, status)
  local w, t, data = r.w, r.t, {}
  local st = type(r.st) == "table" and r.st or nil
  local sy, sx, sn = st and st[1], st and st[2] or 0, st and st[3] or 0
  local fy, fx, fw = focus and focus.y, focus and focus.x or 0, focus and focus.w or 0
  for _, y in ipairs(rows) do
    for x = 0, w - 1 do
      local id = t[y * w + x + 1] or 0
      if status and y == sy and x >= sx and x < sx + sn then id = status[x - sx + 1] or 0 end
      if y == fy and x >= fx and x < fx + fw then id = id ~ INV end
      data[#data + 1] = Tiles.index(id)
    end
  end
  return data
end

local function tilemap(key)
  local m = maps[key]
  if not m then
    m = gfx.tilemap.new()
    m:setImageTable(combined)
    maps[key] = m
  end
  return m
end

-- Raster an (px, py) zeichnen; opt = {key, rows, focus, status}
function Tiles.draw(r, px, py, opt)
  opt = opt or {}
  local rows = opt.rows or Tiles.rows(r, r.h, 0)
  local data = Tiles.compose(r, rows, opt.focus, opt.status)
  local m = tilemap(opt.key or "base")
  m:setTiles(data, r.w)
  m:draw(px, py)
  return data
end

-- Text in fetter Schrift vergrößert zentriert um (cx, cy), z. B. der Gerätecode der Kopplung
function Tiles.drawBig(s, cx, cy, maxW)
  local ids = Tiles.text(s, true)
  if #ids == 0 then return end
  local w = #ids * Tiles.CW
  local img = gfx.image.new(w, Tiles.CH, gfx.kColorWhite)
  local data = {}
  for i, id in ipairs(ids) do data[i] = Tiles.index(id) end
  local m = tilemap("big")
  m:setTiles(data, #ids)
  gfx.pushContext(img)
  m:draw(0, 0)
  gfx.popContext()
  local scale = math.max(1, math.min(3, (maxW or 380) // w))
  img:drawScaled(cx - (w * scale) // 2, cy - (Tiles.CH * scale) // 2, scale)
end

-- Bildschirm aus Textblöcken (Kopplung, Hinweise): spec = {title, cols, blocks = {{s, bold} | {big}}}
-- Titel invertiert in Zeile 0, Text ab Zeile 2, umbrochen auf cols Zeichen ab Spalte 1.
function Tiles.screen(spec)
  local r = Tiles.raster(Tiles.COLS, Tiles.ROWS)
  local cols = math.max(8, math.min(Tiles.COLS - 2, spec.cols or Tiles.COLS - 2))
  for x = 0, r.w - 1 do r.t[x + 1] = INV end
  Tiles.put(r, 1, 0, Tiles.text(spec.title or "", true), r.w - 2, true)
  local y, bigs = 2, {}
  for _, b in ipairs(spec.blocks or {}) do
    if y >= Tiles.ROWS then break end
    if b.big then
      bigs[#bigs + 1] = { s = b.big, y = y }
      y = y + 4
    elseif b.s and b.s ~= "" then
      for _, line in ipairs(Tiles.wrap(b.s, cols)) do
        if y >= Tiles.ROWS then break end
        Tiles.put(r, 1, y, Tiles.text(line, b.bold), cols)
        y = y + 1
      end
    end
  end
  gfx.clear(gfx.kColorWhite)
  Tiles.draw(r, 0, 0, { key = "screen" })
  for _, b in ipairs(bigs) do Tiles.drawBig(b.s, 200, b.y * Tiles.CH + 32, 380) end
  return r
end
