# rclone (Drittsoftware auf dem Server)

Für Google Drive nur lesend (Spec 057) installiert `host/lib/drive.sh` auf dem Server die offizielle Binärdatei von rclone, nur wenn `POCKET_CONCIERGE_DRIVE=1` gesetzt ist. Sie liegt nicht im Repo: Geladen wird `rclone-v1.76.0-linux-<arch>.zip` von downloads.rclone.org, geprüft gegen die im Skript festgelegte SHA-256 (aus `SHA256SUMS`, dessen GPG-Signatur mit dem Schlüssel `FBF737ECE9F8AB18604BD2AC93935E02FF3B54FA` beim Festlegen geprüft wurde). Abgelegt unter `/usr/local/lib/rclone/<version>/rclone`, unverändert.

Lizenz von rclone (MIT, Datei `COPYING` des Quelltexts, unverändert):

```text
Copyright (C) 2012 by Nick Craig-Wood http://www.craig-wood.com/nick/

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
```

Die Binärdatei enthält außerdem Go-Bibliotheken unter ihren eigenen Lizenzen (aufgeführt in `go.mod` im Quelltext von rclone). Pocket Concierge verteilt rclone nicht, es lädt die Datei auf dem eigenen Server.
