-- Konfiguration des Kerns (playdate/kern, Spec 053) für die App „Pocket Concierge“.
-- Alle Werte stehen hier ausdrücklich, auch wo sie den Vorgaben des Kerns gleichen: Anfragen, Texte und
-- Datastore-Dateien bleiben damit genau wie bis 0.7.0.

Kern.setup({
  appName = "Pocket Concierge",
  netReason = "Karten abholen, Sprachaufträge senden und das Gerät koppeln",
  micReason = "Sprachaufträge aufnehmen",
  userAgent = "PocketConcierge-Playdate",
  pairTitle = "Pocket Concierge koppeln",
  pairAddressHint = "Adresse deines Pocket Concierge, z. B. host:8443 (https) oder im LAN http://192.168.1.20:8000.",
  pairKeyboardHint = "host oder host:port (https). Im LAN: http://192.168.1.20:8000",
  pairConfirmHint = "Auf /karten/: Gerät anmelden > Gerät zeigt einen Code",
  pairUnavailableHint = "Kartenverteiler nicht erreichbar (503).",
  settingsStore = "settings",
  outboxStore = "outbox",
  opusStore = "opusrec",
  recPath = "/rec",
  probePath = "/rec/probe",
  diagPath = "/rec/diag",
  interactionPath = "/interaction",
  pairPath = "/geraet/v1/kopplung",
  pairPollPath = "/geraet/v1/kopplung/abholen",
  pairArt = "playdate",
  pairName = "Playdate",
  -- Kopplung mit Schrift-Glyphs der Tilemap (Spec 042), ohne Tilemap mit dem alten Renderer
  drawScreen = function(spec)
    if Tiles.ready then Tiles.screen(spec) else Renderer.screen(spec) end
  end,
  -- Spec 044: Karte gibt es nicht mehr (410) → auch aus dem Kartenstapel nehmen
  onInteractionGone = function(cardId)
    if Inbox and Inbox.forget then Inbox.forget(cardId) end
  end,
})
