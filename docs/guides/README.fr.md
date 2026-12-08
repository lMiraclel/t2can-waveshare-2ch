# T2CAN · Waveshare ESP32-S3-CAN-2CH

Une seule carte : **Waveshare ESP32-S3-CAN-2CH / -2CH-U** (ESP32-S3R8, 16 Mo de flash + 8 Mo de PSRAM OPI).

Basé sur [06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock) v3.30.3
(commit `7463e08`), avec le module « 0x331 replay » de
[baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot), plus le support des
broches Waveshare, une liaison Wi-Fi externe optionnelle et quelques changements de stabilité.

> ⚠️ Usage recherche / éducation uniquement. Ce firmware écrit sur le bus CAN d'un véhicule.
> **Ne l'utilisez pas sur la voie publique ni dans une situation où un défaut pourrait mettre
> des personnes ou des biens en danger.** Câblage, configuration et conformité relèvent de
> votre responsabilité.

[中文](README.zh-CN.md) · [English](README.en.md) · [Câblage X179](WIRING_X179.md) · [0x331 sans redémarrage](NO_REBOOT.md) · [Changelog](CHANGELOG.md)

## Correspondance carte / bus

| Borne | Contrôleur | Rôle firmware | Broches |
|---|---|---|---|
| `CAN_1` | TWAI interne ESP32-S3 (isolé) | **CAN B · Châssis** | TX=15, RX=16 |
| `CAN_2` | XL2515QF20 (compatible MCP2515, 16 MHz) | **CAN A · Carrosserie** | CS=17, SCLK=21, MOSI=41, MISO=42 |

Le tableau de bord affiche `CAN A = BODY` et `CAN B = CHASSIS`, soit l'inverse du marquage
sérigraphié. C'est normal.

## Ce que ce dépôt ajoute

1. **Broches Waveshare 2CH** (`BOARD_WAVESHARE_S3_CAN_2CH`) comme unique cible.
2. **0x331 replay sans redémarrage** (`tlssc_replay.h`).
3. **Wi-Fi externe (STA)** : routeur domestique, hotspot du véhicule ou partage de connexion.
4. **Rollback OTA** (`ota_rollback.h`) et **portail captif** (`captive_portal.h`).
5. **Compteurs de santé de la boucle web** dans `/api/system` (mesure seule).

## Compilation

```powershell
powershell -File Compile-T2CAN-Variants.ps1 -ArduinoCli <arduino-cli.exe> -Python <python.exe>
```

Nécessite Arduino CLI 1.5+, `esp32:esp32@3.3.12`, `autowp-mcp2515@1.3.1`, Python 3 + `zopfli`.

## Crédits et licence

- Amont : [06066060606060/t2can-universal-unlock](https://github.com/06066060606060/t2can-universal-unlock) (GPL-3.0)
- Sans redémarrage : [baicyber/t2can-no-reboot](https://github.com/baicyber/t2can-no-reboot)
- Support Waveshare : [YemaoLuo/t2can-universal-unlock](https://github.com/YemaoLuo/t2can-universal-unlock) PR #34

Le `LICENSE.txt` et l'avertissement d'origine sont conservés ; le dépôt reste en GPL-3.0.

## Non vérifié

Rien ici n'a été validé sur un véhicule réel. Le timing CAN, les priorités de tâches et les
paramètres TWAI/XL2515 sont inchangés par rapport à l'amont.
