-- Nur für Entwickler, die selbst mit dem SDK bauen (Spec 037). Normalerweise nicht nötig:
-- Die App aus der CI fragt am Gerät nach der Serveradresse und koppelt sich per Code.
--
-- Nach playdate/source/config.lua kopieren (wird nie eingecheckt) und anpassen. pdc kompiliert
-- sie zu einer eigenen config.pdz; die App lädt sie beim Start, ihre Werte gehen vor dem
-- Gerätespeicher. Alle Felder sind optional, fehlende nehmen die Vorgaben aus settings.lua.
Config = {
  server = "192.168.1.20", -- IP oder Hostname des Servers
  port = 8000,
  ssl = false,             -- POC im LAN: false; öffentlicher Eingang: true und port = 443 bzw. 8443
  -- token = "pkd_…",      -- eigener Geräteschlüssel von /karten/; ohne token koppelt die App per Code
  pollSeconds = 5,         -- Abstand der Inbox-Abfragen
  maxRecordSeconds = 30,
  step = 5,                -- Downsampling: je 5 Samples gemittelt (44,1 kHz -> 8,8 kHz)
  signed = false,          -- auf true setzen, falls das WAV des Playdate signed 8 Bit liefert
}
